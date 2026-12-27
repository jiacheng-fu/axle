import React, { useCallback, useEffect, useRef, useState } from "react";
import { search } from "./api.js";
import Compare from "./components/Compare.jsx";
import Home from "./components/Home.jsx";
import Results from "./components/Results.jsx";
import { CarGrid } from "./components/CarCard.jsx";
import { carName } from "./words.js";

/** State that survives a refresh. Storage can be blocked, so failures are ignored. */
function useStored(store, key, initial) {
  const [value, setValue] = useState(() => {
    try {
      return JSON.parse(window[store].getItem(key)) ?? initial;
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try {
      window[store].setItem(key, JSON.stringify(value));
    } catch {
      /* private mode */
    }
  }, [store, key, value]);
  return [value, setValue];
}

export default function App() {
  const [place, setPlace] = useStored("localStorage", "axle.place", { zip: "78701", radius: 50 });
  const [saved, setSaved] = useStored("localStorage", "axle.saved", []);
  // asks: [{ text, spans }] - everything the shopper has said, in order.
  const [trip, setTrip] = useStored("sessionStorage", "axle.trip", null);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState("search"); // search | saved | compare
  const [picked, setPicked] = useState([]);
  const latest = useRef(0);

  const run = useCallback(async (where, asks, prefs, text) => {
    const ticket = ++latest.current;
    setBusy(true);
    setError("");
    try {
      const answer = await search({ ...where, text, prefs });
      if (ticket !== latest.current) return;
      const said = text ? [...asks, { text, spans: answer.spans }] : asks;
      setData(answer);
      setTrip({ asks: said, prefs: answer.state });
    } catch (e) {
      if (ticket === latest.current) setError(e.message);
    } finally {
      if (ticket === latest.current) setBusy(false);
    }
  }, [setTrip]);

  // Coming back after a refresh: the request is remembered, the cars are fetched again.
  useEffect(() => {
    if (trip) run(place, trip.asks, trip.prefs, trip.pending || "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const go = (next) => {
    setView(next);
    window.scrollTo(0, 0);
  };
  const start = (text, where) => {
    setPlace(where);
    setPicked([]);
    setData(null);
    setTrip({ asks: [], prefs: {}, pending: text });
    go("search");
    run(where, [], {}, text);
  };
  const reset = () => {
    latest.current++;
    setBusy(false);
    setTrip(null);
    setData(null);
    setError("");
    setPicked([]);
    go("search");
  };
  const move = (where) => {
    setPlace(where);
    run(where, trip.asks, trip.prefs, trip.pending || "");
  };

  const isSaved = (car) => saved.some((c) => c.id === car.id);
  const garage = {
    isSaved,
    toggleSaved: (car) => setSaved((all) => (isSaved(car) ? all.filter((c) => c.id !== car.id) : [car, ...all])),
    isPicked: (car) => picked.some((c) => c.id === car.id),
    full: picked.length === 2,
    togglePicked: (car) =>
      setPicked((all) => (all.some((c) => c.id === car.id) ? all.filter((c) => c.id !== car.id) : [...all, car].slice(0, 2))),
  };

  const home = view === "search" && !trip;
  return (
    <>
      <header className={`bar ${home ? "bar-over" : ""}`}>
        <button className="wordmark" onClick={reset} aria-label="Axle, new search">
          Axle<i>.</i>
        </button>
        <nav>
          {trip && view !== "search" && <button onClick={() => go("search")}>Back to results</button>}
          {trip && view === "search" && <button onClick={reset}>New search</button>}
          <button onClick={() => go("saved")} aria-current={view === "saved" ? "page" : undefined}>
            Saved{saved.length > 0 && <b>{saved.length}</b>}
          </button>
        </nav>
      </header>

      {home && <Home place={place} onStart={start} />}
      {view === "search" && trip && (
        <Results
          trip={trip} place={place} data={data} busy={busy} error={error} garage={garage}
          onSay={(text) => run(place, trip.asks, trip.prefs, text)}
          onPrefs={(prefs) => run(place, trip.asks, prefs, "")}
          onRetry={() => run(place, trip.asks, trip.prefs, trip.pending || "")}
          onMove={move}
        />
      )}
      {view === "saved" && (
        <main className="page">
          <h1>Saved cars</h1>
          {saved.length ? (
            <CarGrid cars={saved.map((c) => ({ ...c, checks: [] }))} garage={garage} />
          ) : (
            <p className="empty">Nothing saved yet. Tap the heart on a car and it stays here, in this browser.</p>
          )}
        </main>
      )}
      {view === "compare" && picked.length === 2 && <Compare cars={picked} ai={!!data?.ai} />}

      {view !== "compare" && picked.length > 0 && (
        <aside className="tray" aria-label="Compare">
          <p>
            {picked.map((car) => (
              <button key={car.id} onClick={() => garage.togglePicked(car)} aria-label={`Remove ${carName(car)}`}>
                {carName(car)} <span aria-hidden="true">×</span>
              </button>
            ))}
            {picked.length === 1 && <span>Pick one more to compare</span>}
          </p>
          <button className="go" disabled={picked.length < 2} onClick={() => go("compare")}>Compare</button>
        </aside>
      )}
      {!home && (
        <footer className="foot">
          <span>Listings by <a href="https://www.auto.dev" target="_blank" rel="noreferrer">Auto.dev</a>. Check details with the dealer.</span>
          <a href="https://github.com/jiacheng-fu/axle" target="_blank" rel="noreferrer">Source on GitHub</a>
        </footer>
      )}
    </>
  );
}
