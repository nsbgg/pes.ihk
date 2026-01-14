# app.py
# Run:
#   pip install streamlit pandas plotly
#   streamlit run web.py
#
# Expects:
#   ihk_all_data.json       -> your big dict with keys like "20092_512001000000"
#   ihk.json  -> [{"id": 1, "name": "..."}, ...]

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# ---------------- helpers ----------------
def safe_num(x):
    """Convert '', None -> NA; keep numbers; parse numeric strings safely."""
    if x is None:
        return pd.NA
    if isinstance(x, str) and x.strip() == "":
        return pd.NA
    try:
        return pd.to_numeric(x)
    except Exception:
        return pd.NA


def parse_termin(termin_str: str):
    """
    Your termin is 'YYYY2' (Sommer) or 'YYYY4' (Winter), e.g. '20092'.
    year = first 4 chars, season_code = last char.
    Returns: year, season, label, sort_key
    """
    if not termin_str or len(str(termin_str)) < 5:
        return pd.NA, pd.NA, pd.NA, pd.NA
    s = str(termin_str)
    year = s[:4]
    season_code = s[-1]
    season = {"2": "Sommer", "4": "Winter"}.get(season_code, f"S{season_code}")
    label = f"{season} {year}"
    season_order = {"2": 1, "4": 2}.get(season_code, 9)
    sort_key = int(year) * 10 + season_order
    return year, season, label, sort_key


