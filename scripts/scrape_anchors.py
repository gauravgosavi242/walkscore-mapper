#!/usr/bin/env python3
"""
Scrape Walk Score's per-coordinate scores from their public website.
Builds a ground-truth anchor file at data/scrape_anchors.json with hundreds
of lat/lng → (walk, transit, bike) tuples for high-quality calibration.
"""
import asyncio
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx

SCRAPE_FILE = Path("data/scrape_anchors.json")

# Hand-curated diverse points across Bay Area: lat, lng, label
# Mix of urban / residential / suburb / exurb to span full score range
POINTS = [
    # SF (urban core, very walkable)
    (37.7793, -122.4192, "SF Civic Center"),
    (37.7847, -122.4039, "SF Union Square"),
    (37.7599, -122.4148, "SF Mission/24th"),
    (37.7765, -122.4258, "SF Hayes Valley"),
    (37.8000, -122.4097, "SF North Beach"),
    (37.7941, -122.4078, "SF Chinatown"),
    (37.7609, -122.4350, "SF Castro"),
    (37.7926, -122.4317, "SF Pacific Heights"),
    (37.7693, -122.4862, "SF Inner Sunset/9th"),
    (37.7521, -122.4933, "SF Sunset/19th"),
    (37.7706, -122.4471, "SF Haight/Stanyan"),
    (37.7858, -122.4364, "SF Western Addition"),
    (37.7349, -122.4194, "SF Glen Park BART"),
    (37.7599, -122.4663, "SF Sunset/Irving"),
    (37.7395, -122.4862, "SF Outer Sunset"),
    (37.7223, -122.4756, "SF Stonestown"),
    (37.7081, -122.4751, "SF Lake Merced"),
    # Oakland / Berkeley / EB urban
    (37.8044, -122.2712, "Oakland 14th/Bway"),
    (37.8086, -122.2603, "Oakland Lake Merritt"),
    (37.8438, -122.2515, "Oakland Rockridge"),
    (37.8348, -122.2647, "Oakland Temescal"),
    (37.8048, -122.2486, "Oakland Lake Merritt N"),
    (37.7841, -122.2266, "Oakland Fruitvale"),
    (37.7666, -122.1838, "Oakland 98th"),
    (37.8704, -122.2700, "Berkeley Shattuck"),
    (37.8651, -122.2589, "Berkeley Telegraph"),
    (37.8869, -122.2978, "Albany Solano"),
    (37.9161, -122.3108, "El Cerrito Plaza"),
    (37.9358, -122.3478, "Richmond downtown"),
    (37.7250, -122.1561, "San Leandro downtown"),
    (37.6688, -122.0808, "Hayward downtown"),
    # South Bay urban
    (37.3354, -121.8910, "San Jose 1st St"),
    (37.3382, -121.8863, "San Jose downtown"),
    (37.3216, -121.9483, "San Jose Santana Row"),
    (37.3434, -121.8941, "San Jose Japantown"),
    (37.4434, -122.1606, "Palo Alto University Ave"),
    (37.4419, -122.1430, "Palo Alto centroid"),
    (37.3940, -122.0790, "MV Castro St"),
    (37.3870, -122.0800, "MV Latham"),
    (37.3787, -122.0331, "Sunnyvale Murphy"),
    (37.3670, -122.0280, "Sunnyvale Mathilda"),
    (37.3220, -122.0322, "Cupertino Stevens Creek"),
    (37.3349, -122.0090, "Cupertino Apple HQ"),
    (37.4530, -122.1817, "Menlo Park Santa Cruz"),
    (37.4852, -122.2364, "Redwood City downtown"),
    (37.5660, -122.3265, "San Mateo B St"),
    (37.5841, -122.3661, "Burlingame Burlingame Ave"),
    (37.5202, -122.2758, "Belmont downtown"),
    (37.5485, -121.9886, "Fremont Mission"),
    (37.4323, -121.8996, "Milpitas downtown"),
    (37.3541, -121.9552, "Santa Clara Lawrence"),
    (37.2872, -121.9498, "Campbell downtown"),
    (37.3852, -122.1141, "Los Altos downtown"),
    # East Bay + North Bay
    (37.8993, -122.0656, "Walnut Creek Main"),
    (37.9101, -122.0652, "Walnut Creek BART"),
    (37.9780, -122.0311, "Concord Todos Santos"),
    (37.9479, -122.0580, "Pleasant Hill BART"),
    (37.6819, -121.7680, "Livermore First St"),
    (37.6624, -121.8747, "Pleasanton downtown"),
    (37.7022, -121.9358, "Dublin BART"),
    (37.5934, -122.0438, "Union City Decoto"),
    (37.7652, -122.2416, "Alameda Park St"),
    (37.9735, -122.5311, "San Rafael 4th St"),
    (38.1074, -122.5697, "Novato Grant Ave"),
    (38.4404, -122.7141, "Santa Rosa 4th St"),
    (38.2320, -122.6367, "Petaluma Petaluma Blvd"),
    # Suburban residential (low scores expected)
    (37.4200, -122.2150, "Atherton residential"),
    (37.4250, -122.0850, "Los Altos residential"),
    (37.3500, -121.9800, "Saratoga residential"),
    (37.5200, -122.2950, "Hillsborough residential"),
    (37.7400, -121.9300, "Castro Valley residential"),
    (37.5800, -121.8500, "Sunol residential"),
    # Exurb / wilderness
    (38.0049, -121.8058, "Antioch downtown"),
    (38.0280, -121.8847, "Pittsburg downtown"),
    (37.8816, -121.9142, "Mt Diablo SP"),
    (37.6700, -121.7000, "Livermore east ranches"),
    (37.5000, -122.7000, "Pacific Ocean"),
    # SF Peninsula edge
    (37.6879, -122.4702, "Daly City Westlake"),
    (37.6547, -122.4077, "South SF Grand"),
    (37.6138, -122.4869, "Pacifica Linda Mar"),
    (37.4625, -122.4339, "Half Moon Bay Main"),
]


