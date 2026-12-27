"""Auto.dev Vehicle Listings client: real used cars near a zip code.

Built for the free plan (1,000 calls a month, 20 listings a call, no card, requests
stop at the limit) and careful with it:

* An area is fetched once and kept for a week: memory -> DynamoDB -> disk -> Auto.dev.
* Every call is counted against a daily and a monthly budget first (budget.py).
  When the budget is spent, Axle shows its sample cars instead.

Auto.dev's free plan asks for attribution; the site footer carries it.
Docs: https://docs.auto.dev/v2/products/vehicle-listings
"""

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import budget
import dynamo_cache
import geo

API_URL = "https://api.auto.dev/listings"
PAGE_SIZE = int(os.getenv("AUTODEV_LIMIT", "20"))      # the free plan's maximum
MAX_PAGES = int(os.getenv("AUTODEV_PAGES", "8"))       # small areas; a metro takes 1 + len(SLICES)
CACHE_TTL = int(os.getenv("AUTODEV_CACHE_TTL", str(7 * 24 * 3600)))
MEMORY_TTL = 900
PHOTOS = 6

# On Lambda only /tmp is writable, and it is per-instance and wiped on cold start,
# which is why the DynamoDB tier exists.
_ON_LAMBDA = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
_CACHE_DIR = "/tmp/autodev-cache" if _ON_LAMBDA else os.path.join(os.path.dirname(__file__), ".cache", "autodev-v2")
_MEMORY: dict[tuple[str, int], tuple[float, list]] = {}


def is_enabled() -> bool:
    return bool((os.getenv("AUTODEV_API_KEY") or "").strip())


# ---------------------------------------------------------------- disk cache

def _disk_path(z: str, distance: int) -> str:
    return os.path.join(_CACHE_DIR, f"{z}_{distance}.json")


def _disk_read(z: str, distance: int):
    path = _disk_path(z, distance)
    try:
        if time.time() - os.path.getmtime(path) < CACHE_TTL:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    return None


def _disk_write(z: str, distance: int, listings: list) -> None:
    try:
        os.makedirs(_CACHE_DIR, exist_ok=True)
        with open(_disk_path(z, distance), "w", encoding="utf-8") as f:
            json.dump(listings, f)
    except OSError as exc:
        print(f"[autodev] disk cache write failed: {exc}", flush=True)


# ---------------------------------------------------------------- one listing

def _number(value):
    try:
        return int(float(str(value).replace("$", "").replace(",", "")))
    except ValueError:
        return None


def _photos(retail: dict) -> list:
    """Auto.dev returns the first photo; the rest share its name with -2, -3 ..."""
    first = retail.get("primaryImage")
    if not isinstance(first, str) or not first.startswith("https://"):
        return []
    match = re.fullmatch(r"(https://retail\.photos\.vin/[\w-]+)-1\.jpg", first)
    if not match:
        return [first]
    count = max(1, min(PHOTOS, _number(retail.get("photoCount")) or 1))
    return [f"{match[1]}-{n}.jpg" for n in range(1, count + 1)]


def _body(vehicle: dict):
    """'bodyStyle' says only 'Car' for sedans, coupes and hatchbacks; 'style' is specific."""
    style, broad = str(vehicle.get("style") or ""), str(vehicle.get("bodyStyle") or "")
    specific = re.search(r"sedan|coupe|hatchback|wagon|convertible|suv|minivan|van|pickup", style, re.I)
    if specific:
        word = specific[0].lower()
        return {"suv": "SUV", "pickup": "Truck", "van": "Van"}.get(word, word.capitalize())
    return vehicle.get("type") if broad in ("", "Car") else broad


def _fuel(vehicle: dict):
    words = " ".join(str(vehicle.get(k) or "") for k in ("fuel", "type", "series", "trim", "engine")).lower()
    if "mild hybrid" in words:
        words = words.replace("mild hybrid", "").replace("gas/electric", "")
    if "hybrid" in words:
        return "Hybrid"
    return vehicle.get("fuel")


