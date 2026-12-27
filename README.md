# Axle

Used-car search in plain English. Say "AWD SUV under $30k with less than 60k miles, not white" and Axle
ranks real cars at dealers near you, and shows what each one meets and what it doesn't.

**Live:** https://d1j3m9qdbgs5ik.cloudfront.net

![Results for a search, with the understood words underlined](docs/results.jpg)

## How it works

1. **Reading the request.** `backend/understand.py` finds budgets, mileage, years, makes, models, body types,
   colors, features, financing and exclusions ("not red", "no trucks"), and follow-ups ("cheaper", "lower
   miles"). It also returns where in the sentence each one was, so the page underlines exactly what was
   understood. A language model can do this step too, but it is optional and off by default.
2. **Finding cars.** `backend/autodev.py` gets used listings around the zip code from
   [Auto.dev](https://www.auto.dev). In a metro area it takes a slice of each body type and price band, so
   there is something for any request.
3. **Ranking.** `backend/ranking.py` checks each car against each requirement. The match percentage is the
   weighted share of *your* requirements the car meets; ties go to the better value. If nothing fits, it
   loosens the least important requirements first, over ten steps, and says what it changed.
4. **Comparing.** Pick two cars for a side-by-side, with the better number marked in each row.

If a listing doesn't mention something, Axle says "Ask about heated seats" and doesn't guess.

## Built to cost nothing

Axle is a public demo with no sign-in, so it assumes strangers will click everything.

| Risk | What stops it |
|---|---|
| Model charges | AI is off unless `AXLE_AI` is set, and `free` refuses any model that isn't free |
| Listings quota | Each area is cached for a week; calls stop at 80 a day and 900 a month, then sample cars take over |
| Losing count on AWS | No DynamoDB counter, no live calls |
| Traffic floods | API Gateway is limited to 5 requests a second |

Auto.dev's free plan needs no card and stops at its limit.

## Architecture

    CloudFront + S3      React + Vite
          |
    API Gateway          rate limit
          |
    Lambda               FastAPI through Mangum (Python 3.12, arm64)
          |
          +-- DynamoDB   shared listing cache, call counter
          +-- Auto.dev   used-car listings

Saved cars stay in the visitor's browser. Resources keep the project's old name, CarScout.

## Run it

Needs Python 3.11+ and Node 20+.

```bash
cd backend
python -m venv .venv && . .venv/Scripts/activate    # .venv/bin/activate on macOS and Linux
pip install -r requirements.txt
cp .env.example .env                                # optional: add an Auto.dev key for live cars
python -m uvicorn main:app --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

Without a key Axle uses 162 sample cars scraped in January 2026, and says so on the page.

### Tests

```bash
pip install -r axle_mcp/requirements.txt "moto[dynamodb]"
python -m pytest backend -q
python -m pytest axle_mcp/tests -q
```

### Deploy

```bash
pip install boto3 aws-sam-cli
python deploy.py
```

It uses your AWS credentials and `backend/.env`, updates the API, then builds and uploads the site.

## Use Axle from an AI agent (MCP)

`axle_mcp/` is a [Model Context Protocol](https://modelcontextprotocol.io) server, so
any MCP client, such as Cursor, can call Axle directly:
"find me an AWD SUV under $25k near 77840 and estimate the payment" becomes tool calls
against Axle's ranking engine.

| Tool | What it does |
|---|---|
| `search_used_cars` | Ranked listings near a zip code from structured filters (makes, models, years, budget, mileage, body type, drivetrain, colors, features). Reports any constraints Axle had to relax. |
| `find_dealers` | Dealers near a zip code, nearest first, with listing counts. |
| `estimate_monthly_payment` | Axle's loan formula with credit-score APR bands. |

All three are read-only.

### Setup

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r axle_mcp/requirements.txt
```

Then add it to your MCP client's server list, for example:

```json
{
  "mcpServers": {
    "axle": {
      "command": "/absolute/path/to/axle/backend/.venv/bin/python",
      "args": ["/absolute/path/to/axle/axle_mcp/server.py"]
    }
  }
}
```

With no configuration, the server runs Axle's ranking in-process over the bundled demo
inventory: no network and no keys. To search live inventory, set `AXLE_API_URL` to a
deployed Axle API (https only).

### How it is built

- **No model calls per search.** The agent is already a language model, so it turns plain
  English into filters itself. The server sends Axle structured preferences on the API path
  that ranks them as-is, which skips Axle's own extraction call.
- **The live quota is protected.**
  - Identical searches are cached for 15 minutes.
  - Each tool is limited to 20 calls a minute.
  - Local mode is pinned to the demo inventory, so it can never spend the listings quota by
    accident.
- **Dealer text is treated as untrusted.** A tool result goes straight into the agent's
  context, and listing text is written by third-party dealers.
  - The server returns an allowlist of fields only. Free-text dealer notes, spec sheets and
    images are never sent.
  - Short fields are stripped of invisible and bidirectional-override characters.
  - Any field that reads like an instruction ("ignore previous instructions", role tags,
    links) is withheld, and the result says how many fields were withheld.
- **Inputs are validated** before anything reaches Axle: 5-digit zip, bounded radius, years,
  prices and list sizes.

### Tests

```bash
backend/.venv/bin/python -m pytest axle_mcp/tests -q
```

The suite has 39 tests, and none of them need network access or API keys. It covers:
- ranking on the demo inventory;
- input validation;
- a poisoned listing whose injected text must not reach the agent;
- a negative control: all 2,983 feature strings in the real inventory pass the screen untouched;
- cache and rate-limit behaviour, using a fake clock;
- the live-API path, against a mocked transport;
- an end-to-end run that launches the server over stdio the way an MCP client does.

## Project structure

```
backend/     FastAPI app: understand.py, ranking.py, autodev.py, budget.py, language.py
frontend/    React + Vite site
axle_mcp/    MCP server: the same search and ranking as tools for AI agents
data/        sample cars, dealers, zip codes, and the original scrapers
```

Axle began at TAMUhack 2026 as a team prototype for a single Toyota dealership.
