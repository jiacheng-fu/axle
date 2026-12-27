/** Turns preferences and cars into words. */

export const money = (n) => `$${Math.round(n).toLocaleString()}`;
export const miles = (n) => `${n.toLocaleString()} mi`;
export const carName = (car) => [car.year, car.make, car.model].filter(Boolean).join(" ");

const FEATURES = {
  "heated front seats": "Heated seats",
  "ventilated front seats": "Ventilated seats",
  "leather upholstery": "Leather",
  "power moonroof": "Sunroof",
  "navigation system": "Navigation",
  "exterior parking camera rear": "Backup camera",
  "blind spot sensor: warning": "Blind-spot warning",
  "parking sensors: front and rear w/rear camera": "Parking sensors",
  "distance pacing cruise control": "Adaptive cruise",
  "wireless phone connectivity: bluetooth": "Bluetooth",
  "trailer hitch receiver": "Tow hitch",
  "3rd row seats: split-bench": "Third row",
};

const list = (v) => (Array.isArray(v) ? v : [v]);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const joined = (v) => list(v).map(cap).join(" or ");

const LABELS = {
  body_type: joined,
  brand: joined,
  model: joined,
  drivetrain: String,
  fuel_type: joined,
  transmission: String,
  max_price: (v) => `Up to ${money(v)}`,
  min_price: (v) => `From ${money(v)}`,
  max_mileage: (v) => `Under ${miles(v)}`,
  min_year: (v) => `${v} or newer`,
  max_year: (v) => `${v} or older`,
  seating_capacity: (v) => `Seats ${v}+`,
  horsepower: (v) => `${v}+ hp`,
  exterior_color: (v) => `${joined(v)} paint`,
  interior_color: (v) => `${joined(v)} interior`,
  max_monthly_payment: (v) => `Up to ${money(v)}/mo`,
  down_payment: (v) => `${money(v)} down`,
  loan_term_months: (v) => `${v}-month loan`,
  credit_score: (v) => `Credit score ${v}`,
};

/** One removable chip per requirement: [{ id, label, remove(prefs) -> prefs }] */
export function chips(prefs) {
  const out = [];
  const without = (key) => (p) => {
    const next = { ...p };
    delete next[key];
    return next;
  };
  const withoutItem = (key, item) => (p) => {
    const rest = list(p[key]).filter((x) => x !== item);
    return rest.length ? { ...p, [key]: rest } : without(key)(p);
  };
  for (const [key, label] of Object.entries(LABELS)) {
    const value = prefs[key];
    if (value == null || value === "" || (Array.isArray(value) && !value.length)) continue;
    out.push({ id: key, label: label(value), remove: without(key) });
  }
  for (const f of prefs.features || []) {
    out.push({ id: `f:${f}`, label: FEATURES[f] || cap(f), remove: withoutItem("features", f) });
  }
  for (const a of prefs.avoid || []) {
    out.push({ id: `a:${a}`, label: `Not ${a}`, remove: withoutItem("avoid", a) });
  }
  return out;
}

/** The two-car verdict, from the listings' own numbers. */
export function verdict(a, b) {
  const points = { a: [], b: [] };
  const add = (diff, min, say) => {
    if (Math.abs(diff) >= min) points[diff > 0 ? "a" : "b"].push(say(Math.abs(diff)));
  };
  if (a.price && b.price) add(b.price - a.price, 250, (d) => `costs ${money(d)} less`);
  if (a.mileage != null && b.mileage != null) add(b.mileage - a.mileage, 1000, (d) => `has ${d.toLocaleString()} fewer miles`);
  if (a.year && b.year) add(a.year - b.year, 1, (d) => `is ${d} year${d > 1 ? "s" : ""} newer`);
  const hit = (c) => c.history?.accidents;
  if (hit(a) != null && hit(b) != null && !hit(a) !== !hit(b)) points[hit(a) ? "b" : "a"].push("has no reported accidents");
  return points;
}
