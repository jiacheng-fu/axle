"""Reads a plain-English car request with rules alone: no model, no key, no network.

It has two jobs:

* It is the fallback when the language model is unavailable, so a search always
  understands budgets, body types, makes, mileage and so on.
* It reports WHERE in the sentence each requirement was found. The interface
  underlines those words, so people can see what was and was not understood.

    parse("AWD SUV under $25k, not red") ->
        {"drivetrain": "AWD", "body_type": ["SUV"], "max_price": 25000, "avoid": ["red"]},
        [{"start": 0, "end": 3, "key": "drivetrain"}, ...]
"""

import datetime
import re

NUM = r"\$?\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(k|grand|thousand)?\b"
UNDER = r"(?:under|below|less than|fewer than|up to|no more than|not more than|at most|max(?:imum)?(?: of)?|cheaper than|within|<)"
OVER = r"(?:over|above|more than|at least|min(?:imum)?(?: of)?|starting at|>)"
AROUND = r"(?:around|about|roughly|approximately|close to|near|~)"
YEAR = r"((?:19|20)\d{2})"
NOT = re.compile(
    r"(?:\bno|\bnot|\bnever|\bexcept|\bwithout|\banything but|\bavoid|\bhate|n't want|\bnon)"
    r"(?:\s+(?:a|an|the|any|in|for))?[\s-]+$", re.I)

BODIES = {
    "SUV": r"suvs?|crossovers?",
    "Truck": r"trucks?|pick-?\s?ups?",
    "Sedan": r"sedans?|saloons?",
    "Hatchback": r"hatch(?:back)?(?:e?s)?",
    "Coupe": r"coup[eé]s?",
    "Convertible": r"convertibles?|roadsters?|cabriolets?|drop[- ]?tops?",
    "Minivan": r"mini-?\s?vans?|vans?",
    "Wagon": r"(?:station )?wagons?|estates?",
}
DRIVES = {
    "AWD": r"awd|all[- ]wheel(?:[- ]drive)?",
    "4WD": r"4wd|4x4|four[- ]wheel(?:[- ]drive)?|4[- ]wheel(?:[- ]drive)?",
    "FWD": r"fwd|front[- ]wheel(?:[- ]drive)?",
    "RWD": r"rwd|rear[- ]wheel(?:[- ]drive)?",
}
FUELS = {
    "Hybrid": r"hybrids?|plug-?in",
    "Electric": r"electric(?: cars?| vehicles?)?|evs?",
    "Diesel": r"diesels?",
}
GEARBOXES = {
    "Manual": r"manual(?: transmission)?|stick(?: shift)?",
    "Automatic": r"automatic(?: transmission)?",
}
COLORS = r"black|white|silver|gr[ae]y|red|blue|green|brown|beige|tan|gold|orange|yellow|purple|maroon"
INSIDE = r"(?:\s+(?:leather|cloth))?\s+(?:interior|inside|seats|leather)"

# Everyday wording -> the inventory's feature names.
LEATHER = "leather upholstery"
FEATURES = {
    "heated front seats": r"heated (?:front )?seats?|seat (?:warmers?|heaters?)|warm seats",
    "ventilated front seats": r"(?:ventilated|cooled|ac) (?:front )?seats?",
    "power moonroof": r"(?:pano(?:ramic)? )?(?:sun|moon)[- ]?roof",
    "navigation system": r"nav(?:igation)?(?: system)?|gps",
    "exterior parking camera rear": r"(?:back-?\s?up|rear(?:-?view)?|reversing) cam(?:era)?s?",
    "blind spot sensor: warning": r"blind[- ]spot(?: monitor(?:ing)?| warning| sensors?)?",
    "parking sensors: front and rear w/rear camera": r"parking sensors?|park(?:ing)? assist",
    "distance pacing cruise control": r"(?:adaptive|radar) cruise(?: control)?",
    "wireless phone connectivity: bluetooth": r"bluetooth",
    "trailer hitch receiver": r"(?:tow|trailer) hitch|towing(?: package)?",
    "roof rack": r"roof (?:rack|rails?)",
    "alloy wheels": r"allo(?:y wheels|ys)",
    "memory seat": r"memory seats?",
    "remote keyless entry": r"keyless(?: entry)?",
}

