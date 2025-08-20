# streamlit_app.py
import os
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px

DATA_DIR = "data"
CAT_GROWTH = os.path.join(DATA_DIR, "category_growth.csv")
MAK_GROWTH = os.path.join(DATA_DIR, "manufacturer_growth.csv")

st.set_page_config(page_title="VAHAN Investor Dashboard", layout="wide")
st.title("📊 Vehicle Registration — Investor Dashboard")
st.caption("Source: VAHAN public analytics dashboard (scraped)")

# Data load with graceful fallback
if not (os.path.exists(CAT_GROWTH) and os.path.exists(MAK_GROWTH)):
    st.warning("Prepared CSVs missing. Run `python data_prep.py` first. Using inline mock data temporarily.")
    # minimal mock
    months = pd.date_range("2023-01-01", "2024-12-01", freq="MS")
    cat_growth = pd.DataFrame({
        "month": list(months)*3,
        "category": ["2W"]*len(months) + ["3W"]*len(months) + ["4W"]*len(months),
        "registrations": np.random.randint(1e4, 3e5, size=len(months)*3)
    })
    cat_growth["QoQ_growth_pct"] = cat_growth.groupby("category")["registrations"].pct_change()*100
    cat_growth["YoY_growth_pct"] = cat_growth.groupby("category")["registrations"].pct_change(12)*100
    mak_growth = cat_growth.rename(columns={"category":"manufacturer"})
else:
    cat_growth = pd.read_csv(CAT_GROWTH, parse_dates=["month"])
    mak_growth = pd.read_csv(MAK_GROWTH, parse_dates=["month"])

# Sidebar controls
st.sidebar.header("Filters")
min_d, max_d = cat_growth["month"].min(), cat_growth["month"].max()
date_range = st.sidebar.date_input("Date range", [min_d, max_d])
cat_opts = sorted(cat_growth["category"].dropna().unique().tolist())
mk_opts  = sorted(mak_growth["manufacturer"].dropna().unique().tolist())
sel_cats = st.sidebar.multiselect("Vehicle categories", cat_opts, default=cat_opts)
sel_mks  = st.sidebar.multiselect("Manufacturers", mk_opts, default=mk_opts[:8])

# Filter
catf = cat_growth[(cat_growth["category"].isin(sel_cats)) & (cat_growth["month"].between(pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])))]
mkf  = mak_growth[(mak_growth["manufacturer"].isin(sel_mks)) & (mak_growth["month"].between(pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])))]


# ----------- Category view
st.subheader("🚗 Category — Trend & Growth")
col1, col2 = st.columns(2)

with col1:
    st.markdown("**Monthly registrations by category**")
    fig = px.line(catf, x="month", y="registrations", color="category", markers=True)
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.markdown("**YoY growth (%) by category**")
    # average YoY by month for visual smoothness across categories
    fig2 = px.line(catf, x="month", y="YoY_growth_pct", color="category", markers=True)
    st.plotly_chart(fig2, use_container_width=True)

st.markdown("**QoQ growth (%) — latest month snapshot**")
latest_m = catf["month"].max()
snap = catf[catf["month"] == latest_m][["category", "QoQ_growth_pct", "YoY_growth_pct", "registrations"]].sort_values("QoQ_growth_pct", ascending=False)
st.dataframe(snap.set_index("category"))

# ----------- Manufacturer view
st.subheader("🏭 Manufacturers — Trend & Growth")
col3, col4 = st.columns(2)
with col3:
    st.markdown("**Monthly registrations by selected manufacturers**")
    fig3 = px.line(mkf, x="month", y="registrations", color="manufacturer", markers=True)
    st.plotly_chart(fig3, use_container_width=True)
with col4:
    st.markdown("**YoY growth (%) by manufacturer**")
    fig4 = px.line(mkf, x="month", y="YoY_growth_pct", color="manufacturer", markers=True)
    st.plotly_chart(fig4, use_container_width=True)

# ----------- Investor Insights
st.subheader("💡 Quick Investor Insights")
def bullet(text):
    st.markdown(f"- {text}")

if not catf.empty:
    # find leader category latest month
    top_cat = catf[catf["month"]==latest_m].sort_values("registrations", ascending=False).head(1)["category"].iloc[0]
    bullet(f"**{top_cat}** is leading in latest month ({latest_m.date()}) by registrations among selected categories.")
    # strongest YoY among categories
    cat_yoy_latest = catf[catf["month"]==latest_m].dropna(subset=["YoY_growth_pct"]).sort_values("YoY_growth_pct", ascending=False)
    if not cat_yoy_latest.empty:
        bullet(f"Strongest **YoY** growth among categories: **{cat_yoy_latest.iloc[0]['category']}** at ~{cat_yoy_latest.iloc[0]['YoY_growth_pct']:.1f}%.")

if not mkf.empty:
    mk_latest = mkf[mkf["month"]==mkf['month'].max()].copy()
    if not mk_latest.empty:
        top_maker = mk_latest.sort_values("registrations", ascending=False).iloc[0]
        bullet(f"Top manufacturer in latest month: **{top_maker['manufacturer']}** with ~{int(top_maker['registrations']):,} registrations.")
        mk_yoy_best = mk_latest.dropna(subset=["YoY_growth_pct"]).sort_values("YoY_growth_pct", ascending=False)
        if not mk_yoy_best.empty:
            bullet(f"Best **YoY** momentum among selected makers: **{mk_yoy_best.iloc[0]['manufacturer']}** at ~{mk_yoy_best.iloc[0]['YoY_growth_pct']:.1f}%.")

st.info("Note: If scraping couldn’t access some months, missing months are filled with zeros so growth may appear volatile. You can adjust the date range to focus on periods with complete data.")
