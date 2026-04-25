import asyncio
import httpx

WS_URL = "https://api.walkscore.com/score"


async def fetch_score(
    lat: float,
    lng: float,
    api_key: str,
    *,
    max_retries: int = 5,
    base_delay: float = 0.5,
    timeout: float = 10.0,
) -> dict:
    params = {
        "format": "json",
        "lat": f"{lat:.6f}",
        "lon": f"{lng:.6f}",
        "transit": "1",
        "bike": "1",
        "wsapikey": api_key,
    }
    attempt = 0
    async with httpx.AsyncClient(timeout=timeout) as client:
        while True:
            try:
                res = await client.get(WS_URL, params=params)
                if res.status_code in (429,) or res.status_code >= 500:
                    if attempt >= max_retries:
                        raise RuntimeError(f"Walk Score API {res.status_code} after {attempt} retries")
                    await asyncio.sleep(base_delay * (2 ** attempt))
                    attempt += 1
                    continue
                res.raise_for_status()
                body = res.json()
                status = body.get("status")
                if status == 2 and attempt < max_retries:
                    await asyncio.sleep(base_delay * (2 ** attempt))
                    attempt += 1
                    continue
                if status == 41:
                    raise RuntimeError("Walk Score daily quota exhausted")
                if status == 40:
                    raise RuntimeError("Walk Score invalid API key")
                transit_score = None
                if isinstance(body.get("transit"), dict):
                    transit_score = body["transit"].get("score")
                bike_score = None
                if isinstance(body.get("bike"), dict):
                    bike_score = body["bike"].get("score")
                return {
                    "walk": body.get("walkscore"),
                    "transit": transit_score,
                    "bike": bike_score,
                    "raw_status": status,
                }
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                if attempt >= max_retries:
                    raise RuntimeError(f"Network error after {attempt} retries: {exc}") from exc
                await asyncio.sleep(base_delay * (2 ** attempt))
                attempt += 1