MAKES = {
    "Acura": "acura", "Alfa Romeo": "alfa(?: romeo)?", "Audi": "audi", "BMW": "bmw", "Buick": "buick",
    "Cadillac": "cadillac|caddy", "Chevrolet": "chevrolet|chevy", "Chrysler": "chrysler", "Dodge": "dodge",
    "Fiat": "fiat", "Ford": "ford", "GMC": "gmc", "Honda": "honda", "Hyundai": "hyundai",
    "Infiniti": "infiniti", "Jaguar": "jaguar", "Jeep": "jeep", "Kia": "kia",
    "Land Rover": "land rover|range rover", "Lexus": "lexus", "Lincoln": "lincoln", "Mazda": "mazda",
    "Mercedes-Benz": "mercedes(?:[- ]benz)?|benz", "Mitsubishi": "mitsubishi", "Nissan": "nissan",
    "Porsche": "porsche", "Subaru": "subaru", "Tesla": "tesla", "Toyota": "toyota",
    "Volkswagen": "volkswagen|vw", "Volvo": "volvo",
}
# Makes that are also ordinary words only count when capitalised.
WORDY_MAKES = {"MINI": "MINI(?: Cooper)?|[Mm]ini [Cc]ooper", "Ram": "Ram|RAM", "Genesis": "Genesis"}

MODELS = [name for names in (
    "4Runner,Camry,Corolla,Corolla Cross,Corolla Hatchback,Highlander,Grand Highlander,Land Cruiser,Prius,RAV4,"
    "Sequoia,Sienna,Supra,Tacoma,Tundra,Venza,Avalon,C-HR,GR86",
    "Accord,Civic,CR-V,HR-V,Odyssey,Passport,Pilot,Ridgeline,Fit",
    "Bronco,Bronco Sport,Edge,Escape,Expedition,Explorer,F-150,F-250,Focus,Fusion,Maverick,Mustang,Ranger",
    "Blazer,Camaro,Colorado,Corvette,Equinox,Malibu,Silverado 1500,Suburban,Tahoe,Traverse,Trax",
    "Altima,Armada,Frontier,Kicks,Leaf,Maxima,Murano,Pathfinder,Rogue,Sentra,Titan,Versa",
    "Elantra,Kona,Palisade,Santa Fe,Sonata,Tucson,Venue,Ioniq 5,Forte,K5,Niro,Seltos,Sorento,Soul,Sportage,"
    "Stinger,Telluride,Carnival",
    "CX-30,CX-5,CX-50,CX-9,CX-90,Mazda3,Mazda6,MX-5 Miata,Ascent,BRZ,Crosstrek,Forester,Impreza,Legacy,Outback,WRX",
    "Cherokee,Compass,Gladiator,Grand Cherokee,Renegade,Wrangler,Atlas,Golf,GTI,Jetta,Passat,Taos,Tiguan",
    "Challenger,Charger,Durango,Hornet,Acadia,Sierra 1500,Terrain,Yukon,Model 3,Model S,Model X,Model Y",
) for name in names.split(",")]
# Likewise for models: "a good fit" is not a Honda Fit.
WORDY_MODELS = {
    "fit", "edge", "escape", "focus", "soul", "venue", "legacy", "passport", "pilot", "compass", "leaf", "ranger",
    "ascent", "atlas", "charger", "terrain", "frontier", "hornet", "colorado", "titan", "rogue", "kicks", "golf",
    "maverick", "explorer", "expedition", "pathfinder", "challenger", "forte", "accord", "outback", "carnival"}
NICKNAMES = {
    "Silverado 1500": r"silverado(?: 1500)?", "Sierra 1500": r"sierra(?: 1500)?",
    "MX-5 Miata": r"miata|mx-?5(?: miata)?", "F-150": r"f-?\s?150", "F-250": r"f-?\s?250",
    "RAV4": r"rav-?\s?4", "CR-V": r"cr-?\s?v", "HR-V": r"hr-?\s?v", "4Runner": r"4-?\s?runner"}


def _value(digits, suffix):
    n = float(digits.replace(",", ""))
    return n * 1000 if suffix else n


def _money(digits, suffix):
    """'25k', '$25,000' and 'under 25' all mean twenty-five thousand dollars."""
    n = _value(digits, suffix)
    return int(round(n * 1000 if n <= 150 else n))


