import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
from groq import Groq
from dotenv import load_dotenv

# -----------------------------
# 1. Page setup and appearance
# -----------------------------
st.set_page_config(
    page_title="WanderWise | AI Travel Planner",
    page_icon="✈️",
    layout="wide",
)

st.markdown("""
<style>
    .stApp { background: #f5f7fb; }
    .main .block-container { padding-top: 2rem; max-width: 1180px; }
    .hero {
        padding: 2rem 2.2rem; border-radius: 22px; color: white;
        background: linear-gradient(115deg, #173b70 0%, #2467a8 55%, #48a6b7 100%);
        margin-bottom: 1.2rem;
    }
    .hero h1 { color: white; font-size: 2.35rem; margin-bottom: .3rem; }
    .hero p { color: #e8f3ff; font-size: 1.05rem; margin-bottom: 0; }
    .small-note { color: #64748b; font-size: .88rem; }
    div[data-testid="stMetric"] {
        background: white; padding: 1rem; border-radius: 14px;
        border: 1px solid #e5eaf2;
    }
    .day-card {
        background: white; padding: 1.15rem 1.3rem; border-radius: 16px;
        border: 1px solid #e5eaf2; margin: .5rem 0 1rem 0;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <h1>✈️ WanderWise</h1>
  <p>Your AI-powered travel itinerary planner. Plan smarter, explore more.</p>
</div>
""", unsafe_allow_html=True)

# -----------------------------
# 2. Load secrets and dataset
# -----------------------------
load_dotenv()
DATA_FILE = Path(__file__).parent / "data" / "attractions.csv"
REQUIRED_COLUMNS = [
    "place_id", "city", "attraction", "type",
    "entry_fee", "visit_hours", "open_days"
]

def get_api_key():
    """Read the key from Streamlit Secrets first, then from .env."""
    try:
        secret_key = st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        secret_key = ""
    return secret_key or os.getenv("GROQ_API_KEY", "")

@st.cache_data
def load_dataset():
    return pd.read_csv(DATA_FILE)

try:
    data = load_dataset()
except Exception as error:
    st.error(f"Could not load data/attractions.csv: {error}")
    st.stop()

uploaded_file = st.file_uploader(
    "Upload your own attractions CSV (optional)", type=["csv"],
    help="If you upload a CSV, the app will use it instead of the sample dataset."
)
if uploaded_file is not None:
    try:
        data = pd.read_csv(uploaded_file)
        st.info("Using the CSV file you uploaded.")
    except Exception as error:
        st.error(f"Could not read the uploaded CSV: {error}")
        st.stop()

missing_columns = [col for col in REQUIRED_COLUMNS if col not in data.columns]
if missing_columns:
    st.error("Your CSV is missing these required columns: " + ", ".join(missing_columns))
    st.stop()

if data.empty:
    st.error("The attractions.csv file is empty. Please add attraction records.")
    st.stop()

# Clean numeric fields safely.
data["entry_fee"] = pd.to_numeric(data["entry_fee"], errors="coerce")
data["visit_hours"] = pd.to_numeric(data["visit_hours"], errors="coerce")
data = data.dropna(subset=["place_id", "city", "attraction", "type", "entry_fee", "visit_hours", "open_days"])

if data.empty:
    st.error("No usable attraction records were found in the CSV.")
    st.stop()

# -----------------------------
# 3. Helper functions
# -----------------------------
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

def is_open(open_days_text, weekday_short):
    """Check whether an attraction is open on a given weekday."""
    days = [part.strip() for part in str(open_days_text).split("-")]
    if len(days) == 1:
        return weekday_short in days
    if len(days) == 2:
        start, end = days
        try:
            start_index = WEEKDAY_NAMES.index(start)
            end_index = WEEKDAY_NAMES.index(end)
            day_index = WEEKDAY_NAMES.index(weekday_short)
            if start_index <= end_index:
                return start_index <= day_index <= end_index
            return day_index >= start_index or day_index <= end_index
        except ValueError:
            return False
    return weekday_short in days

