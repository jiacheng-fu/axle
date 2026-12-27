import React, { useState } from "react";
import { askAboutTwo } from "../api.js";
import { carName, miles, money, verdict } from "../words.js";
import { Photos } from "./CarCard.jsx";

// [label, value to show, number where bigger is better (optional)]
const ROWS = [
  ["Price", (c) => c.price && money(c.price), (c) => (c.price ? -c.price : null)],
  ["Monthly", (c) => c.monthly_payment > 0 && `${money(c.monthly_payment)} for ${c.financing_info.term_months} months`],
  ["Mileage", (c) => c.mileage != null && miles(c.mileage), (c) => c.mileage != null && -c.mileage],
  ["Year", (c) => c.year, (c) => c.year],
  ["Accidents", (c) => c.history?.accidents != null && (c.history.accidents || "None reported"), (c) => c.history?.accidents != null && -c.history.accidents],
  ["Owners", (c) => c.history?.owners, (c) => (c.history?.owners ? -c.history.owners : null)],
  ["Body", (c) => c.body],
  ["Drivetrain", (c) => c.drivetrain],
  ["Engine", (c) => c.engine],
  ["Horsepower", (c) => c.horsepower, (c) => c.horsepower],
  ["Fuel", (c) => c.fuel_type],
  ["Transmission", (c) => c.transmission],
  ["Seats", (c) => c.seating_capacity],
  ["Exterior", (c) => c.exterior_color],
  ["Interior", (c) => c.interior_color],
  ["Dealer", (c) => c.dealer?.name && `${c.dealer.name}${c.dealer.distance ? `, ${c.dealer.distance}` : ""}`],
];

const sentence = (points) =>
  points.length < 2 ? points[0] : `${points.slice(0, -1).join(", ")} and ${points[points.length - 1]}`;

function Ask({ cars }) {
  const [chat, setChat] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (event) => {
    event.preventDefault();
    const question = text.trim();
    if (!question || busy) return;
    setText("");
    setBusy(true);
    const before = chat;
    setChat([...before, { role: "user", text: question }]);
    let reply;
    try {
      reply = (await askAboutTwo(cars[0], cars[1], question, before)).answer;
    } catch (e) {
      reply = e.message;
    }
    setChat([...before, { role: "user", text: question }, { role: "bot", text: reply }]);
    setBusy(false);
  };
  return (
    <section className="chat">
      <h2>Ask about these two</h2>
      <div aria-live="polite">
        {chat.map((turn, i) => <p key={i} className={turn.role}>{turn.text}</p>)}
        {busy && <p className="bot">Thinking…</p>}
      </div>
      <form onSubmit={send}>
        <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500} aria-label="Your question"
          placeholder="Which is cheaper to keep running?" />
        <button className="go" disabled={busy || !text.trim()}>Ask</button>
      </form>
    </section>
  );
}

export default function Compare({ cars, ai }) {
  const [a, b] = cars;
  const points = verdict(a, b);
  const names = carName(a) === carName(b) ? ["The first one", "The second one"] : [`The ${a.make} ${a.model}`, `The ${b.make} ${b.model}`];
  const lines = [points.a.length && `${names[0]} ${sentence(points.a)}.`, points.b.length && `${names[1]} ${sentence(points.b)}.`].filter(Boolean);
  return (
    <main className="page compare">
      <h1 className="answer">{lines.join(" ") || "On paper, there is almost nothing between these two."}</h1>
      <table>
        <thead>
          <tr>
            <td />
            {cars.map((car) => (
              <th key={car.id} scope="col">
                <Photos car={car} />
                {carName(car)}{car.trim && <span> {car.trim}</span>}
                {car.source_url && <a href={car.source_url} target="_blank" rel="noreferrer">See listing</a>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([label, show, rate]) => {
            const shown = cars.map(show);
            if (!shown[0] && !shown[1]) return null;
            const [x, y] = rate ? cars.map(rate) : [];
            const comparable = Number.isFinite(x) && Number.isFinite(y) && x !== y;
            const better = comparable ? (x > y ? 0 : 1) : -1;
            return (
              <tr key={label}>
                <th scope="row">{label}</th>
                {shown.map((value, i) => (
                  <td key={i} className={better === i ? "better" : undefined}>
                    {value || "Not listed"}{better === i && <span className="sr"> (better)</span>}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      {ai && <Ask cars={cars} />}
    </main>
  );
}
