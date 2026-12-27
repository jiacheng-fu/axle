"""Reading requests, ranking cars, and never spending money.  No network, no keys.

    python -m pytest backend -q
"""

import os

os.environ["CARSCOUT_DATA_SOURCE"] = "seed"
os.environ.pop("AXLE_AI", None)

import datetime  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import autodev  # noqa: E402
import budget  # noqa: E402
import language  # noqa: E402
import main  # noqa: E402
from ranking import rank_listings  # noqa: E402
from understand import parse  # noqa: E402

YEAR = datetime.date.today().year


# ---------------------------------------------------------------- reading

@pytest.mark.parametrize("text, expected", [
    ("AWD SUV under 25k with heated seats",
     {"drivetrain": "AWD", "body_type": ["SUV"], "max_price": 25000, "features": ["heated front seats"]}),
    ("a Toyota or Honda sedan, less than 60k miles, max $22,500",
     {"brand": ["Honda", "Toyota"], "body_type": ["Sedan"], "max_mileage": 60000, "max_price": 22500}),
    ("truck between 20 and 35k, 2019 or newer", {"body_type": ["Truck"], "min_price": 20000, "max_price": 35000, "min_year": 2019}),
    ("$15-20k hatchback", {"body_type": ["Hatchback"], "min_price": 15000, "max_price": 20000}),
    ("15k to 20k", {"min_price": 15000, "max_price": 20000}),
    ("around $30k", {"min_price": 25500, "max_price": 33000}),
    ("under 25", {"max_price": 25000}),
    ("my budget is 18,000", {"max_price": 18000}),
    ("2018-2021 Civic", {"min_year": 2018, "max_year": 2021, "model": ["Civic"]}),
    ("newer than 2020", {"min_year": 2021}),
    ("nothing older than... less than 5 years old", {"min_year": YEAR - 5}),
    ("SUV, not red, no Jeep", {"body_type": ["SUV"], "avoid": ["Jeep", "red"]}),
    ("anything but a truck", {"avoid": ["Truck"]}),
    ("black leather interior, white outside", {"interior_color": ["black"], "features": ["leather upholstery"], "exterior_color": ["white"]}),
    ("under $400 a month with 3k down, credit score 720",
     {"max_monthly_payment": 400, "payment_method": "finance", "down_payment": 3000, "credit_score": 720}),
    ("third row for a family", {"seating_capacity": 7}),
    ("7 seater minivan", {"seating_capacity": 7, "body_type": ["Minivan"]}),
    ("manual hybrid", {"transmission": "Manual", "fuel_type": ["Hybrid"]}),
    ("f150 or silverado", {"model": ["Silverado 1500", "F-150"]}),
    ("Ram 1500 4x4", {"brand": ["Ram"], "model": ["1500"], "drivetrain": "4WD"}),
    ("Ford Focus", {"brand": ["Ford"], "model": ["Focus"]}),
    ("at least 300 hp", {"horsepower": 300}),
    ("low miles", {"max_mileage": 60000}),
])
def test_reads_plain_english(text, expected):
    found, _ = parse(text)
    order = lambda d: {k: sorted(v) if isinstance(v, list) else v for k, v in d.items()}
    assert order(found) == order(expected)


@pytest.mark.parametrize("text", ["something reliable", "a good fit for my commute", "within 50 miles of me",
                                  "my focus is safety", "hello", "", "I drive 20 miles a day", "minimal fuss"])
def test_does_not_invent_requirements(text):
    assert parse(text) == ({}, [])


def test_follow_ups_adjust_what_was_asked():
    assert parse("cheaper", {"max_price": 20000})[0] == {"max_price": 17000}
    assert parse("lower miles please", {"max_mileage": 80000})[0] == {"max_mileage": 60000}
    assert parse("cheaper")[0] == {}


def test_spans_point_at_the_words():
    text = "AWD SUV under $25k, not red"
    _, spans = parse(text)
    assert [(text[s["start"]:s["end"]], s["key"]) for s in spans] == [
        ("AWD", "drivetrain"), ("SUV", "body_type"), ("under $25k", "max_price"), ("not red", "avoid")]


# ---------------------------------------------------------------- ranking

def car(id, **facts):
    vehicle = {"make": "Toyota", "model": id, "year": 2020, "price_usd": 20000, "odometer_miles": 40000,
               "body_style": "SUV", "drivetrain": "AWD", "exterior_color": "White", **facts}
    return {"id": id, "vehicle": vehicle, "image_urls": ["x"], "highlighted_features_raw": []}


ASK = {"body_type": ["SUV"], "drivetrain": "AWD", "max_price": 25000}


def test_meeting_everything_is_a_full_match():
    top, other = rank_listings(ASK, [car("fwd", drivetrain="FWD", price_usd=9000), car("right")])
    assert (top["id"], top["match_score_percent"], top["fits"]) == ("right", 100, True)
    assert other["match_score_percent"] < 100 and not other["fits"]


def test_equal_matches_are_ordered_by_value():
    ranked = rank_listings(ASK, [car("tired", odometer_miles=95000), car("fresh", odometer_miles=20000)])
    assert [r["id"] for r in ranked] == ["fresh", "tired"]


def test_compromises_are_reported_and_never_called_matches():
    top = rank_listings(ASK, [car("dear", price_usd=27000)])[0]
    assert top["relaxations"] == ["raised the budget to $28,750"]
    assert not top["fits"] and top["match_score_percent"] < 100
    assert "$2,000 over budget" in [c["text"] for c in top["checks"]]


