import React from "react";

/** "Within 50 miles of 78701". The API caches these exact distances. */
export default function Place({ value, onChange }) {
  return (
    <div className="place">
      <label>
        Within
        <select value={value.radius} onChange={(e) => onChange({ ...value, radius: Number(e.target.value) })}>
          {[10, 25, 50, 100, 250].map((n) => <option key={n} value={n}>{n} miles</option>)}
        </select>
      </label>
      <label>
        of
        <input
          value={value.zip} inputMode="numeric" autoComplete="postal-code" aria-label="Zip code" placeholder="Zip" size={5}
          onChange={(e) => onChange({ ...value, zip: e.target.value.replace(/\D/g, "").slice(0, 5) })}
        />
      </label>
    </div>
  );
}