def _normalize(item: dict, origin) -> dict | None:
    """One Auto.dev listing in Axle's shape, or None if it is no use to a shopper."""
    vin, v, r = item.get("vin"), item.get("vehicle") or {}, item.get("retailListing") or {}
    price = _number(r.get("price"))
    if not (vin and v.get("make") and v.get("model") and price) or r.get("used") is False:
        return None

    where = item.get("location")
    point = (float(where[1]), float(where[0])) if isinstance(where, list) and len(where) == 2 and all(where) else None
    miles_away = geo.haversine_miles(*origin, *point) if origin and point else None
    name, city, state = r.get("dealer") or "Dealer", r.get("city"), r.get("state")
    slug = re.sub(r"[^a-z0-9]+", "-", f"{name} {city or ''} {state or ''}".lower()).strip("-")[:70]
    link, history = r.get("vdp") or "", item.get("history") or {}
    return {
        "id": vin,
        "source_url": link if str(link).startswith("https://") else "",
        "vehicle": {
            "vin": vin, "make": str(v["make"]), "model": str(v["model"]), "year": _number(v.get("year")), "trim": v.get("trim"),
            "price_usd": price, "odometer_miles": _number(r.get("miles")),
            "exterior_color": v.get("exteriorColor"), "interior_color": v.get("interiorColor"),
            "body_style": _body(v), "normal_body_style": v.get("bodyStyle"), "drivetrain": v.get("drivetrain"),
            "horsepower_hp": _number(v.get("horsepower")), "torque_lbft": _number(v.get("torque")),
            "engine_type": v.get("engine"), "transmission": v.get("transmission"), "fuel_type": _fuel(v),
            "mpg_city": None, "mpg_highway": None, "seating_capacity": _number(v.get("seats")),
        },
        "highlighted_features_raw": [f for f in v.get("features") or [] if isinstance(f, str)],
        "image_urls": _photos(r),
        "history": {"accidents": history.get("accidentCount"), "owners": history.get("ownerCount")} if history else None,
        "_dealer": {
            "id": f"autodev-{slug}", "name": name, "address": ", ".join(p for p in (city, state) if p),
            "city": city, "state": state, "zip": geo.normalize_zip(r.get("zip")), "phone": "", "hours": "",
            "lat": point and point[0], "lng": point and point[1],
            "distance": geo.format_distance(miles_away), "_distance_mi": miles_away,
        },
    }


# ---------------------------------------------------------------- an area

def _fetch_page(client, z: str, distance: int, page: int, **extra) -> dict:
    if not budget.spend():
        return {}
    params = {"zip": z, "distance": distance, "limit": PAGE_SIZE, "page": page, "retailListing.used": "true", **extra}
    try:
        response = client.get(API_URL, params=params)
        response.raise_for_status()
        return response.json()
    except Exception as exc:  # noqa: BLE001 - a lost page is not worth failing the search
        print(f"[autodev] page {page} failed: {type(exc).__name__}", flush=True)
        return {}


# (body style, price range). A metro area has tens of thousands of cars and Axle reads
# about 180, so it takes a slice of each kind: whatever is asked for, there is something.
SLICES = (("SUV", "8000-20000"), ("SUV", "20000-30000"), ("SUV", "30000-45000"), ("Car", "5000-15000"),
          ("Car", "15000-25000"), ("Car", "25000-40000"), ("Truck", "15000-40000"), ("Minivan", "8000-35000"))


def _plan(total: int) -> list:
    """The calls to make after the first page: every page of a small area, or a slice
    of each kind of car in a big one."""
    if total <= PAGE_SIZE * MAX_PAGES:
        return [{"page": page} for page in range(2, -(-total // PAGE_SIZE) + 1)]
    # Page one is a couple of nearby dealers; a few pages in is a much better mix.
    page = max(1, min(6, total // 600))
    return [{"page": page, "vehicle.bodyStyle": body, "retailListing.price": price} for body, price in SLICES]


def fetch_area(zip_code: str, distance_miles: int) -> list:
    """Used cars within ``distance_miles`` of ``zip_code``; [] when unavailable."""
    z = geo.normalize_zip(zip_code)
    origin = geo.lookup(z) if z else None
    if not is_enabled() or origin is None:
        return []
    distance = int(distance_miles)
    key = (z, distance)
    hit = _MEMORY.get(key)
    if hit and time.time() - hit[0] < MEMORY_TTL:
        return hit[1]

    listings = dynamo_cache.read(z, distance)
    if listings is None:
        listings = _disk_read(z, distance)
    if listings is None:
        listings = _fetch(z, distance, origin)
        if listings:
            _disk_write(z, distance, listings)
            dynamo_cache.write(z, distance, listings, CACHE_TTL)
    _MEMORY[key] = (time.time(), listings)
    return listings


def _fetch(z: str, distance: int, origin) -> list:
    import httpx

    headers = {"Authorization": f"Bearer {os.environ['AUTODEV_API_KEY'].strip()}"}
    with httpx.Client(headers=headers, timeout=12) as client:
        first = _fetch_page(client, z, distance, 1, includes="total")
        rows = list(first.get("data") or [])
        # Three at a time stays under the free plan's five requests a second.
        with ThreadPoolExecutor(3) as pool:
            for answer in pool.map(lambda call: _fetch_page(client, z, distance, **call), _plan(first.get("total") or 0)):
                rows += answer.get("data") or []
    found = {}
    for row in rows:
        listing = _normalize(row, origin)
        if listing:
            found.setdefault(listing["id"], listing)
    print(f"[autodev] {z} within {distance} mi: {len(found)} cars", flush=True)
    return list(found.values())


def dealers_from_listings(listings: list, radius_miles: int) -> list:
    """The dealers behind these listings, nearest first."""
    dealers: dict[str, dict] = {}
    for listing in listings:
        dealer = listing["_dealer"]
        away = dealer["_distance_mi"]
        if away is not None and away > radius_miles:
            continue
        entry = dealers.setdefault(dealer["id"], {**dealer, "inventory_count": 0})
        entry["inventory_count"] += 1
    ordered = sorted(dealers.values(), key=lambda d: (d["_distance_mi"] is None, d["_distance_mi"] or 0))
    return [{k: v for k, v in d.items() if not k.startswith("_")} for d in ordered]