def test_unlisted_features_are_questions_not_failures():
    top = rank_listings({**ASK, "features": ["heated front seats"]}, [car("quiet")])[0]
    assert top["fits"] and top["checks"][-1] == {"key": "feature", "status": "unknown", "text": "Ask about heated seats"}


def test_avoided_things_never_appear():
    ranked = rank_listings({"avoid": ["red", "Truck"]}, [car("a", exterior_color="Red"), car("b", body_style="Pickup Truck"), car("c")])
    assert [r["id"] for r in ranked] == ["c"]
    assert rank_listings({"avoid": ["red"]}, [car("a", exterior_color="Red")]) == []


def test_monthly_budget_sets_the_price_limit():
    top = rank_listings({"max_monthly_payment": 400}, [car("ok"), car("dear", price_usd=30000)])[0]
    assert top["id"] == "ok" and top["monthly_payment"] < 400


# ---------------------------------------------------------------- the API

api = TestClient(main.app)


def search(text, **extra):
    return api.post("/preferences", json={"text": text, "zip": "78701", "radius": 250, **extra})


def test_search_end_to_end():
    data = search("Toyota truck under 40k").json()
    assert data["source"] == "sample" and data["reader"] == "rules" and data["ai"] is False
    assert data["results"][0]["fits"] and data["results"][0]["body"] == "Truck"
    refined = search("not white", state=data["state"]).json()
    assert refined["state"]["body_type"] == ["Truck"] and refined["state"]["avoid"] == ["white"]


def test_admits_when_it_understood_nothing():
    assert "didn't catch" in search("something nice").json()["bot_response"]


def test_does_not_claim_what_a_listing_never_said():
    results = rank_listings({**ASK, "features": ["heated front seats"]}, [car("quiet")])
    assert main.describe(results, True, "x") == (
        "1 car fits on everything the listings say. Ask the dealer about heated seats.")


def test_bad_zip_is_a_clear_error():
    assert api.post("/preferences", json={"text": "suv", "zip": "00000"}).status_code == 422
    assert api.get("/dealers", params={"zip": "abc"}).json()["valid"] is False


# ---------------------------------------------------------------- never a bill

def test_ai_stays_off_unless_switched_on(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key")
    assert not language.is_enabled()
    monkeypatch.setattr(language, "MODEL_SMART", "google/gemini-2.5-flash")
    monkeypatch.setenv("AXLE_AI", "free")
    assert not language.is_enabled(), "'free' must refuse a model that charges"
    monkeypatch.setenv("AXLE_AI", "paid")
    assert language.is_enabled()
    monkeypatch.delenv("AXLE_AI")
    assert api.post("/compare-chat", json={"car1": {}, "car2": {}, "question": "?"}).status_code == 503


def test_listing_calls_stop_at_the_daily_cap(monkeypatch, tmp_path):
    monkeypatch.setattr(budget, "_FILE", str(tmp_path / "b" / "budget.json"))
    monkeypatch.setattr(budget, "DAILY", 3)
    monkeypatch.setattr(budget.dynamo_cache, "is_enabled", lambda: False)
    assert [budget.spend() for _ in range(5)] == [True, True, True, False, False]


def test_lambda_without_a_counter_never_spends(monkeypatch):
    monkeypatch.setattr(budget, "_ON_LAMBDA", True)
    monkeypatch.setattr(budget.dynamo_cache, "is_enabled", lambda: False)
    assert budget.spend() is False


# ---------------------------------------------------------------- live listings

ITEM = {"vin": "V1", "location": [-97.7, 30.3],
        "vehicle": {"make": "Toyota", "model": "Camry", "year": 2021, "bodyStyle": "Car", "style": "4dr Sedan", "fuel": "Gasoline", "type": "Hybrid"},
        "retailListing": {"price": 21000, "miles": 30000, "dealer": "A & B", "used": True, "photoCount": 40,
                          "primaryImage": "https://retail.photos.vin/V1-1.jpg", "vdp": "javascript:alert(1)"},
        "history": {"accidentCount": 0, "ownerCount": 1}}


def test_live_listing_is_normalised():
    listing = autodev._normalize(ITEM, (30.27, -97.74))
    assert listing["vehicle"]["body_style"] == "Sedan" and listing["vehicle"]["fuel_type"] == "Hybrid"
    assert listing["image_urls"][1] == "https://retail.photos.vin/V1-2.jpg" and len(listing["image_urls"]) == autodev.PHOTOS
    assert listing["source_url"] == ""
    assert listing["history"] == {"accidents": 0, "owners": 1}


def test_new_cars_and_cars_without_a_price_are_dropped():
    assert autodev._normalize({**ITEM, "retailListing": {**ITEM["retailListing"], "used": False}}, None) is None
    assert autodev._normalize({**ITEM, "retailListing": {}}, None) is None


def test_small_areas_are_read_whole_and_big_ones_sampled():
    assert autodev._plan(12) == []
    assert autodev._plan(45) == [{"page": 2}, {"page": 3}]
    big = autodev._plan(30000)
    assert len(big) == len(autodev.SLICES) and {c["vehicle.bodyStyle"] for c in big} == {"SUV", "Car", "Truck", "Minivan"}
