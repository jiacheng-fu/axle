"""Scores and ranks listings against what the shopper asked for.

The match percentage means one thing: the weighted share of the shopper's own
requirements that a car satisfies. A car that meets everything is a 100% match,
whether they asked for one thing or ten. Cars that tie are ordered by value
(mileage, age, price, accident history).

When no car meets every requirement, requirements are loosened step by step, least
important first, until something fits. The percentage and the notes on each car
still describe the ORIGINAL request, so a compromise is never passed off as a match.
"""

import datetime
import re

MET, NEAR, MISS, UNKNOWN = "met", "near", "miss", "unknown"
CREDIT = {MET: 1.0, UNKNOWN: 0.5, MISS: 0.0}
WEIGHTS = {
    "brand": 25, "model": 25, "price": 25, "body": 25, "drivetrain": 15, "year": 15, "mileage": 15, "seats": 15,
    "fuel": 15, "transmission": 15, "horsepower": 10, "exterior": 10, "interior": 6, "feature": 6}
MAX_PER_MODEL = 12

FEATURE_LABELS = {
    "heated front seats": "heated seats", "ventilated front seats": "ventilated seats",
    "leather upholstery": "leather", "power moonroof": "sunroof", "navigation system": "navigation",
    "exterior parking camera rear": "backup camera", "blind spot sensor: warning": "blind-spot warning",
    "parking sensors: front and rear w/rear camera": "parking sensors",
    "distance pacing cruise control": "adaptive cruise", "wireless phone connectivity: bluetooth": "Bluetooth",
    "trailer hitch receiver": "tow hitch", "3rd row seats: split-bench": "third row",
}


# ---------------------------------------------------------------- financing

def estimate_apr(credit_score: int) -> float:
    """A rough APR for a credit score band. Not a lender quote."""
    for floor, apr in ((750, 0.045), (700, 0.065), (650, 0.10), (600, 0.15)):
        if credit_score >= floor:
            return apr
    return 0.215


def calculate_monthly_payment(price: float, down_payment: float, apr: float, term_months: int) -> float:
    """Standard loan formula: M = P * r(1+r)^n / ((1+r)^n - 1)."""
    if term_months <= 0 or price <= down_payment:
        return 0
    principal, rate = price - down_payment, apr / 12
    if rate == 0:
        return principal / term_months
    growth = (1 + rate) ** term_months
    return principal * rate * growth / (growth - 1)


def calculate_max_affordable_price(monthly_payment: float, down_payment: float, apr: float, term_months: int) -> float:
    """The loan formula backwards: the dearest car a monthly payment covers."""
    if term_months <= 0 or monthly_payment <= 0:
        return down_payment
    rate = apr / 12
    if rate == 0:
        return monthly_payment * term_months + down_payment
    growth = (1 + rate) ** term_months
    return monthly_payment * (growth - 1) / (rate * growth) + down_payment


# ---------------------------------------------------------------- reading a listing

def _text(value):
    return str(value or "").strip().lower()


def _list(value):
    if not value:
        return []
    return [value] if isinstance(value, str) else [v for v in value if isinstance(v, str)]


def _int(value):
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


BODY_PATTERNS = {
    "truck": r"truck|pickup", "minivan": r"van\b|mpv", "suv": r"suv|crossover|sport utility", "hatchback": r"hatch",
    "wagon": r"wagon|estate", "convertible": r"convert|roadster|cabrio", "coupe": r"coup", "sedan": r"sedan|saloon"}
DRIVE_PATTERNS = {
    "4wd": r"4wd|4x4|four wheel|4 wheel", "awd": r"awd|all wheel", "fwd": r"fwd|front wheel", "rwd": r"rwd|rear wheel|4x2|2wd"}


def _classify(value, patterns) -> str:
    text = _text(value).replace("-", " ")
    return next((name for name, pattern in patterns.items() if re.search(pattern, text)), text)


def body_class(value) -> str:
    return _classify(value, BODY_PATTERNS)


def drive_class(value) -> str:
    return _classify(value, DRIVE_PATTERNS)


def body_name(vehicle: dict) -> str:
    name = body_class(vehicle.get("body_style"))
    if name not in BODY_PATTERNS:
        name = body_class(vehicle.get("normal_body_style"))
    return "SUV" if name == "suv" else name.capitalize()