class _Reader:
    def __init__(self, text, state):
        self.text = text
        self.left = text          # words already understood are blanked out of this
        self.state = state or {}
        self.prefs = {}
        self.spans = []

    def take(self, match, key, start=None):
        start = match.start() if start is None else start
        end = match.end()
        while start < end and self.text[start].isspace():
            start += 1
        self.left = self.left[:start] + " " * (end - start) + self.left[end:]
        self.spans.append({"start": start, "end": end, "key": key})

    def find(self, pattern, flags=re.I):
        return re.search(pattern, self.left, flags)

    def add(self, key, value):
        values = self.prefs.setdefault(key, [])
        if value not in values:
            values.append(value)

    def pick(self, pattern, key, value, many=True, flags=re.I):
        """Take every mention of a word; 'not a truck' goes to the avoid list."""
        while match := self.find(rf"(?<![\w-])(?:{pattern})(?!\w)", flags):
            negated = NOT.search(self.left[:match.start()])
            if negated:
                self.add("avoid", value)
                self.take(match, "avoid", start=negated.start())
                continue
            if many:
                self.add(key, value)
            else:
                self.prefs[key] = value
            self.take(match, key)

    # -- numbers, most specific first ------------------------------------------

    def finance(self):
        if m := self.find(rf"(?:{UNDER}\s+|{AROUND}\s+)?{NUM}\s*(?:/|a |per |each )\s?mo(?:nth)?(?:ly)?\b"):
            self.prefs.update(max_monthly_payment=int(_value(m[1], m[2])), payment_method="finance")
            self.take(m, "max_monthly_payment")
        if m := self.find(rf"(?:with\s+|put(?:ting)?\s+)?{NUM}\s+down(?: payment)?\b"):
            self.prefs.update(down_payment=int(_value(m[1], m[2])), payment_method="finance")
            self.take(m, "down_payment")
        if m := self.find(r"\b(?:credit(?: score)?|fico)(?: score)?(?: is| of| around| about)?\s+([3-8]\d{2})\b"
                          r"|\b([3-8]\d{2})\s+(?:credit|fico)(?: score)?"):
            self.prefs.update(credit_score=int(m[1] or m[2]), payment_method="finance")
            self.take(m, "credit_score")
        if m := self.find(r"\b(?:over\s+)?(\d{2})[- ]months?\b|\b([3-8])[- ]year loan\b"):
            self.prefs.update(loan_term_months=int(m[1] or int(m[2]) * 12), payment_method="finance")
            self.take(m, "loan_term_months")
        if m := self.find(r"\bfinanc(?:e|ing|ed)\b"):
            self.prefs["payment_method"] = "finance"
            self.take(m, "payment_method")
        elif m := self.find(r"\b(?:pay(?:ing)? )?(?:in )?cash\b"):
            self.prefs["payment_method"] = "cash"
            self.take(m, "payment_method")

    def mileage(self):
        m = self.find(rf"(?:(?:with )?{UNDER}\s+)?{NUM}[- ]?(?:miles?|mi)\b(?! (?:of|away|from))")
        m = m or self.find(rf"\bmileage\s+(?:{UNDER}\s+)?{NUM}")
        if m and _value(m[1], m[2]) >= 1000:       # "within 50 miles" is a distance
            self.prefs["max_mileage"] = int(_value(m[1], m[2]))
            self.take(m, "max_mileage")
        elif m := self.find(r"\blow(?:er)?[- ](?:miles|mileage)\b|\bfewer miles\b"):
            now = self.state.get("max_mileage")
            self.prefs["max_mileage"] = int(now * 0.75) if now else 60000
            self.take(m, "max_mileage")

    def size(self):
        if m := self.find(r"\b(?:at least |over )?(\d{3,4})\+?\s?(?:hp|horse ?power)\b"):
            self.prefs["horsepower"] = int(m[1])
            self.take(m, "horsepower")
        if m := self.find(r"\b(?:3rd|third)[- ]row(?: seat(?:s|ing)?)?\b"):
            self.prefs["seating_capacity"] = 7
            self.take(m, "seating_capacity")
        elif m := self.find(r"\b([4-9])[- ]?(?:seat(?:s|er)?|passengers?)\b|\b(?:seats|fits|family of)\s+([4-9])\b"):
            self.prefs["seating_capacity"] = int(m[1] or m[2])
            self.take(m, "seating_capacity")

    def years(self):
        this_year = datetime.date.today().year
        low = high = None
        if m := self.find(rf"\b(?:between |from )?{YEAR}\s?(?:-|–|to|and|through)\s?{YEAR}\b"):
            low, high = sorted((int(m[1]), int(m[2])))
        elif m := self.find(rf"\b{YEAR}\s?(?:\+|or newer|or later|and (?:up|newer|later)|onwards?)"):
            low = int(m[1])
        elif m := self.find(rf"\b(?:newer than|after)\s+{YEAR}\b"):
            low = int(m[1]) + 1
        elif m := self.find(rf"\b(?:since|from|at least|no older than|minimum)\s+(?:a )?{YEAR}\b"):
            low = int(m[1])
        elif m := self.find(rf"\b(?:older than|before)\s+{YEAR}\b"):
            high = int(m[1]) - 1
        elif m := self.find(rf"\b{YEAR}\s+or older\b"):
            high = int(m[1])
        elif m := self.find(r"\b(?:less than |under |no more than |last |past )(\d{1,2}) years(?: old)?\b"):
            low = this_year - int(m[1])
        elif m := self.find(rf"(?<![$\d,]){YEAR}\b(?!\s?(?:miles|mi|dollars|bucks))"):
            low = high = int(m[1])
        elif m := self.find(r"\bnewer\b"):
            low = min(this_year, (self.state.get("min_year") or this_year - 6) + 2)
        else:
            return
        if low:
            self.prefs["min_year"] = low
        if high:
            self.prefs["max_year"] = high
        self.take(m, "min_year" if low else "max_year")

    def price(self):
        if m := (self.find(rf"\bbetween\s+{NUM}\s+(?:and|to|-)\s+{NUM}")
                 or self.find(rf"(?=\$|\d+(?:\.\d+)?\s?k?\s?(?:-|–|to)\s?\$?\d+(?:\.\d+)?\s?k){NUM}\s?(?:-|–|to)\s?{NUM}")):
            low, high = _money(m[1], m[2] or m[4]), _money(m[3], m[4])
            self.prefs.update(min_price=min(low, high), max_price=max(low, high))
        elif m := self.find(rf"(?:for )?{UNDER}\s+{NUM}(?!\s?(?:miles|mi)\b)"):
            self.prefs["max_price"] = _money(m[1], m[2])
        elif m := self.find(rf"{OVER}\s+{NUM}(?!\s?(?:miles|mi)\b)"):
            self.prefs["min_price"] = _money(m[1], m[2])
            self.take(m, "min_price")
            return
        elif m := self.find(rf"{AROUND}\s+{NUM}"):
            middle = _money(m[1], m[2])
            self.prefs.update(min_price=int(middle * 0.85), max_price=int(middle * 1.1))
        elif m := (self.find(rf"\bbudget(?: is| of|:)?\s+{NUM}")
                   or self.find(rf"{NUM}(?: dollars| bucks)?\s+(?:budget|max|or less|or under)\b")
                   or self.find(r"\$\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(k|grand|thousand)?\b")
                   or self.find(r"\b(\d{1,3}(?:\.\d+)?)\s?(k|grand)\b")):
            self.prefs["max_price"] = _money(m[1], m[2])
        elif (m := self.find(r"\bcheaper\b|\bless expensive\b")) and self.state.get("max_price"):
            self.prefs["max_price"] = int(round(self.state["max_price"] * 0.85, -2))
        else:
            return
        self.take(m, "max_price")

    # -- words -------------------------------------------------------------------

    def words(self, inventory_models):
        for name, pattern in FEATURES.items():
            self.pick(pattern, "features", name)
        while m := self.find(rf"\b({COLORS}){INSIDE}\b"):    # "black leather" before plain colours
            self.add("interior_color", m[1].lower())
            if "leather" in m[0].lower():
                self.add("features", LEATHER)
            self.take(m, "interior_color")
        self.pick(r"leather(?: seats?| interior| upholstery)?", "features", LEATHER)

        names = {*MODELS, *(str(n) for n in inventory_models or () if re.search(r"[A-Za-z].|.[A-Za-z]", str(n or "")))}
        for name in sorted(names, key=lambda n: (-len(n), n)):
            if name.lower() in WORDY_MODELS or len(name) < 3:
                self.pick(re.escape(name), "model", name, flags=0)
            else:
                spelled = re.escape(name).replace(r"\-", r"-?\s?").replace(r"\ ", r"[- ]?")
                self.pick(NICKNAMES.get(name, spelled), "model", name)
        self.pick(r"(?<=[Rr][Aa][Mm] )1500", "model", "1500")
        for name, pattern in MAKES.items():
            self.pick(pattern, "brand", name)
        for name, pattern in WORDY_MAKES.items():
            self.pick(pattern, "brand", name, flags=0)

        for name, pattern in DRIVES.items():
            self.pick(pattern, "drivetrain", name, many=False)
        for name, pattern in FUELS.items():
            self.pick(pattern, "fuel_type", name)
        for name, pattern in GEARBOXES.items():
            self.pick(pattern, "transmission", name, many=False)
        for name, pattern in BODIES.items():
            self.pick(pattern, "body_type", name)
        for color in COLORS.split("|"):
            self.pick(color, "exterior_color", "gray" if color.startswith("gr[") else color)


def parse(text, state=None, inventory_models=None):
    """Return (preferences, spans). Unrecognised words are simply left alone."""
    reader = _Reader(text or "", state)
    reader.finance()
    reader.mileage()
    reader.size()
    reader.years()
    reader.price()
    reader.words(inventory_models)
    reader.spans.sort(key=lambda s: s["start"])
    return reader.prefs, reader.spans
