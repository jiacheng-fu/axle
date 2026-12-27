"""Axle's API.

    GET  /             health
    GET  /dealers      dealers near a zip code
    POST /preferences  one message in plain English -> what it means + ranked cars
    POST /compare-chat a question about two cars (only when AI is switched on)

The API keeps nothing between requests: the browser holds the shopper's preferences
and sends them each time.
"""

import os
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import geo  # noqa: E402
import language  # noqa: E402
import understand  # noqa: E402
# Re-exported for axle_mcp, which runs the same engine in-process.
from ranking import (  # noqa: E402, F401
    calculate_max_affordable_price, calculate_monthly_payment, estimate_apr, rank_listings, relax_constraints)
from repository import MAX_RADIUS_MILES, get_area, get_dealers_near, get_listings_for_dealers  # noqa: E402, F401

app = FastAPI(title="Axle API")
_origins = [o.strip() for o in (os.getenv("ALLOWED_ORIGINS") or "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"], allow_headers=["content-type"])


class PreferenceInput(BaseModel):
    text: str = Field("", max_length=500)
    stage: Optional[str] = None               # older clients send "done"; accepted and ignored
    zip: Optional[str] = None
    state: Optional[dict] = None              # what the shopper has asked for so far
    radius: Optional[int] = None
    dealer_ids: Optional[list[str]] = None    # restrict to these dealers


class Turn(BaseModel):
    role: str
    text: str = Field(max_length=4000)


class CompareQuestion(BaseModel):
    car1: dict
    car2: dict
    question: str = Field(max_length=500)
    chat_history: list[Turn] = []


@app.get("/")
def health():
    return {"status": "ok"}


@app.get("/dealers")
def dealers(zip: str, radius: int = 50):
    z = geo.normalize_zip(zip)
    origin = geo.lookup(z) if z else None
    if origin is None:
        return {"valid": False, "error": "Please enter a valid 5-digit US zip code."}
    radius = max(1, min(radius, MAX_RADIUS_MILES))
    return {"valid": True, "zip": z, "radius": radius, "origin": {"lat": origin[0], "lng": origin[1]},
            "dealers": get_dealers_near(z, radius)}


def read_request(text: str, state: dict, listings: list) -> tuple:
    """(preferences, spans, reader). Rules always run: they place the underlines, and
    they stand in whenever the model is off or fails."""
    models = {(listing.get("vehicle") or {}).get("model") for listing in listings}
    found, spans = understand.parse(text, state, models)
    if language.is_enabled():
        try:
            return {**found, **language.extract(text)}, spans, "ai"
        except Exception as exc:  # noqa: BLE001
            print(f"[preferences] model unavailable, using rules: {type(exc).__name__}", flush=True)
    return found, spans, "rules"


def describe(results: list, understood: bool, text: str) -> str:
    fits = sum(1 for r in results if r["fits"])
    if text and not understood:
        return "I didn't catch a requirement in that. Try a budget, a body type, a make or a mileage limit."
    if not results:
        return "Nothing nearby is left once those are ruled out. Try a wider area."
    if not results[0]["checks"]:
        return f"{len(results)} cars nearby. Tell me what matters and I'll rank them."
    if fits:
        cars = f"{fits} {'car fits' if fits == 1 else 'cars fit'}"
        unsure = [c["text"].removeprefix("Ask about ") for c in results[0]["checks"] if c["status"] == "unknown"]
        if unsure:
            return f"{cars} on everything the listings say. Ask the dealer about {' and '.join(unsure)}."
        if fits == len(results) >= 48:
            return f"Plenty of cars fit. Here are the best {fits}."
        return f"{cars} everything you asked for."
    notes = (results[0]["relaxations"] or []) if any(r["close"] for r in results) else []
    return "Nothing nearby fits all of that. " + (f"To find the closest, I {', '.join(notes)}." if notes else "These come closest.")


@app.post("/preferences")
def update_preferences(payload: PreferenceInput):
    state = dict(payload.state or {})
    zip_code = geo.normalize_zip(payload.zip or state.get("zip"))
    if zip_code is None or geo.lookup(zip_code) is None:
        raise HTTPException(422, "Please enter a valid 5-digit US zip code.")
    radius = max(1, min(payload.radius or 50, MAX_RADIUS_MILES))
    listings, source = get_area(zip_code, radius)

    text = payload.text.strip()
    if text.lower() == "show_results":
        text = ""
    found, spans, reader = read_request(text, state, listings) if text else ({}, [], None)
    state = language.merge_state(state, found)

    if payload.dealer_ids:
        wanted = set(payload.dealer_ids)
        listings = [l for l in listings if (l.get("_dealer") or {}).get("id") in wanted]
    results = rank_listings(state, listings)
    return {"state": state, "results": results, "bot_response": describe(results, bool(found), text),
            "spans": spans, "reader": reader, "source": source, "searched": len(listings),
            "ai": language.is_enabled()}


@app.post("/compare-chat")
def compare_chat(payload: CompareQuestion):
    if not language.is_enabled():
        raise HTTPException(503, "Questions are switched off on this site.")
    try:
        history = [turn.model_dump() for turn in payload.chat_history]
        return {"answer": language.discuss(payload.car1, payload.car2, payload.question, history)}
    except Exception as exc:  # noqa: BLE001
        print(f"[compare-chat] model unavailable: {type(exc).__name__}", flush=True)
        raise HTTPException(503, "The assistant can't answer right now.") from exc