def parse_json_response(raw_text):
    """Convert the model's JSON text into a Python dictionary."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)

def validate_plan(plan, candidate_rows, trip_days, start_date, total_budget):
    """
    Validate AI output using Python and Pandas.
    The AI is not allowed to decide fees or visit-hour totals.
    """
    errors = []
    if not isinstance(plan, dict) or not isinstance(plan.get("days"), list):
        return ["AI response must contain a 'days' list."], None

    allowed = candidate_rows.set_index("place_id").to_dict("index")
    if len(plan["days"]) != trip_days:
        errors.append(f"Expected {trip_days} days, but AI returned {len(plan['days'])}.")

    used_ids = set()
    checked_days = []
    grand_total = 0

    for day_index, day in enumerate(plan["days"][:trip_days]):
        day_number = day_index + 1
        if not isinstance(day, dict):
            errors.append(f"Day {day_number}: expected an object.")
            continue
        place_ids = day.get("place_ids")
        if not isinstance(place_ids, list):
            errors.append(f"Day {day_number}: place_ids must be a list.")
            continue

        day_hours = 0.0
        day_cost = 0.0
        day_places = []
        weekday = (start_date + timedelta(days=day_index)).strftime("%a")

        for place_id in place_ids:
            place_id = str(place_id)
            if place_id not in allowed:
                errors.append(f"Day {day_number}: {place_id} is not in the filtered CSV data.")
                continue
            if place_id in used_ids:
                errors.append(f"{place_id} appears more than once.")
                continue

            record = allowed[place_id]
            if not is_open(record["open_days"], weekday):
                errors.append(f"{record['attraction']} is closed on {weekday} (Day {day_number}).")
                continue

            used_ids.add(place_id)
            day_hours += float(record["visit_hours"])
            day_cost += float(record["entry_fee"])
            day_places.append(record)

        if day_hours > 8:
            errors.append(f"Day {day_number} has {day_hours:.1f} visiting hours; the maximum is 8.")
        checked_days.append({
            "day": day_number,
            "date": (start_date + timedelta(days=day_index)).strftime("%d %b %Y"),
            "weekday": weekday,
            "places": day_places,
            "hours": day_hours,
            "cost": day_cost,
            "notes": day.get("notes", "") if isinstance(day, dict) else "",
            "tips": day.get("tips", "") if isinstance(day, dict) else "",
        })
        grand_total += day_cost

    if grand_total > total_budget:
        errors.append(f"Entry fees total ₹{grand_total:.0f}, which exceeds your ₹{total_budget:.0f} budget.")
    return errors, {"days": checked_days, "total_cost": grand_total}

def build_prompt(candidate_rows, city, trip_days, budget, interests, start_date):
    """Send only the filtered columns and rows needed by the AI."""
    records = candidate_rows[
        ["place_id", "attraction", "type", "entry_fee", "visit_hours", "open_days"]
    ].to_dict(orient="records")

    return f"""
You are a careful travel itinerary assistant.
Create a day-wise plan using ONLY the attraction records in the CSV data below.
Never create, rename, or add an attraction. Use each place_id exactly as provided.
The CSV is the only source of attraction names, entry fees, visit hours and opening days.
Do not calculate or alter costs/hours. Python will calculate them from the CSV.

Trip details:
City: {city}
Number of days: {trip_days}
Start date: {start_date.isoformat()}
Entry-fee budget limit: INR {budget}
Interests: {", ".join(interests) if interests else "Any category"}

Rules:
- Return exactly {trip_days} days.
- A day's total visit_hours must not exceed 8.
- Do not schedule an attraction on a day when it is closed.
- Spread attractions sensibly across days.
- Use each attraction at most once.
- If there are not enough valid attractions, return an empty place_ids list for that day and explain in notes.
- Include practical tips and rest breaks.
- Return ONLY valid JSON. No markdown fences or extra text.

Required JSON shape:
{{
  "summary": "Short trip summary",
  "days": [
    {{
      "day": 1,
      "place_ids": ["P001", "P002"],
      "notes": "Short explanation",
      "tips": "Practical tip and rest-break suggestion"
    }}
  ]
}}

