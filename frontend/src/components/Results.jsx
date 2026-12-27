import React, { useEffect, useState } from "react";
import { chips } from "../words.js";
import { CarGrid, LeadCar } from "./CarCard.jsx";
import Place from "./Place.jsx";

/** The shopper's own words, with the understood ones underlined. */
function Said({ asks, prefs, pending }) {
  const live = (key) => prefs[key] != null || (key === "max_price" && prefs.min_price != null);
  if (!asks.length) return <p className="said is-reading">{pending}</p>;
  return (
    <p className="said">
      {asks.map(({ text, spans }, i) => {
        const parts = [];
        let at = 0;
        for (const s of spans) {
          if (s.start > at) parts.push(text.slice(at, s.start));
          const word = text.slice(s.start, s.end);
          parts.push(live(s.key) ? <mark key={s.start} style={{ "--n": parts.length }}>{word}</mark> : word);
          at = s.end;
        }
        parts.push(text.slice(at));
        return <span key={i}>{parts}{i < asks.length - 1 && <i> / </i>}</span>;
      })}
    </p>
  );
}

function Loading({ zip }) {
  return (
    <div className="loading" role="status">
      <div className="lane" aria-hidden="true" />
      <p>Checking the lots around {zip}. A new area takes a few seconds.</p>
    </div>
  );
}

export default function Results({ trip, place, data, busy, error, garage, onSay, onPrefs, onRetry, onMove }) {
  const [text, setText] = useState("");
  const [where, setWhere] = useState(place);
  useEffect(() => setWhere(place), [place]);

  const say = (event) => {
    event.preventDefault();
    if (!text.trim() || busy) return;
    onSay(text.trim());
    setText("");
  };
  const changePlace = (next) => {
    setWhere(next);
    if (/^\d{5}$/.test(next.zip) && (next.zip !== place.zip || next.radius !== place.radius)) onMove(next);
  };

  const cars = data?.results || [];
  const asked = cars[0]?.checks.length > 0;
  const fits = cars.filter((c) => c.fits);
  // With no perfect car the best compromise leads; far-off cars are not worth showing.
  const others = cars.filter((c) => !c.fits && (!asked || c.match_score_percent >= 45)).slice(0, asked ? 12 : 48);
  const [lead, ...rest] = asked ? (fits.length ? fits : others) : [];

  return (
    <>
      <section className="request">
        <div className="request-in">
          <Said asks={trip.asks} prefs={trip.prefs} pending={trip.pending} />
          {trip.asks.length > 0 && (
            <ul className="chips" aria-label="What Axle is looking for">
              {chips(trip.prefs).map((chip) => (
                <li key={chip.id}>
                  <button onClick={() => onPrefs(chip.remove(trip.prefs))} disabled={busy} aria-label={`Remove: ${chip.label}`}>
                    {chip.label}<span aria-hidden="true">×</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="tune">
            <form onSubmit={say}>
              <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500}
                aria-label="Add or change something" placeholder="Change anything: not white, cheaper, 2021 or newer" />
              <button className="go" disabled={busy || !text.trim()}>Update</button>
            </form>
            <Place value={where} onChange={changePlace} />
          </div>
        </div>
      </section>

      <main className={`page ${busy && data ? "is-busy" : ""}`} aria-busy={busy}>
        {error && (
          <p className="notice" role="alert">{error} <button onClick={onRetry}>Try again</button></p>
        )}
        {!data && busy && <Loading zip={place.zip} />}
        {data && (
          <>
            <h1 className="answer" aria-live="polite">{data.bot_response}</h1>
            {data.source === "sample" && (
              <p className="notice">These are sample cars from January 2026, not live listings. Live listings are
                unavailable for this area right now.</p>
            )}
            {lead && <LeadCar key={lead.id} car={lead} garage={garage} />}
            {rest.length > 0 && <CarGrid cars={rest} garage={garage} />}
            {asked && fits.length > 0 && others.length > 0 && (
              <>
                <h2>Close, but not quite</h2>
                <CarGrid cars={others} garage={garage} />
              </>
            )}
            {!asked && <CarGrid cars={others} garage={garage} />}
          </>
        )}
      </main>
    </>
  );
}
