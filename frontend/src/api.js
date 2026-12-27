const API = import.meta.env.VITE_API_BASE || "http://localhost:8000";

async function post(path, body) {
  let response;
  try {
    response = await fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Couldn't reach Axle. Check your connection and try again.");
  }
  if (response.status === 429) throw new Error("Lots of people are searching right now. Try again in a moment.");
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "That search didn't go through. Try again.");
  }
  return data;
}

/** Reads `text`, folds it into `prefs`, and returns ranked cars. Empty text just re-ranks. */
export const search = ({ text = "", zip, radius, prefs = {} }) =>
  post("/preferences", { text, zip, radius, state: prefs });

export const askAboutTwo = (car1, car2, question, chat_history) =>
  post("/compare-chat", { car1, car2, question, chat_history });