CSV records:
{json.dumps(records, ensure_ascii=False)}
"""

def create_plan_with_groq(prompt, model_name):
    api_key = get_api_key()
    if not api_key:
        raise ValueError(
            "Groq API key not found. Add GROQ_API_KEY to your .env file "
            "or Streamlit app Secrets."
        )
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=model_name,
        messages=[
            {"role": "system", "content": "You return accurate JSON and follow dataset-only rules."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    return response.choices[0].message.content

# -----------------------------
# 4. Sidebar and travel inputs
# -----------------------------
with st.sidebar:
    st.header("⚙️ Planner settings")
    st.caption("Choose your trip details below.")
    city_options = sorted(data["city"].dropna().unique().tolist())
    selected_city = st.selectbox("Destination city", city_options)
    trip_days = st.number_input("Number of days", min_value=1, max_value=7, value=2, step=1)
    start_date = st.date_input("Trip start date", value=date.today(), min_value=date.today())
    budget = st.number_input("Entry-fee budget (₹)", min_value=0, max_value=100000, value=1500, step=100)
    city_types = sorted(data.loc[data["city"] == selected_city, "type"].dropna().unique().tolist())
    interests = st.multiselect("Your interests", city_types, default=city_types[:2])
    model_name = st.text_input("Groq model", value=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"))
    generate_button = st.button("✨ Generate my itinerary", type="primary", use_container_width=True)

# -----------------------------
# 5. Main page
# -----------------------------
col1, col2, col3 = st.columns(3)
col1.metric("Cities available", data["city"].nunique())
col2.metric("Attractions in dataset", len(data))
col3.metric("Daily visit limit", "8 hours")

st.subheader("Plan your next trip")
st.write("Choose your destination and preferences in the sidebar, then generate your itinerary.")

with st.expander("📚 View the attractions dataset"):
    st.dataframe(data, use_container_width=True, hide_index=True)
    st.caption(
        "Demo dataset: attraction names are real, but fee, visit-hour and opening-day "
        "values are sample planning data. Verify official details before travelling."
    )

if generate_button:
    city_data = data[data["city"] == selected_city].copy()

    if interests:
        city_data = city_data[city_data["type"].isin(interests)]

    # Pandas performs the numeric budget filter.
    candidates = city_data[city_data["entry_fee"] <= budget].copy()

    if candidates.empty:
        st.warning("No attractions match this city, interest and per-attraction budget filter. Try a higher budget or different interests.")
        st.stop()

    st.info(f"Found {len(candidates)} matching attractions. Asking AI to arrange them into your trip...")

    prompt = build_prompt(candidates, selected_city, int(trip_days), int(budget), interests, start_date)

    plan = None
    validated = None
    last_errors = []

    with st.spinner("Generating and checking your itinerary..."):
        for attempt in range(1, 4):
            try:
                raw = create_plan_with_groq(prompt, model_name)
                plan = parse_json_response(raw)
                last_errors, validated = validate_plan(
                    plan, candidates, int(trip_days), start_date, int(budget)
                )
                if not last_errors:
                    break
                # Ask the model to repair its previous answer; still validate in Python.
                prompt += (
                    "\n\nYour previous JSON failed Python validation for these reasons:\n"
                    + "\n".join(last_errors)
                    + "\nReturn a corrected complete JSON object. Follow every original rule."
                )
            except Exception as error:
                last_errors = [str(error)]
                break

    if last_errors or validated is None:
        st.error("We could not create a valid itinerary. Please adjust your preferences and try again.")
        with st.expander("See validation or API details"):
            for message in last_errors:
                st.write("• " + message)
        st.stop()

    st.success("Your itinerary passed the Python validation checks!")

    summary = plan.get("summary", "Your trip plan is ready.")
    st.markdown("### 🌍 Your trip summary")
    st.write(summary)

    metric1, metric2 = st.columns(2)
    metric1.metric("Total entry fees", f"₹{validated['total_cost']:.0f}")
    metric2.metric("Days planned", len(validated["days"]))

    output_lines = [
        "WANDERWISE - TRAVEL ITINERARY",
        f"City: {selected_city}",
        f"Start date: {start_date.strftime('%d %b %Y')}",
        f"Trip duration: {trip_days} day(s)",
        f"Total entry fees: INR {validated['total_cost']:.0f}",
        "",
        f"SUMMARY: {summary}",
        "",
    ]

    for day in validated["days"]:
        st.markdown(f"### 📅 Day {day['day']} — {day['date']} ({day['weekday']})")
        with st.container(border=True):
            if day["places"]:
                for place in day["places"]:
                    st.markdown(
                        f"**{place['attraction']}** · {place['type']}  \n"
                        f"Entry fee: ₹{place['entry_fee']:.0f} · Visit time: {place['visit_hours']} hours"
                    )
                    output_lines.append(
                        f"- {place['attraction']} ({place['type']}) | "
                        f"Fee: INR {place['entry_fee']:.0f} | "
                        f"Visit: {place['visit_hours']} hours"
                    )
            else:
                st.write("No suitable attractions were assigned to this day.")
                output_lines.append("- No suitable attractions assigned.")
            st.caption(f"Total visit time: {day['hours']:.1f} / 8 hours")
            st.caption(f"Total entry fees: ₹{day['cost']:.0f}")
            if day["notes"]:
                st.write("**Plan:** " + str(day["notes"]))
            if day["tips"]:
                st.write("**Travel tip:** " + str(day["tips"]))
            output_lines.extend([
                f"Total visit time: {day['hours']:.1f} hours",
                f"Day entry fees: INR {day['cost']:.0f}",
                f"Plan: {day['notes']}",
                f"Travel tip: {day['tips']}",
                "",
            ])

    output_lines.extend([
        "IMPORTANT: This demo dataset contains sample fee, duration and opening-day values.",
        "Verify current timings, fees, closures and travel conditions with official sources before travelling."
    ])
    st.download_button(
        "⬇️ Download itinerary (.txt)",
        data="\n".join(output_lines),
        file_name=f"{selected_city.lower()}_travel_itinerary.txt",
        mime="text/plain",
        use_container_width=True,
    )

st.markdown("---")
st.markdown(
    '<p class="small-note">WanderWise is a student demo project. '
    'Always verify attraction details with official sources before travel.</p>',
    unsafe_allow_html=True,
)
