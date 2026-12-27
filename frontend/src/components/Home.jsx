import React, { useRef, useState } from "react";
import Place from "./Place.jsx";

const EXAMPLES = [
  "AWD SUV under $30k with less than 60k miles",
  "Hybrid under $400 a month, 3k down",
  "Manual convertible under $15k, not white",
];

export default function Home({ place, onStart }) {
  const [text, setText] = useState("");
  const [where, setWhere] = useState(place);
  const [error, setError] = useState("");
  const box = useRef(null);

  const submit = (event) => {
    event?.preventDefault();
    if (!text.trim()) {
      setError("Say what you're after first. A budget and a body type is plenty.");
      box.current.focus();
    } else if (!/^\d{5}$/.test(where.zip)) {
      setError("Enter a 5-digit US zip code.");
    } else {
      onStart(text.trim(), where);
    }
  };

  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return (
    <main className="home">
      <video className="road" autoPlay={!still} muted loop playsInline poster="/road.jpg" aria-hidden="true">
        <source src="/road.mp4" type="video/mp4" />
      </video>
      <div className="home-in">
        <h1>Just tell us what you want.</h1>
        <p className="lede">Describe the car the way you'd say it out loud. Axle ranks real used cars near you.</p>
        <form className="ask" onSubmit={submit}>
          <textarea
            ref={box} rows={2} maxLength={500} autoFocus value={text}
            aria-label="Describe the car you want"
            placeholder="A Toyota or Honda sedan, under $20k, not white"
            onChange={(e) => { setText(e.target.value); setError(""); }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) submit(e); }}
          />
          <div className="ask-row">
            <Place value={where} onChange={setWhere} />
            <button className="go">Find cars</button>
          </div>
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        <ul className="examples" aria-label="Examples">
          {EXAMPLES.map((example) => (
            <li key={example}>
              <button onClick={() => { setText(example); setError(""); box.current.focus(); }}>{example}</button>
            </li>
          ))}
        </ul>
      </div>
      <p className="home-foot">Free, no sign-up. Listings by <a href="https://www.auto.dev" target="_blank" rel="noreferrer">Auto.dev</a>.</p>
    </main>
  );
}