# ---------------------------------------------------------------- scoring

def check_listing(listing: dict, prefs: dict) -> list:
    """Every requirement, judged: [{key, status, text, credit}]"""
    v = listing.get("vehicle") or {}
    checks = []

    def add(key, status, text, credit=None):
        checks.append({"key": key, "status": status, "text": text,
                       "credit": CREDIT.get(status, 0) if credit is None else max(0, credit)})

    def compare(key, label, actual, ok, miss=None):
        """For facts a listing may simply not state."""
        if not actual:
            add(key, UNKNOWN, f"{label} not listed")
        else:
            add(key, MET if ok else MISS, str(actual) if ok else miss or str(actual))

    make, model = _text(v.get("make")), _text(v.get("model"))
    if brands := _list(prefs.get("brand")):
        ok = make in {_text(b) for b in brands}
        compare("brand", "Make", v.get("make"), ok, f"{v.get('make')}, not {' or '.join(brands)}")
    if models := _list(prefs.get("model")):
        ok = any(model == _text(m) or model.startswith(_text(m) + " ") for m in models)
        compare("model", "Model", v.get("model"), ok, f"{v.get('model')}, not {' or '.join(models)}")

    price, low, high = _int(v.get("price_usd")), _int(prefs.get("min_price")), _int(prefs.get("max_price"))
    if low or high:
        if not price:
            add("price", UNKNOWN, "Price not listed")
        elif high and price > high:
            over = price / high - 1
            add("price", NEAR if over <= 0.2 else MISS, f"${price - high:,} over budget", 0.7 - over * 3)
        elif low and price < low:
            add("price", NEAR, f"${low - price:,} below your range", 0.7)
        else:
            add("price", MET, f"${high - price:,} under budget" if high and high > price else "In your price range")

    if bodies := _list(prefs.get("body_type")):
        classes = {body_class(v.get("body_style")), body_class(v.get("normal_body_style"))}
        ok = any(body_class(b) in classes for b in bodies)
        compare("body", "Body type", body_name(v), ok, f"{body_name(v)}, not {' or '.join(bodies)}")

    if drive := prefs.get("drivetrain"):
        have, want = drive_class(v.get("drivetrain")), drive_class(drive)
        if want == "4wd" and have == "awd":
            add("drivetrain", NEAR, "AWD rather than 4WD", 0.6)
        else:
            compare("drivetrain", "Drivetrain", have.upper(), have == want or (want == "awd" and have == "4wd"))

    year, first, last = _int(v.get("year")), _int(prefs.get("min_year")), _int(prefs.get("max_year"))
    if first or last:
        gap = max((first or 0) - (year or 0), (year or 0) - (last or 9999), 0)
        if not year:
            add("year", UNKNOWN, "Year not listed")
        elif gap:
            side = "older" if first and year < first else "newer"
            add("year", NEAR if gap <= 2 else MISS, f"{gap} year{'s' if gap > 1 else ''} {side} than asked", 0.8 - gap * 0.25)
        else:
            add("year", MET, str(year))

    miles, limit = _int(v.get("odometer_miles")), _int(prefs.get("max_mileage"))
    if limit:
        if miles is None:
            add("mileage", UNKNOWN, "Mileage not listed")
        elif miles > limit:
            over = miles / limit - 1
            add("mileage", NEAR if over <= 0.35 else MISS, f"{miles - limit:,} miles over", 0.7 - over * 2)
        else:
            add("mileage", MET, f"{miles:,} miles")

    if seats := _int(prefs.get("seating_capacity")):
        have = _int(v.get("seating_capacity"))
        compare("seats", "Seating", have and f"Seats {have}", have and have >= seats)
    if power := _int(prefs.get("horsepower")):
        have = _int(v.get("horsepower_hp"))
        compare("horsepower", "Horsepower", have and f"{have} hp", have and have >= power)
    if fuels := _list(prefs.get("fuel_type")):
        have = v.get("fuel_type")
        compare("fuel", "Fuel type", have, any(_text(f) in _text(have) for f in fuels))
    if gearbox := prefs.get("transmission"):
        have = v.get("transmission")
        compare("transmission", "Transmission", have, _text(gearbox) in _text(have))

    for key, field, label in (("exterior", "exterior_color", "Color"), ("interior", "interior_color", "Interior color")):
        if colors := _list(prefs.get(field)):
            have = v.get(field)
            seen = _text(have).replace("grey", "gray")
            ok = any(_text(c).replace("grey", "gray") in seen for c in colors)
            shown = f"{have} interior" if have and key == "interior" else have
            compare(key, label, shown, ok, f"{shown}, not {' or '.join(colors)}")

    listed = {_text(f) for f in listing.get("highlighted_features_raw") or []}
    itemised = len(listed) > 3        # most live listings carry no feature list at all
    if "leather" in _text(v.get("interior_color")):
        listed.add("leather upholstery")
    for feature in _list(prefs.get("features")):
        name, words = FEATURE_LABELS.get(_text(feature), feature), set(_text(feature).split())
        if any(len(words & set(f.split())) > len(words) / 2 for f in listed):
            add("feature", MET, name[:1].upper() + name[1:])
        elif itemised:
            add("feature", MISS, f"No {name} listed")
        else:
            add("feature", UNKNOWN, f"Ask about {name}")
    return checks


