#!/usr/bin/env python3
"""Take screenshots of the running app via headless Chromium (Playwright)."""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

BASE = "http://localhost:8088"
OUT = Path(__file__).parent.parent / "docs" / "screenshots"


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 1600, "height": 1000},
                                         device_scale_factor=2)
        page = await ctx.new_page()

        # 1. Bay Area overview (default zoom 10)
        print("[1/5] Bay Area overview...")
        await page.goto(BASE)
        await page.wait_for_load_state("networkidle")
        await asyncio.sleep(4)  # let map tiles + heatmap render
        await page.screenshot(path=str(OUT / "01-bay-area-walk.png"))

        async def set_layer(metric: str, on: bool):
            # Toggle hidden checkbox via JS (SVG sibling intercepts clicks)
            await page.evaluate(f"""
                () => {{
                    const cb = document.getElementById('toggle{metric}');
                    if (cb && cb.checked !== {str(on).lower()}) {{
                        cb.checked = {str(on).lower()};
                        cb.dispatchEvent(new Event('change', {{bubbles: true}}));
                    }}
                }}
            """)

        # 2. Toggle on transit layer
        print("[2/5] Walk + Transit layers...")
        await set_layer("Transit", True)
        await asyncio.sleep(2)
        await page.screenshot(path=str(OUT / "02-walk-and-transit.png"))

        # 3. All three layers
        print("[3/5] All three layers...")
        await set_layer("Bike", True)
        await asyncio.sleep(2)
        await page.screenshot(path=str(OUT / "03-all-layers.png"))

        # 4. Zoom into SF
        print("[4/5] SF zoomed in...")
        await set_layer("Transit", False)
        await set_layer("Bike", False)
        await asyncio.sleep(1)
        # Recenter + zoom via the exposed map (set on window in map.js)
        await page.evaluate("""
            () => {
                if (window.__appMap__) {
                    window.__appMap__.setCenter({lat: 37.7749, lng: -122.4194});
                    window.__appMap__.setZoom(13);
                }
            }
        """)
        await asyncio.sleep(3)
        await page.screenshot(path=str(OUT / "04-sf-zoomed.png"))

        # 5. Side panel detail
        print("[5/5] Side panel close-up...")
        panel = await page.query_selector("#panel")
        if panel:
            await panel.screenshot(path=str(OUT / "05-side-panel.png"))

        await browser.close()
    print(f"\nScreenshots saved to {OUT}")
    for f in sorted(OUT.iterdir()):
        print(f"  {f.name} ({f.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    asyncio.run(main())