@st.cache_data
def load_json(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def weighted_mean(df: pd.DataFrame, value_col: str, weight_col: str = "anzahl_teilnehmer"):
    v = df[[value_col, weight_col]].dropna()
    if v.empty:
        return pd.NA
    w_sum = v[weight_col].sum()
    if pd.isna(w_sum) or float(w_sum) <= 0:
        return pd.NA
    return (v[value_col] * v[weight_col]).sum() / w_sum


def build_dataframe(raw: dict, pm_lookup: dict) -> pd.DataFrame:
    rows = []
    for key, entries in raw.items():
        # key looks like "20092_512001000000"
        try:
            termin_from_key, beruf_from_key = key.split("_", 1)
        except ValueError:
            termin_from_key, beruf_from_key = None, None

        for e in entries:
            termin = str(e.get("termin") or termin_from_key or "")
            beruf = str(e.get("beruf") or beruf_from_key or "")
            pm = e.get("pm")

            teilnehmer = safe_num(e.get("anzahlDerTeilnehmer"))

            # SKIP entries with 0 (or missing/unparseable) participants
            try:
                if teilnehmer is pd.NA or float(teilnehmer) == 0:
                    continue
            except Exception:
                continue

            bestanden = safe_num(e.get("anzahlDerTeilnehmeBestanden"))
            avg_points = safe_num(e.get("gesamtpunktzahlDurchschnitt"))

            year, season, termin_label, termin_sort = parse_termin(termin)

            pass_rate = pd.NA
            try:
                if bestanden is not pd.NA and float(teilnehmer) > 0:
                    pass_rate = float(bestanden) / float(teilnehmer)
            except Exception:
                pass_rate = pd.NA

            note = e.get("note") or {}
            grade_counts = {f"note_{k}": safe_num(note.get(str(k))) for k in [1, 2, 3, 4, 5, 6]}

            ap1 = e.get("ap1") or {}
            ap2 = e.get("ap2") or {}

            rows.append(
                {
                    "key": key,
                    "termin": termin,
                    "termin_label": termin_label,
                    "termin_sort": termin_sort,
                    "year": year,
                    "season": season,
                    "beruf": beruf,
                    "pm": pm,
                    "pm_name": pm_lookup.get(int(pm)) if pm is not None else pd.NA,
                    "anzahl_teilnehmer": teilnehmer,
                    "anzahl_bestanden": bestanden,
                    "pass_rate": pass_rate,
                    "avg_points": avg_points,
                    **grade_counts,
                    # AP metrics (flattened)
                    "ap1_einrichtungArbeitsplatz": safe_num(ap1.get("einrichtungArbeitsplatz")),
                    "ap2_planenSoftwareprojekt": safe_num(ap2.get("planenSoftwareprojekt")),
                    "ap2_planenSoftwareprodukt": safe_num(ap2.get("planenSoftwareprodukt")),
                    "ap2_entwicklungAlgorithmen": safe_num(ap2.get("entwicklungAlgorithmen")),
                    "ap2_wiso": safe_num(ap2.get("wiso")),
                }
            )

    df = pd.DataFrame(rows)

    # Ensure types
    num_cols = [
        "termin_sort",
        "anzahl_teilnehmer",
        "anzahl_bestanden",
        "pass_rate",
        "avg_points",
        "ap1_einrichtungArbeitsplatz",
        "ap2_planenSoftwareprojekt",
        "ap2_planenSoftwareprodukt",
        "ap2_entwicklungAlgorithmen",
        "ap2_wiso",
        "note_1",
        "note_2",
        "note_3",
        "note_4",
        "note_5",
        "note_6",
    ]
    for c in num_cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Fill missing pm_name fallback
    if "pm_name" in df.columns:
        df["pm_name"] = df["pm_name"].fillna(df["pm"].apply(lambda x: f"pm={x}"))

    return df


# ---------------- UI ----------------
st.set_page_config(page_title="Educational Career Dashboard", layout="wide")
st.title("Educational Career Dashboard")

with st.sidebar:
    st.header("Data files")
    data_path = st.text_input("ihk_all_data.json path", "ihk_all_data.json")
    locs_path = st.text_input("ihk.json path", "ihk.json")

    try:
        raw = load_json(data_path)
        locs = load_json(locs_path)
        pm_lookup = {int(x["id"]): x["name"] for x in locs}
        df = build_dataframe(raw, pm_lookup)
        st.success(f"Loaded {len(df):,} rows (0-participant rows skipped)")
    except Exception as ex:
        st.error(f"Could not load/parse files: {ex}")
        st.stop()

    st.divider()
    st.header("Filters")

    beruf_options = sorted([b for b in df["beruf"].dropna().unique()])
    termin_options = (
        df[["termin_label", "termin_sort"]]
        .dropna()
        .drop_duplicates()
        .sort_values("termin_sort")["termin_label"]
        .tolist()
    )
    pm_options = df[["pm_name"]].dropna().drop_duplicates().sort_values("pm_name")["pm_name"].tolist()

    selected_berufe = st.multiselect(
        "Beruf", beruf_options, default=beruf_options[:1] if beruf_options else []
    )
    selected_termine = st.multiselect(
        "Termin", termin_options, default=termin_options[-1:] if termin_options else []
    )
    selected_pms = st.multiselect("Location (pm)", pm_options, default=[])

    metric = st.selectbox(
        "Metric",
        [
            "anzahl_teilnehmer",
            "anzahl_bestanden",
            "pass_rate",
            "avg_points",
            # AP1
            "ap1_einrichtungArbeitsplatz",
            # AP2
            "ap2_planenSoftwareprojekt",
            "ap2_planenSoftwareprodukt",
            "ap2_entwicklungAlgorithmen",
            "ap2_wiso",
        ],
        index=0,
    )

# Filter df
f = df.copy()
if selected_berufe:
    f = f[f["beruf"].isin(selected_berufe)]
if selected_termine:
    f = f[f["termin_label"].isin(selected_termine)]
if selected_pms:
    f = f[f["pm_name"].isin(selected_pms)]

# ---------------- KPIs ----------------
k1, k2, k3, k4 = st.columns(4)

total_participants = f["anzahl_teilnehmer"].sum(min_count=1)
total_passed = f["anzahl_bestanden"].sum(min_count=1)

weighted_pass_rate = pd.NA
try:
    if pd.notna(total_participants) and pd.notna(total_passed) and float(total_participants) > 0:
        weighted_pass_rate = float(total_passed) / float(total_participants)
except Exception:
    weighted_pass_rate = pd.NA

k1.metric("Rows", f"{len(f):,}")
k2.metric("Total participants", "-" if pd.isna(total_participants) else f"{int(total_participants):,}")
k3.metric("Total passed", "-" if pd.isna(total_passed) else f"{int(total_passed):,}")
k4.metric("Pass rate (weighted)", "-" if pd.isna(weighted_pass_rate) else f"{weighted_pass_rate:.1%}")

ap_k1, ap_k2, ap_k3, ap_k4 = st.columns(4)
ap_k1.metric(
    "AP1 Arbeitsplatz Ø (wtd)",
    "-" if pd.isna(weighted_mean(f, "ap1_einrichtungArbeitsplatz")) else f"{weighted_mean(f, 'ap1_einrichtungArbeitsplatz'):.1f}",
)
ap_k2.metric(
    "AP2 Softwareprojekt Ø (wtd)",
    "-" if pd.isna(weighted_mean(f, "ap2_planenSoftwareprojekt")) else f"{weighted_mean(f, 'ap2_planenSoftwareprojekt'):.1f}",
)
ap_k3.metric(
    "AP2 Softwareprodukt Ø (wtd)",
    "-" if pd.isna(weighted_mean(f, "ap2_planenSoftwareprodukt")) else f"{weighted_mean(f, 'ap2_planenSoftwareprodukt'):.1f}",
)
ap_k4.metric(
    "AP2 WISO Ø (wtd)",
    "-" if pd.isna(weighted_mean(f, "ap2_wiso")) else f"{weighted_mean(f, 'ap2_wiso'):.1f}",
)

st.divider()

# ---------------- By location (weighted where appropriate) ----------------
st.subheader("By location (pm)")


def agg_location(g: pd.DataFrame) -> pd.Series:
    out = {
        "anzahl_teilnehmer": g["anzahl_teilnehmer"].sum(),
        "anzahl_bestanden": g["anzahl_bestanden"].sum(),
        "pass_rate": pd.NA,
        "avg_points": weighted_mean(g, "avg_points"),
        "ap1_einrichtungArbeitsplatz": weighted_mean(g, "ap1_einrichtungArbeitsplatz"),
        "ap2_planenSoftwareprojekt": weighted_mean(g, "ap2_planenSoftwareprojekt"),
        "ap2_planenSoftwareprodukt": weighted_mean(g, "ap2_planenSoftwareprodukt"),
        "ap2_entwicklungAlgorithmen": weighted_mean(g, "ap2_entwicklungAlgorithmen"),
        "ap2_wiso": weighted_mean(g, "ap2_wiso"),
    }
    try:
        if float(out["anzahl_teilnehmer"]) > 0 and pd.notna(out["anzahl_bestanden"]):
            out["pass_rate"] = float(out["anzahl_bestanden"]) / float(out["anzahl_teilnehmer"])
    except Exception:
        out["pass_rate"] = pd.NA
    return pd.Series(out)


agg = f.groupby("pm_name", as_index=False).apply(agg_location).reset_index(drop=True)

if metric in agg.columns:
    agg = agg.sort_values(metric, ascending=False, na_position="last")

fig = px.bar(agg, x="pm_name", y=metric)
fig.update_layout(xaxis_title="Location", yaxis_title=metric, xaxis_tickangle=-35)
st.plotly_chart(fig, width="stretch")

st.divider()

# ---------------- Time series (weighted) ----------------
st.subheader("Time series (pick one location)")

col_a, col_b = st.columns([0.35, 0.65])

with col_a:
    if selected_pms:
        pm_focus_default = selected_pms[0]
    else:
        top_pm = (
            f.groupby("pm_name")["anzahl_teilnehmer"].sum().sort_values(ascending=False).index[:1].tolist()
        )
        pm_focus_default = top_pm[0] if top_pm else (pm_options[0] if pm_options else None)

    pm_focus = (
        st.selectbox(
            "Focus location",
            options=pm_options,
            index=pm_options.index(pm_focus_default) if pm_focus_default in pm_options else 0,
        )
        if pm_options
        else None
    )

with col_b:
    if not pm_focus:
        st.info("No location available.")
    else:
        tf = df.copy()
        if selected_berufe:
            tf = tf[tf["beruf"].isin(selected_berufe)]
        tf = tf[tf["pm_name"] == pm_focus]

        def agg_time(g: pd.DataFrame) -> pd.Series:
            out = {
                "anzahl_teilnehmer": g["anzahl_teilnehmer"].sum(),
                "anzahl_bestanden": g["anzahl_bestanden"].sum(),
                "pass_rate": pd.NA,
                "avg_points": weighted_mean(g, "avg_points"),
                "ap1_einrichtungArbeitsplatz": weighted_mean(g, "ap1_einrichtungArbeitsplatz"),
                "ap2_planenSoftwareprojekt": weighted_mean(g, "ap2_planenSoftwareprojekt"),
                "ap2_planenSoftwareprodukt": weighted_mean(g, "ap2_planenSoftwareprodukt"),
                "ap2_entwicklungAlgorithmen": weighted_mean(g, "ap2_entwicklungAlgorithmen"),
                "ap2_wiso": weighted_mean(g, "ap2_wiso"),
            }
            try:
                if float(out["anzahl_teilnehmer"]) > 0 and pd.notna(out["anzahl_bestanden"]):
                    out["pass_rate"] = float(out["anzahl_bestanden"]) / float(out["anzahl_teilnehmer"])
            except Exception:
                out["pass_rate"] = pd.NA
            return pd.Series(out)

        ts = (
            tf.groupby(["termin_label", "termin_sort"], as_index=False)
            .apply(agg_time)
            .reset_index(drop=True)
            .sort_values("termin_sort")
        )

        fig2 = px.line(ts, x="termin_label", y=metric, markers=True, title=f"{pm_focus}")
        fig2.update_layout(xaxis_title="Termin", yaxis_title=metric, xaxis_tickangle=-35)
        st.plotly_chart(fig2, width="stretch")

st.divider()

# ---------- Combined AP time series (colored lines) ----------
st.divider()
st.subheader("AP Overview – all tests over time (weighted, colored lines)")

ap_metrics = {
    "AP1 Arbeitsplatz": "ap1_einrichtungArbeitsplatz",
    "AP2 Softwareprojekt": "ap2_planenSoftwareprojekt",
    "AP2 Softwareprodukt": "ap2_planenSoftwareprodukt",
    "AP2 Algorithmen": "ap2_entwicklungAlgorithmen",
    "AP2 WISO": "ap2_wiso",
}

ap_rows = []

# group by termin and compute weighted means for each AP metric
for (termin_label, termin_sort), g in f.groupby(["termin_label", "termin_sort"], dropna=True):
    for test_label, col in ap_metrics.items():
        val = weighted_mean(g, col)
        if pd.notna(val):
            ap_rows.append(
                {
                    "termin_label": termin_label,
                    "termin_sort": termin_sort,
                    "test": test_label,
                    "value": float(val),
                }
            )

ap_ts = pd.DataFrame(ap_rows)

if ap_ts.empty:
    st.info("No AP data available for the selected filters (all AP fields are empty).")
else:
    # safe sort
    if "termin_sort" in ap_ts.columns:
        ap_ts = ap_ts.sort_values("termin_sort")

    fig_ap = px.line(
        ap_ts,
        x="termin_label",
        y="value",
        color="test",
        markers=True,
    )
    fig_ap.update_layout(
        xaxis_title="Termin",
        yaxis_title="Score",
        xaxis_tickangle=-35,
        legend_title="Test",
    )
    st.plotly_chart(fig_ap, use_container_width=True)

# ---------------- Grade distribution ----------------
st.subheader("Grade distribution (sum) for current filters")

grade_cols = [f"note_{k}" for k in [1, 2, 3, 4, 5, 6]]
g = f.copy()
for c in grade_cols:
    g[c] = pd.to_numeric(g[c], errors="coerce")

gd = g[grade_cols].sum(min_count=1).reset_index()
gd.columns = ["grade", "count"]
gd["grade"] = gd["grade"].str.replace("note_", "Note ", regex=False)

fig3 = px.bar(gd, x="grade", y="count")
fig3.update_layout(xaxis_title="Grade", yaxis_title="Count")
st.plotly_chart(fig3, width="stretch")

st.divider()

# ---------------- Data preview ----------------
st.subheader("Data preview")

preview_cols = [
    "termin_label",
    "beruf",
    "pm",
    "pm_name",
    "anzahl_teilnehmer",
    "anzahl_bestanden",
    "pass_rate",
    "avg_points",
    "ap1_einrichtungArbeitsplatz",
    "ap2_planenSoftwareprojekt",
    "ap2_planenSoftwareprodukt",
    "ap2_entwicklungAlgorithmen",
    "ap2_wiso",
    "note_1",
    "note_2",
    "note_3",
    "note_4",
    "note_5",
    "note_6",
]

preview = f.sort_values(["termin_sort", "pm_name"], na_position="last").loc[:, preview_cols]
st.dataframe(preview, width="stretch")
