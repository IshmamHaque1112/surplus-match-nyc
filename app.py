"""Surplus Match NYC. Run with:  streamlit run app.py"""
from __future__ import annotations

import hmac
import math
import os
import re
from datetime import datetime, time
from time import sleep

import pandas as pd
import pydeck as pdk
import streamlit as st
from dotenv import load_dotenv

from surplus_match.agent import DEFAULT_MODEL, MatchSession
from surplus_match.data import FOOD_STORE_TYPES, load_world
from surplus_match.demo import SAMPLES, DemoBrain
from surplus_match.geo import miles
from surplus_match.rules import NYC, RuleError
from surplus_match.schedule import status_on

load_dotenv()
st.set_page_config(page_title="Surplus Match NYC", page_icon="🥕", layout="wide")

GREEN, ORANGE, BLUE, GREY, RED = [31, 107, 74], [201, 98, 22], [38, 98, 168], [120, 130, 125], [176, 42, 48]
MARKET_NOTE = "May be closed for the season"


# Produce on mustard behind the page, canned food on green in the banner. All reading text sits
# on solid cream so it stays easy to read. Artwork comes from scripts/make_art.py.
STYLE = """<style>
.stApp { background: #d9a425 url(app/static/background.webp) center top / 1100px fixed; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"], .block-container {
  max-width: 1380px; width: calc(100% - 64px); margin: 28px auto 48px; padding: 0 44px 32px;
  background: #fffaf0; border-radius: 22px; overflow: clip; flex: 0 0 auto; height: auto; box-shadow: 0 14px 44px rgba(74, 48, 0, .38); }
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style) { display: none; }
.banner { margin: 0 -44px 10px; padding: 46px 44px 42px; min-height: 236px; display: flex;
  flex-direction: column; justify-content: center;
  background: linear-gradient(90deg, rgba(5,36,25,.94) 0%, rgba(5,36,25,.82) 38%, rgba(5,36,25,.12) 74%, rgba(5,36,25,0) 100%),
              #123f2c url(app/static/banner.webp) right center / auto 108%; }
.banner h1 { font-family: Lobster, "Brush Script MT", cursive; font-weight: 400; font-size: clamp(2.7rem, 5.4vw, 4.6rem);
  line-height: 1.1; letter-spacing: .01em; color: #fff6dc; margin: 0; padding: 0; }
.banner p { color: #f6ecd0; font-size: 1.28rem; max-width: 27rem; margin: .55rem 0 0; }
.banner a, .banner [data-testid="stHeaderActionElements"] { display: none; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * { color: #4c5646 !important; opacity: 1 !important; }
[data-testid="stCaptionContainer"] { font-size: .95rem; }
[data-testid="stChatMessage"] { background: #f5ecd4; padding-right: 1.4rem; }
textarea::placeholder, input::placeholder { color: #5d6654 !important; opacity: 1 !important; }
[data-testid="stTab"] p { font-size: 1.08rem; font-weight: 600; }
@media (max-width: 760px) {
  [data-testid="stMainBlockContainer"], .block-container { width: calc(100% - 16px); margin: 8px auto; padding: 0 18px 20px; }
  .banner { margin: 0 -18px 8px; padding: 34px 18px; min-height: 190px;
    background: linear-gradient(rgba(5,36,25,.8), rgba(5,36,25,.8)), url(app/static/banner.webp) center / cover; } }
</style>"""


@st.cache_resource(show_spinner="Loading pantry, store and market data...")
def get_world():
    return load_world()


@st.cache_resource
def get_client(key: str):
    import anthropic
    return anthropic.Anthropic(api_key=key, timeout=60, max_retries=2)


world = get_world()
API_KEY = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
FORCED_OFFLINE = os.getenv("DEMO_MODE", "").strip().lower() in ("1", "true", "yes")
# On a public link, set DEMO_PASSCODE so only people with the code can use Claude credit.
PASSCODE = os.getenv("DEMO_PASSCODE", "").strip()
LOCKED = bool(API_KEY and not FORCED_OFFLINE and PASSCODE and not st.session_state.get("unlocked"))
OFFLINE = FORCED_OFFLINE or not API_KEY or LOCKED
today = datetime.now(NYC).date()