def is_avoided(listing: dict, avoid: list) -> bool:
    v = listing.get("vehicle") or {}
    facts = [_text(v.get(k)) for k in ("make", "model", "exterior_color", "fuel_type", "transmission")]
    facts += [body_class(v.get("body_style")), body_class(v.get("normal_body_style")), drive_class(v.get("drivetrain"))]
    return any(re.search(rf"\b{re.escape(_text(a))}\b", fact) for a in avoid if _text(a) for fact in facts)


def percent(checks: list) -> int:
    total = sum(WEIGHTS[c["key"]] for c in checks)
    return round(100 * sum(WEIGHTS[c["key"]] * c["credit"] for c in checks) / total) if total else 0


def fits(checks: list) -> bool:
    """Meets everything asked. Silence about a feature is not counted against a car."""
    return all(c["status"] == MET or (c["key"] == "feature" and c["status"] == UNKNOWN) for c in checks)


def value_score(listing: dict, typical_price: float) -> float:
    """Orders cars that match equally well. Higher is better."""
    v = listing.get("vehicle") or {}
    price, miles = _int(v.get("price_usd")), _int(v.get("odometer_miles"))
    age = datetime.date.today().year - (_int(v.get("year")) or 2005)
    score = 0.40 * (1 - min(1.5, (100_000 if miles is None else miles) / 100_000))
    score += 0.30 * (1 - min(1.5, age / 12))
    score += 0.30 * (1 - min(1.5, (price or typical_price * 1.5) / (typical_price or 1)))
    if (listing.get("history") or {}).get("accidents"):
        score -= 0.15
    if len(listing.get("image_urls") or []) < 3:      # often just a "photos coming soon" card
        score -= 0.15
    return score


# ---------------------------------------------------------------- loosening

def relax_constraints(prefs: dict, level: int) -> tuple:
    """Loosen the least important requirements first. Returns (prefs, what changed)."""
    p, notes = dict(prefs), {}
    if level >= 1 and len(_list(p.get("features"))) > 5:
        p["features"] = p["features"][:5]
        notes["features"] = "looked at your first 5 features only"
    if level >= 2:
        for key, name in (("exterior_color", "color"), ("interior_color", "interior color")):
            if p.pop(key, None):
                notes[key] = f"allowed any {name}"
    years = 0 if level < 3 else 1 if level < 8 else 3
    if years and p.get("min_year"):
        p["min_year"] -= years
        notes["min_year"] = f"went back to {p['min_year']} models"
    if years and p.get("max_year"):
        p["max_year"] += years
        notes["max_year"] = f"went up to {p['max_year']} models"
    if level >= 4 and p.get("max_mileage"):
        p["max_mileage"] += 20000
        notes["max_mileage"] = f"raised the mileage limit to {p['max_mileage']:,}"
    if level >= 5 and p.pop("model", None):
        notes["model"] = "looked beyond the exact model"
    if level >= 6 and p.get("max_price"):
        p["max_price"] = round(p["max_price"] * (1.38 if level >= 10 else 1.15))
        notes["max_price"] = f"raised the budget to ${p['max_price']:,}"
    if level >= 7 and p.pop("drivetrain", None):
        notes["drivetrain"] = "allowed any drivetrain"
    if level >= 9 and p.get("features"):
        p["features"] = []
        notes["features"] = "stopped requiring features"
    return p, list(notes.values())


