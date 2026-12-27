import React from "react";

/** A side view for cars whose photos are missing, in the car's own body style and paint. */
const SHAPES = {
  Sedan: {
    body: "M14 72c-3 0-5-2-5-6l2-11c1-5 5-7 12-8l30-4 22-15c4-3 9-4 15-4h32c7 0 12 2 17 6l17 14 24 4c8 1 11 5 11 11v7c0 4-2 6-6 6z",
    glass: ["M64 43l17-12c3-2 6-3 10-3h13v15z", "M110 28h12c5 0 9 1 12 4l13 11h-37z"],
  },
  SUV: {
    body: "M14 72c-3 0-5-2-5-6V52c0-5 3-8 10-9l28-4 18-17c4-4 8-5 14-5h66c8 0 13 2 17 8l10 16c12 2 17 5 17 13v12c0 4-2 6-6 6z",
    glass: ["M58 39l14-13c2-2 5-3 9-3h20v16z", "M107 23h34v16h-34z", "M147 23h5c4 0 7 1 9 5l6 11h-20z"],
  },
  Truck: {
    body: "M14 72c-3 0-5-2-5-6V53c0-5 3-8 10-9l28-4 16-15c4-4 8-5 14-5h28c5 0 7 2 8 6l3 16h70c3 0 5 2 5 5v19c0 4-2 6-6 6z",
    glass: ["M58 40l12-11c2-2 5-3 9-3h6v14z", "M91 26h11c2 0 3 1 3 2l3 12H91z"],
  },
  Minivan: {
    body: "M14 72c-3 0-5-2-5-6V55c0-4 2-7 6-9l22-8 28-19c4-3 8-4 14-4h76c9 0 14 3 17 9l8 18c3 2 5 5 5 10v14c0 4-2 6-6 6z",
    glass: ["M50 38l21-14c3-2 6-3 10-3h16v17z", "M103 21h32v17h-32z", "M141 21h13c5 0 8 1 10 5l5 12h-28z"],
  },
};
SHAPES.Hatchback = {
  body: "M20 72c-3 0-5-2-5-6l1-12c1-4 4-7 11-8l28-5 22-16c4-3 9-4 15-4h38c7 0 11 2 15 7l12 15c7 2 10 5 10 11v12c0 4-2 6-6 6z",
  glass: ["M66 41l17-12c3-2 6-3 10-3h11v15z", "M110 26h19c5 0 8 1 11 5l8 10h-38z"],
};
SHAPES.Coupe = {
  body: "M14 72c-3 0-5-2-5-6l2-10c1-5 5-7 12-8l36-4 24-14c5-3 10-4 16-4h20c8 0 14 2 21 6l22 12 21 4c7 1 10 5 10 11v7c0 4-2 6-6 6z",
  glass: ["M70 44l20-12c4-2 7-3 11-3h20c7 0 11 1 17 4l19 11z"],
};
SHAPES.Convertible = { body: "M14 72c-3 0-5-2-5-6l2-10c1-5 5-7 12-8l42-4h92l24 4c7 1 10 5 10 11v7c0 4-2 6-6 6z", glass: ["M66 44l15-14h4l-9 14z"] };
SHAPES.Wagon = SHAPES.SUV;

const PAINT = [
  [/black|ebony|midnight|obsidian/, "#2b2f38"], [/white|pearl|ivory|snow/, "#f3f4f6"], [/silver|steel/, "#c3c9d1"],
  [/gr[ae]y|granite|charcoal|graphite|magnetic/, "#7d8592"], [/red|maroon|ruby|crimson/, "#b3262e"], [/blue|navy/, "#2f5fa8"],
  [/green/, "#3f6b4d"], [/orange|copper/, "#d2691e"], [/yellow|gold/, "#d9a514"], [/brown|bronze|mocha/, "#6d4c3a"], [/beige|tan|sand/, "#c9b795"],
];

export default function CarArt({ body, color }) {
  const shape = SHAPES[body] || SHAPES.Sedan;
  const paint = PAINT.find(([name]) => name.test((color || "").toLowerCase()))?.[1] || "#9aa3b2";
  return (
    <svg className="art" viewBox="-14 0 228 104" role="img" aria-label={`Drawing of a ${body || "car"}; no photo available`}>
      <path className="art-lane" d="M-14 90h228" />
      <path d={shape.body} fill={paint} stroke="#0f1420" strokeOpacity=".22" />
      {shape.glass.map((d) => <path key={d} d={d} fill="#0f1420" fillOpacity=".72" />)}
      {[48, 152].map((x) => (
        <g key={x}>
          <circle cx={x} cy="72" r="17" fill="#171c27" />
          <circle cx={x} cy="72" r="8.500" fill="#aab2c0" />
        </g>
      ))}
    </svg>
  );
}