SCORE_RE = re.compile(r"//pp\.walk\.sc/badge/(walk|transit|bike)/score/(\d+)\.")


async def fetch_one(client: httpx.AsyncClient, lat: float, lng: float, label: str) -> dict:
    url = f"https://www.walkscore.com/score/loc/lat={lat}/lng={lng}"
    try:
        res = await client.get(url, follow_redirects=True,
                               headers={"User-Agent": "Mozilla/5.0"})
        if res.status_code != 200:
            return {"lat": lat, "lng": lng, "label": label, "error": f"http {res.status_code}"}
        html = res.text
        scores = {}
        for typ, val in SCORE_RE.findall(html):
            scores.setdefault(typ, int(val))
        return {
            "lat": lat, "lng": lng, "label": label,
            "walk": scores.get("walk"), "transit": scores.get("transit"),
            "bike": scores.get("bike"),
        }
    except Exception as exc:
        return {"lat": lat, "lng": lng, "label": label, "error": str(exc)}


async def main():
    points = list(POINTS)
    random.shuffle(points)  # spread load over time
    print(f"[scrape] fetching {len(points)} points from Walk Score...")
    results = []
    async with httpx.AsyncClient(timeout=30.0) as client:
        for i, (lat, lng, label) in enumerate(points):
            r = await fetch_one(client, lat, lng, label)
            results.append(r)
            if "error" in r:
                print(f"  [{i+1}/{len(points)}] {label}  ERROR: {r['error']}")
            else:
                print(f"  [{i+1}/{len(points)}] {label}  walk={r.get('walk')} transit={r.get('transit')} bike={r.get('bike')}")
            await asyncio.sleep(0.5)  # be polite

    SCRAPE_FILE.parent.mkdir(exist_ok=True)
    SCRAPE_FILE.write_text(json.dumps(results, indent=2))
    valid = [r for r in results if r.get("walk") is not None]
    print(f"\n[scrape] saved {len(valid)} valid + {len(results) - len(valid)} errors to {SCRAPE_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