# ---------------------------------------------------------------- ranking

def rank_listings(prefs: dict, listings: list, limit: int = 48) -> list:
    prefs = dict(prefs)
    financing = None
    if prefs.get("payment_method") == "finance" or prefs.get("max_monthly_payment"):
        financing = {"down_payment": prefs.get("down_payment") or 0,
                     "term_months": prefs.get("loan_term_months") or 60,
                     "apr": estimate_apr(prefs.get("credit_score") or 700)}
        if monthly := prefs.get("max_monthly_payment"):
            ceiling = int(calculate_max_affordable_price(
                monthly, financing["down_payment"], financing["apr"], financing["term_months"]))
            prefs["max_price"] = min(ceiling, prefs.get("max_price") or ceiling)

    avoid = _list(prefs.get("avoid"))
    judged = [(listing, check_listing(listing, prefs)) for listing in listings if not is_avoided(listing, avoid)]
    kept, notes, level = {i for i, (_, checks) in enumerate(judged) if fits(checks)}, [], 0
    while judged and not kept and level < 10:
        level += 1
        looser, notes = relax_constraints(prefs, level)
        kept = {i for i, (listing, _) in enumerate(judged) if fits(check_listing(listing, looser))}

    prices = sorted(p for listing, _ in judged if (p := _int((listing.get("vehicle") or {}).get("price_usd"))))
    typical = prices[len(prices) // 2] if prices else 1
    order = sorted(range(len(judged)), reverse=True, key=lambda i: (
        percent(judged[i][1]), i in kept, value_score(judged[i][0], typical)))

    results, per_model = [], {}
    for i in order:
        listing, checks = judged[i]
        model = (listing.get("vehicle") or {}).get("model") or "Unknown"
        per_model[model] = per_model.get(model, 0) + 1
        if per_model[model] <= MAX_PER_MODEL:
            results.append({**format_result(listing, checks, notes, financing), "close": i in kept})
        if len(results) >= limit:
            break
    return results


def format_result(listing: dict, checks: list, notes: list, financing: dict | None) -> dict:
    v = listing.get("vehicle") or {}
    features = listing.get("highlighted_features_raw") or []
    dealer = listing.get("_dealer") or {}
    result = {
        "id": listing.get("id"), "source_url": listing.get("source_url"),
        "year": v.get("year"), "make": v.get("make"), "model": v.get("model") or "Unknown", "trim": v.get("trim"),
        "price": v.get("price_usd"), "mileage": v.get("odometer_miles"),
        "exterior_color": v.get("exterior_color"), "interior_color": v.get("interior_color"),
        "body_style": v.get("body_style"), "body": body_name(v), "drivetrain": v.get("drivetrain"),
        "horsepower": v.get("horsepower_hp"), "torque_lbft": v.get("torque_lbft"), "engine": v.get("engine_type"),
        "transmission": v.get("transmission"), "fuel_type": v.get("fuel_type"),
        "mpg_city": v.get("mpg_city"), "mpg_highway": v.get("mpg_highway"), "seating_capacity": v.get("seating_capacity"),
        "features": features[:5], "all_features": features, "image_urls": listing.get("image_urls") or [],
        "history": listing.get("history") or None,
        "dealer": {k: dealer.get(k) for k in ("id", "name", "city", "state", "distance")} if dealer else None,
        "match_score_percent": percent(checks), "fits": bool(checks) and fits(checks),
        "checks": [{k: c[k] for k in ("key", "status", "text")} for c in checks],
        "match_reasons": [f"{'✓' if c['status'] == MET else '⚠'} {c['text']}" for c in checks],
        "relaxations": notes or None,
    }
    if financing and v.get("price_usd"):
        payment = calculate_monthly_payment(
            v["price_usd"], financing["down_payment"], financing["apr"], financing["term_months"])
        result["monthly_payment"] = round(payment, 2)
        result["financing_info"] = {"down_payment": financing["down_payment"],
                                    "apr_percent": round(financing["apr"] * 100, 2), "term_months": financing["term_months"]}
    return result