def nice(text: str) -> str:
    """'35TH AVENUE' -> '35th Avenue'. Text that isn't all capitals is left alone."""
    if not text.isupper():
        return text
    out = re.sub(r"[A-Z0-9']+", lambda m: m[0].capitalize(), text)
    return re.sub(r"\b(Nyc|Sda|Inc|Ymca|Muna|Icna|Ii|Fp|Ny|Ame)\b", lambda m: m[0] if m[0] == "Inc" else m[0].upper(), out)


def clock_text(hhmm: str) -> str:
    return datetime.strptime(hhmm, "%H:%M").strftime("%I:%M %p").lstrip("0")


def draw_map(points: list[dict], width: int = 420, height: int = 300):
    """points: [{lat, lon, color, size, title, detail}]. Zooms to fit them all."""
    lats, lons = [p["lat"] for p in points], [p["lon"] for p in points]
    center = ((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)
    span_x, span_y = max(max(lons) - min(lons), 0.004), max(max(lats) - min(lats), 0.003) / 0.76
    zoom = min(math.log2(width * 360 / (512 * span_x)), math.log2(height * 360 / (512 * span_y)), 14.5) - 0.5
    layer = pdk.Layer("ScatterplotLayer", data=points, get_position="[lon, lat]", get_fill_color="color",
                      get_radius="size", radius_min_pixels=6, radius_max_pixels=16, pickable=True,
                      stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=1.5)
    st.pydeck_chart(pdk.Deck(layers=[layer], map_style="light", tooltip={"text": "{title}\n{detail}"},
                             initial_view_state=pdk.ViewState(latitude=center[0], longitude=center[1], zoom=zoom)),
                    height=height)


def legend(*items):
    dots = {"green": "#1F6B4A", "orange": "#C96216", "blue": "#2662A8", "grey": "#78827D", "red": "#B02A30"}
    st.markdown(" &nbsp; ".join(f"<span style='color:{dots[c]}'>●</span> {t}" for c, t in items),
                unsafe_allow_html=True)


# ---------------------------------------------------------------- Tab 1

def start(text: str, sample: dict | None, now: datetime, origin: dict | None):
    client = DemoBrain(sample) if OFFLINE else get_client(API_KEY)
    ses = MatchSession(world, client, now, origin=origin)
    st.session_state.ses = ses
    with st.spinner("Finding a pantry..."):
        ses.say(text)


def use_sample():
    s = next((x for x in SAMPLES if x["label"] == st.session_state.sample), None)
    if not s:
        return
    h, m = map(int, s["time"].split(":"))
    st.session_state.update(donation=s["text"], clock=time(h, m), donor_kind="In my message",
                            seasonal=False)
    if s.get("market"):
        st.session_state.update(donor_kind="A farmers market", market_pick=s["market"])
    st.session_state.pop("ses", None)


def pick_donor() -> dict | None:
    kind = st.radio("Where is the food?", ["In my message", "A farmers market", "A restaurant or store"],
                    key="donor_kind")
    if kind == "A farmers market":
        seasonal = st.checkbox("Show seasonal markets", key="seasonal")
        options = {m["name"]: m for m in world.markets if seasonal or m["year_round"]}
        m = options[st.selectbox("Farmers market", sorted(options), key="market_pick")]
        st.caption(f"{m['days']}. {m['hours']}" + ("" if m["year_round"] else f". {MARKET_NOTE}"))
        return m
    if kind == "A restaurant or store":
        q = st.text_input("Business name", placeholder="At least 3 letters")
        if len(q.strip()) < 3:
            return None
        hits = [d for d in world.donors if q.strip().lower() in d["name"].lower()][:50]
        if not hits:
            st.caption("No business with that name in EPA's list.")
            return None
        d = st.selectbox("Choose the business", hits,
                         format_func=lambda x: f"{nice(x['name'])}, {x['address']}, {x['borough']}")
        if d["low_tons"] is not None:
            lo, hi = d["low_tons"] * 2000 / 52, d["high_tons"] * 2000 / 52
            amount = f"about {lo:,.0f}" if round(lo) == round(hi) else f"{lo:,.0f} to {hi:,.0f}"
            st.caption(f"EPA estimate: {amount} lbs of excess food a week, including scraps. This is not live "
                       "surplus, and the business may have closed since 2021.")
        return d
    return None


def show_events(ses: MatchSession):
    for e in ses.events:
        k = e["kind"]
        if k == "user":
            st.chat_message("user", avatar="🧺").write(e["text"])
        elif k == "agent":
            st.chat_message("assistant", avatar="🥫").write(e["text"])
        elif k == "search":
            st.caption("🔎 " + e["text"])
        elif k == "rule":
            st.caption("🛑 Rule check: " + e["text"])
        elif k == "skip":
            st.caption("⏭️ " + e["text"])
        elif k == "offer":
            with st.expander(f"Offer sent to {e['site']} (simulated)"):
                st.write(e["text"])
        elif k == "decline":
            st.warning(f"**{e['site']} said no:** {e['text']}  \n*Simulated reply*")
        elif k == "accept":
            st.success(f"**{e['site']} said yes:** {e['text']}  \n*Simulated reply*")
        elif k == "error":
            st.error(e["text"])


def show_approval(ses: MatchSession):
    p, site = ses.pending, ses.pending["site"]
    with st.container(border=True):
        st.markdown(f"**Approve this offer to {site['name']}?**")
        sim = site["simulated"]
        cold = "Has refrigeration" if sim["has_refrigeration"] else "No refrigeration"
        st.caption(f"{site['address']} · {site['distance_miles']:.1f} miles · need score {site['need_score']:.1f} of 10 · "
                   f"could arrive by {clock_text(site['arrives_by'])}")
        st.caption(f"Simulated: {cold.lower()}, room for {sim['capacity_lbs']} lbs")
        msg = st.text_area("Message (you can edit it)", p["message"], height=150, key=f"msg_{p['tool_id']}")
        a, b = st.columns(2)
        if a.button("Approve and send", type="primary", width="stretch"):
            with st.spinner("Waiting for a reply..."):
                act(lambda: ses.approve(msg))
        if b.button("Skip this site", width="stretch"):
            with st.spinner("Finding the next site..."):
                act(ses.skip)


def act(fn):
    try:
        fn()
    except RuleError as e:
        st.error(str(e))
        return
    st.rerun()


def show_results(ses: MatchSession):
    d = ses.donation
    if not d:
        st.info("The map and ranked sites appear here after the agent searches.")
        return
    points = [{"lat": d.lat, "lon": d.lon, "color": ORANGE, "size": 90, "title": "Donation", "detail": d.place}]
    replies = {o["site_id"]: o["reply"] for o in ses.offers}
    for sid, r in replies.items():
        s = world.sites[sid]
        points.append({"lat": s["lat"], "lon": s["lon"], "color": GREEN if r == "accept" else RED, "size": 90,
                       "title": s["name"], "detail": "Accepted" if r == "accept" else "Declined"})
    open_sites = [] if ses.accepted or ses.leads else ses.search["sites"]
    for s in open_sites:
        points.append({"lat": s["lat"], "lon": s["lon"], "color": BLUE, "size": 70, "title": s["name"],
                       "detail": f"{s['distance_miles']:.1f} miles. Source: EPA"})
    for x in ses.leads:
        points.append({"lat": x["lat"], "lon": x["lon"], "color": GREY, "size": 70, "title": x["name"],
                       "detail": f"Unconfirmed: call first. Source: {x['source']}"})
    draw_map(points)
    keys = [("orange", "Donation")]
    if open_sites:
        keys.append(("blue", "Can take it"))
    if "decline" in replies.values():
        keys.append(("red", "Declined"))
    if ses.accepted:
        keys.append(("green", "Accepted"))
    if ses.leads:
        keys.append(("grey", "Call first"))
    legend(*keys)

    if ses.accepted:
        s = world.sites[ses.accepted]
        with st.container(border=True):
            st.markdown(f"**{s['name']}**  \n{s['address']}, {s['borough']} {s['zip']}")
            st.write("Phone: " + (s["phone"] or "not in the city's list"))
            for p in s["programs"]:
                st.caption(f"Public hours for {nice(p['name'])}: {p['days_text']} {p['hours_text']} "
                           f"(city list, {p['list_date']}). These are not donation hours.")
    elif ses.leads:
        st.markdown("**Places to call first (unconfirmed)**")
        for x in ses.leads:
            with st.container(border=True):
                st.markdown(f"**{nice(x['name'])}**  \n📞 {x['phone'] or 'No phone listed'}")
                hours = f" · Public hours: {x['public_hours']}" if x["public_hours"] else ""
                place = " (map position approximate)" if "approx" in x["distance_note"] else ""
                st.caption(f"{nice(x['address'])} · {x['distance_miles']:.1f} miles{place}{hours} · Source: {x['source']}")
    elif open_sites:
        st.markdown("**Ranked sites that can take it**")
        st.dataframe(pd.DataFrame([{
            "Site": s["name"], "Score": s["score"], "Need": s["need_part"], "Near": s["near_part"],
            "Miles": s["distance_miles"]} for s in open_sites]), hide_index=True, width="stretch",
            column_config={"Site": st.column_config.TextColumn(width=170),
                           **{c: st.column_config.NumberColumn(width=62, format="%.2f")
                              for c in ("Score", "Need", "Near", "Miles")}})
        st.caption("Score = need + nearness, up to 0.5 each. Source: EPA and NYC Open Data. Refrigeration, space and "
                   "drop-off times are simulated.")


def match_tab():
    left, mid, right = st.columns([1, 1.35, 1.35], gap="large")
    if "clock" not in st.session_state:
        st.session_state.update(clock=time(17, 0), donation="", donor_kind="In my message")
    with left:
        st.selectbox("Try a sample", [s["label"] for s in SAMPLES], index=None, key="sample",
                     placeholder="Choose a sample donation", on_change=use_sample)
        text = st.text_area("Describe the donation", key="donation", height=150,
                            placeholder="What food, how many pounds, which neighborhood, when it must arrive, "
                                        "and whether it needs refrigeration")
        origin = pick_donor()
        clock = st.time_input("Demo time (now)", key="clock", step=300)
        if st.button("Find a pantry", type="primary", width="stretch"):
            sample = next((s for s in SAMPLES if s["text"] == text.strip()), None)
            if not text.strip():
                st.warning("Describe the donation first.")
            elif st.session_state.donor_kind != "In my message" and not origin:
                st.warning("Choose the business first.")
            elif OFFLINE and not sample:
                st.warning("Offline demo only works with the samples. Add an API key to use your own text.")
            else:
                start(text.strip(), sample, datetime.combine(today, clock, NYC), origin)
    ses = st.session_state.get("ses")
    with mid:
        st.markdown("**What the agent is doing**")
        if not ses:
            st.info("Pick a sample or describe a donation, then choose Find a pantry. "
                    "Nothing is sent without your approval.")
        else:
            show_events(ses)
            if ses.status == "needs_approval":
                show_approval(ses)
            elif ses.status == "needs_reply":
                with st.form("reply", clear_on_submit=True):
                    ans = st.text_input("Your answer")
                    if st.form_submit_button("Send", type="primary") and ans.strip():
                        with st.spinner("Thinking..."):
                            act(lambda: ses.say(ans.strip()))
            elif ses.status == "error" and st.button("Try again"):
                act(ses.retry)
    with right:
        st.markdown("**Map and sites**")
        if ses:
            show_results(ses)
        else:
            st.caption(f"{len(world.sites)} donation sites confirmed by EPA, plus {len(world.cfc)} city-listed programs "
                       f"and {len(world.feed):,} Feed America listings used as backup.")


# ---------------------------------------------------------------- Tab 2

def nearest(items, here, n):
    out = [{**x, "miles": miles(here["lat"], here["lon"], x["lat"], x["lon"])} for x in items if x["lat"]]
    return sorted(out, key=lambda x: x["miles"])[:n]


def pantry_list() -> list[dict]:
    """City programs first, then EPA and Feed America places that aren't already listed."""
    rows = [{"name": nice(c["name"]), "type": c["type"], "lat": c["lat"], "lon": c["lon"], "phone": c["phone"],
             "address": nice(c["address"]), "hours": f"{c['days_text']} {c['hours_text']}",
             "today": status_on(c["schedule"], today), "source": "NYC CFC", "approx": "approx" in c["location"]}
            for c in world.cfc if c["lat"]]
    listed = {i for c in world.cfc for i in c["epa_ids"]}
    blank = {"hours": "Unknown", "today": "Check schedule", "approx": False}
    rows += [{**blank, "name": e["name"], "type": e["type"], "lat": e["lat"], "lon": e["lon"], "phone": "",
              "address": e["address"], "source": "EPA"}
             for e in world.epa_all if e["location_ok"] and e["epa_id"] not in listed]
    rows += [{**blank, "name": f["name"], "type": f["type"], "lat": f["lat"], "lon": f["lon"], "phone": f["phone"],
              "address": f["address"], "source": "Feed America"} for f in world.feed]
    return rows


def find_food_tab():
    st.warning("Call before you go. Hours and availability can change.", icon="📞")
    a, b, c = st.columns([1.4, 1, 1], gap="large")
    names = {f"{n['name']} ({n['borough']})": n for n in world.need.values()}
    options = sorted(names)
    default = next(i for i, o in enumerate(options) if o.startswith("Coney Island"))
    here = names[a.selectbox("Neighborhood", options, index=default)]
    only_today = b.checkbox(f"Only pantries scheduled today ({today:%a, %b} {today.day})")
    seasonal = b.checkbox("Include seasonal farmers markets", key="food_seasonal")
    kinds = c.multiselect("Store types", sorted({e["type"] for e in world.ebt}), default=FOOD_STORE_TYPES)

    pantries = pantry_list()
    if only_today:
        pantries = [p for p in pantries if p["today"] in ("Scheduled today", "Check schedule")]
        pantries = sorted(nearest(pantries, here, 60), key=lambda p: (p["today"] != "Scheduled today", p["miles"]))
        pantries = [p for p in pantries if p["miles"] <= 5][:12]
    else:
        city = nearest([p for p in pantries if p["source"] == "NYC CFC"], here, 8)
        other = nearest([p for p in pantries if p["source"] != "NYC CFC"], here, 4)
        pantries = city + other
    markets = nearest([m for m in world.markets if m["ebt"] and (seasonal or m["year_round"])], here, 5)
    stores = [e for e in world.ebt if e["type"] in kinds]
    all_markets = [m for m in world.markets]
    stores = [e for e in nearest(stores, here, 60)  # a market in both files is shown once, as a market
              if e["type"] != "Farmers and Markets"
              or not any(miles(e["lat"], e["lon"], m["lat"], m["lon"]) < 0.1 for m in all_markets)][:10]

    pts = [{"lat": here["lat"], "lon": here["lon"], "color": ORANGE, "size": 60, "title": here["name"],
            "detail": "Center of your search"}]
    pts += [{"lat": p["lat"], "lon": p["lon"], "color": GREEN, "size": 60, "title": p["name"],
             "detail": f"{p['hours']}. Source: {p['source']}" + (". Location approximate" if p["approx"] else "")}
            for p in pantries]
    pts += [{"lat": m["lat"], "lon": m["lon"], "color": RED, "size": 60, "title": m["name"],
             "detail": f"{m['days']}, {m['hours']}. Source: NYC Open Data"} for m in markets if m["miles"] <= 2.5]
    pts += [{"lat": e["lat"], "lon": e["lon"], "color": BLUE, "size": 50, "title": e["name"],
             "detail": f"{e['type']}. Source: USDA"} for e in stores]
    draw_map(pts, width=1200, height=380)
    legend(("orange", "You"), ("green", "Pantry or soup kitchen"), ("red", "Farmers market with EBT"),
           ("blue", "Store that takes EBT"))

    st.subheader("Pantries and soup kitchens")
    st.dataframe(pd.DataFrame([{
        "Name": p["name"], "Type": p["type"], "Today": p["today"], "Public hours": p["hours"],
        "Phone": p["phone"] or "None listed", "Address": p["address"], "Miles": round(p["miles"], 1),
        "Location": "Approximate" if p["approx"] else "Address", "Source": p["source"]}
        for p in pantries]), hide_index=True, width="stretch")
    if world.cfc:
        st.caption(f"City hours are from the list dated {world.cfc[0]['list_date']}. Numbers in brackets are weeks of the "
                   "month, so SAT (1,3) means the first and third Saturdays.")
    x, y = st.columns(2, gap="large")
    with x:
        st.subheader("Farmers markets that take EBT")
        st.dataframe(pd.DataFrame([{
            "Market": m["name"], "Days": m["days"], "Hours": m["hours"], "Miles": round(m["miles"], 1),
            "Season": "Year-round" if m["year_round"] else MARKET_NOTE} for m in markets]),
            hide_index=True, width="stretch")
        st.caption("Source: NYC Open Data, 2026. The map shows markets within 2.5 miles.")
    with y:
        st.subheader("Stores that take EBT")
        st.dataframe(pd.DataFrame([{"Store": e["name"], "Type": e["type"], "Address": e["address"],
                                    "Miles": round(e["miles"], 1)} for e in stores]), hide_index=True, width="stretch")
        st.caption("Source: USDA SNAP retailer list")


# ---------------------------------------------------------------- Page

st.markdown(STYLE, unsafe_allow_html=True)
st.markdown(f"""<header class="banner"><h1>Surplus Match NYC</h1>
<p>Finds a home for surplus food, starting where the need is greatest.</p></header>""", unsafe_allow_html=True)
if LOCKED:
    st.info("**Scripted demo.** The samples work for everyone. Team members can switch to live Claude below.", icon="🔌")
    with st.expander("Use live Claude"), st.form("unlock", border=False):
        code = st.text_input("Team passcode", type="password")
        if st.form_submit_button("Unlock"):
            if hmac.compare_digest(code.strip().encode(), PASSCODE.encode()):
                st.session_state.unlocked = True
                st.session_state.pop("ses", None)
                st.rerun()
            sleep(1)  # slows down guessing
            st.error("That passcode isn't right.")
elif OFFLINE:
    why = " Claude is not being used." if API_KEY else " No API key was found, so Claude is not being used."
    st.info(f"**Offline demo.** The samples run from a script.{why}", icon="🔌")
for note in world.notes:
    st.warning(note)
tab1, tab2 = st.tabs(["Match a donation", "Find food"])
with tab1:
    match_tab()
with tab2:
    find_food_tab()
st.divider()
st.caption("Confirmed donation sites and businesses: U.S. EPA. Pantry phones and public hours: NYC Community Food "
           "Connection. Need scores and farmers markets: NYC Open Data. More leads: Feed America (feedam.org), CC BY 4.0. "
           "EBT retailers: USDA. Map positions: U.S. Census geocoder. **Pantry replies, capacity, donation cutoff times and "
           "refrigeration are simulated. No real pantry is contacted.**"
           + ("" if OFFLINE else f" AI model: {os.getenv('CLAUDE_MODEL') or DEFAULT_MODEL}."))
