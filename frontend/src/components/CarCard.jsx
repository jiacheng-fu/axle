import React, { useState } from "react";
import { carName, miles, money } from "../words.js";
import CarArt from "./CarArt.jsx";

const MARKS = {
  met: <path d="M3.5 8.5l3 3 6-7" />,
  near: <path d="M3 9.5c1.7-3 3.300-3 5-1.500s3.300 1.500 5-1.500" />,
  miss: <path d="M4 4l8 8M12 4l-8 8" />,
  unknown: <path d="M5.500 6a2.500 2.500 0 1 1 3.600 2.200c-.7.4-1.100.8-1.100 1.600M8 12.600v.1" />,
};
const MEANING = { met: "Yes", near: "Close", miss: "No", unknown: "Not stated" };

export function Checks({ checks }) {
  return (
    <ul className="checks">
      {checks.map((check, i) => (
        <li key={i} className={check.status}>
          <svg viewBox="0 0 16 16" role="img" aria-label={MEANING[check.status]}>{MARKS[check.status]}</svg>
          {check.text}
        </li>
      ))}
    </ul>
  );
}

/** Dealer photos disappear without warning: skip dead ones, and draw the car if none are left. */
export function Photos({ car, strip = false }) {
  const [dead, setDead] = useState([]);
  const [at, setAt] = useState(0);
  const urls = (car.image_urls || []).filter((url) => !dead.includes(url));
  const now = Math.min(at, urls.length - 1);
  if (!urls.length) return <div className="photo"><CarArt body={car.body} color={car.exterior_color} /></div>;
  const step = (by) => setAt((now + by + urls.length) % urls.length);
  return (
    <div className={strip ? "photos" : undefined}>
      <div className="photo">
        <img src={urls[now]} alt={`${car.exterior_color || ""} ${carName(car)}`.trim()} loading={strip ? "eager" : "lazy"}
          onError={() => setDead((d) => [...d, urls[now]])} />
        {!strip && urls.length > 1 && (
          <>
            <button className="flip prev" onClick={() => step(-1)} aria-label="Previous photo">‹</button>
            <button className="flip next" onClick={() => step(1)} aria-label="Next photo">›</button>
          </>
        )}
      </div>
      {strip && urls.length > 1 && (
        <div className="strip">
          {urls.map((url, i) => (
            <button key={url} onClick={() => setAt(i)} aria-label={`Photo ${i + 1}`} aria-pressed={i === now}>
              <img src={url} alt="" onError={() => setDead((d) => [...d, url])} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Facts({ car }) {
  const { history: h, dealer: d } = car;
  return (
    <>
      <p className="price">
        {car.price ? money(car.price) : "Price not listed"}
        {car.monthly_payment > 0 && <small>about {money(car.monthly_payment)}/mo at {car.financing_info.apr_percent}%</small>}
      </p>
      <p className="facts">
        {[car.mileage != null && miles(car.mileage), car.drivetrain, h?.accidents === 0 && "no reported accidents",
          h?.accidents > 0 && `${h.accidents} reported accident${h.accidents > 1 ? "s" : ""}`, h?.owners === 1 && "one owner",
        ].filter(Boolean).join(", ")}
      </p>
      {d?.name && <p className="dealer">{d.name}{d.distance && <>, {d.distance.replace(" miles", " mi")} away</>}</p>}
    </>
  );
}

function Actions({ car, garage }) {
  const picked = garage.isPicked(car);
  const saved = garage.isSaved(car);
  return (
    <div className="actions">
      {car.source_url && <a href={car.source_url} target="_blank" rel="noreferrer">See listing</a>}
      <button onClick={() => garage.togglePicked(car)} aria-pressed={picked} disabled={!picked && garage.full}>
        {picked ? "Comparing" : "Compare"}
      </button>
      <button className="heart" onClick={() => garage.toggleSaved(car)} aria-pressed={saved}
        aria-label={saved ? `Remove ${carName(car)} from saved` : `Save ${carName(car)}`}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.500S3.500 15.500 3.500 9.300A4.700 4.700 0 0 1 12 6.600a4.700 4.700 0 0 1 8.500 2.700c0 6.200-8.500 11.200-8.500 11.200z" /></svg>
      </button>
    </div>
  );
}

const Name = ({ car, as: As }) => <As>{carName(car)}{car.trim && <span> {car.trim}</span>}</As>;

export function LeadCar({ car, garage }) {
  return (
    <article className="lead">
      <Photos car={car} strip />
      <div className="lead-text">
        <p className="score">{car.fits ? "Best match" : `Closest match, ${car.match_score_percent}%`}</p>
        <Name car={car} as="h2" />
        <Facts car={car} />
        <Checks checks={car.checks} />
        <Actions car={car} garage={garage} />
      </div>
    </article>
  );
}

export function CarGrid({ cars, garage }) {
  return (
    <div className="grid">
      {cars.map((car) => (
        <article key={car.id} className="card">
          <Photos car={car} />
          <div className="card-text">
            <Name car={car} as="h3" />
            <Facts car={car} />
            {!car.fits && <Checks checks={car.checks.filter((c) => c.status !== "met")} />}
            <Actions car={car} garage={garage} />
          </div>
        </article>
      ))}
    </div>
  );
}
