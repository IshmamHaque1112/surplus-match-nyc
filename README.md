# Surplus Match NYC

An AI agent that takes a surplus food donation, finds the best NYC pantry, drafts an offer for you to approve, and tries the next pantry if the first says no. A second tab helps residents find food nearby.

## Start it

You need Python 3.11 or newer.

**Windows:** unzip the folder, then double-click `run_windows.bat`.

**Mac or Linux:**

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/streamlit run app.py
```

It opens at http://localhost:8501. With no API key it runs the scripted offline demo.

## Use Claude

1. Open `.env` in a text editor.
2. Put your key after `ANTHROPIC_API_KEY=` and save.
3. Stop the app (Ctrl+C) and start it again.

The blue "Offline demo" bar disappears when Claude is in use. Never commit `.env`; `.gitignore` already excludes it.

To go back to the offline demo, for example if the Wi-Fi fails, set `DEMO_MODE=true`.

## Put it online

This is a Streamlit app, so Streamlit Community Cloud is the simplest free host.

1. Sign in at https://share.streamlit.io with GitHub and allow access to private repos.
2. Create an app from this repo, branch `main`, main file `app.py`.
3. In **Advanced settings**, paste this into **Secrets** with your own values:

```
ANTHROPIC_API_KEY = "your-key"
CLAUDE_MODEL = "claude-sonnet-5-5"
DEMO_PASSCODE = "a long code for your team"
```

4. Deploy, then make the app public in its sharing settings.

Visitors get the scripted samples. Only people with the passcode can use live Claude, so strangers can't spend your credit.

## Main demo

1. Choose **Main demo: first pantry says no**, then **Find a pantry**.
2. Read the agent's reason and approve the offer. The pantry declines because its fridge is full.
3. The agent picks the next site. Approve it, and that pantry accepts.

With Claude on, wording and choices can vary, so practice it a few times. The offline demo is the same every time.

## Who decides what

| Claude | Plain Python (cannot be overridden) |
|---|---|
| Reads the donation and asks about missing details | Distance, deadline, space and refrigeration rules |
| Picks from the top 3 and explains why | Ranking: half need score, half nearness |
| Writes the offer and reacts to a "no" | Nothing is sent without approval of that exact message |
| Writes a call script for backup places | No repeat offers, at most 5 offers and 15 AI calls |

## Data

| File in `data/` | Used for |
|---|---|
| `epa_pantries_soup_kitchens_nyc.csv` | 91 rows that accept donations, grouped into 80 sites. Only these get offers |
| `nyc_need_by_neighborhood.csv` | Need scores and neighborhood positions |
| `CFC_ACTIVE.pdf` | City list of 580 programs: phones, public hours, first-choice backup leads |
| `feed_america_food_sites_nyc.csv` | Second-choice backup leads, after duplicates are removed |
| `epa_restaurants_nyc.csv`, `epa_food_stores_wholesale_nyc.csv` | Finding a donor business by name |
| `nyc_farmers_markets_2026.csv` | Markets as donors, and EBT markets for residents |
| `snap_ebt_retailers_nyc.csv` | EBT stores for residents |

Backup leads show up to five places, with two spots kept for Feed America so both lists appear.

`data/generated/` is already built. To rebuild it: `python scripts/parse_cfc.py`, `python scripts/geocode.py`, `python scripts/make_simulated.py`.

## What is simulated

Pantry replies, refrigeration, capacity and donation cutoff times. **No real pantry is contacted.** Do not present a simulated reply as something a real organization said.

## Known limits

- Same-day donations only. The donor location is a neighborhood, a market or a business from EPA's list, not a typed street address.
- Distances are straight lines. Travel time is 30 minutes for pickup plus 5 minutes a mile.
- Public hours are when residents can visit. Nobody publishes donation hours, so they are not used for matching.
- EPA's business list dates from 2021, and its surplus amounts are estimates that include scraps.
- In the city list, 23 programs have no phone, 3 have day text that can't be read for certain, and 7 have unclear times. The app shows the original text instead of guessing. 9 programs couldn't be placed by address: 8 are shown as approximate, and 1 is left off the maps and lists.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

## Credits

U.S. EPA Excess Food Opportunities Map (use is limited to food recovery), NYC Open Data, NYC Community Food Connection, USDA SNAP Retailer Locator, Feed America (feedam.org, CC BY 4.0), U.S. Census geocoder, OpenStreetMap and CARTO map tiles. Fonts: Lobster and Carlito (SIL Open Font License). The banner and background are original drawings made by `scripts/make_art.py`.
