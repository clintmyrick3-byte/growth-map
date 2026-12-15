"""Build data/state_monthly.parquet: state unemployment vs. new business applications.

Sources (verified 2026-12-14):
  * BLS LAUS via the public API v2
      POST https://api.bls.gov/publicAPI/v2/timeseries/data/
      Series LASST{FIPS}0000000000003 = state unemployment rate, seasonally adjusted
      ("LA" survey, "S" = seasonally adjusted, "ST{FIPS}00000000000" area, "03" = rate).
      Works without a key (25 series/query, 10 years/query, 25 queries/day);
      BLS_API_KEY (from the environment or a .env file in the repo root)
      raises that to 50 series, 20 years, 500 queries/day.
  * Census Business Formation Statistics, monthly bulk CSV
      https://www.census.gov/econ/bfs/csv/bfs_monthly.csv
      Filter: sa == "A" (seasonally adjusted), naics_sector == "TOTAL",
      series BA_BA (business applications) and BA_HBA (high-propensity applications).
      (The Census time-series API for BFS now requires a key; this CSV does not.)
  * Census annual state population estimates (Population Estimates Program)
      https://www2.census.gov/programs-surveys/popest/datasets/2020-{V}/state/totals/NST-EST{V}-ALLDATA.csv
      The newest vintage V is discovered from the datasets/ directory listing.
      Each month gets its own year's July 1 estimate (POPESTIMATE{year});
      years before the vintage starts use its first year, years after it use its last.

Usage:
    python scripts/build_data.py
"""

from __future__ import annotations

import io
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
# Load BLS_API_KEY from .env if present; a real environment variable wins.
load_dotenv(ROOT / ".env", override=False)

START_YEAR = 2019
END_YEAR = date.today().year

BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BFS_URL = "https://www.census.gov/econ/bfs/csv/bfs_monthly.csv"
POPEST_ROOT = "https://www2.census.gov/programs-surveys/popest/datasets/"

OUT_PATH = ROOT / "data" / "state_monthly.parquet"

# 50 states + DC: (name, USPS abbreviation, FIPS code)
STATES = [
    ("Alabama", "AL", "01"), ("Alaska", "AK", "02"), ("Arizona", "AZ", "04"),
    ("Arkansas", "AR", "05"), ("California", "CA", "06"), ("Colorado", "CO", "08"),
    ("Connecticut", "CT", "09"), ("Delaware", "DE", "10"),
    ("District of Columbia", "DC", "11"), ("Florida", "FL", "12"),
    ("Georgia", "GA", "13"), ("Hawaii", "HI", "15"), ("Idaho", "ID", "16"),
    ("Illinois", "IL", "17"), ("Indiana", "IN", "18"), ("Iowa", "IA", "19"),
    ("Kansas", "KS", "20"), ("Kentucky", "KY", "21"), ("Louisiana", "LA", "22"),
    ("Maine", "ME", "23"), ("Maryland", "MD", "24"), ("Massachusetts", "MA", "25"),
    ("Michigan", "MI", "26"), ("Minnesota", "MN", "27"), ("Mississippi", "MS", "28"),
    ("Missouri", "MO", "29"), ("Montana", "MT", "30"), ("Nebraska", "NE", "31"),
    ("Nevada", "NV", "32"), ("New Hampshire", "NH", "33"), ("New Jersey", "NJ", "34"),
    ("New Mexico", "NM", "35"), ("New York", "NY", "36"),
    ("North Carolina", "NC", "37"), ("North Dakota", "ND", "38"), ("Ohio", "OH", "39"),
    ("Oklahoma", "OK", "40"), ("Oregon", "OR", "41"), ("Pennsylvania", "PA", "42"),
    ("Rhode Island", "RI", "44"), ("South Carolina", "SC", "45"),
    ("South Dakota", "SD", "46"), ("Tennessee", "TN", "47"), ("Texas", "TX", "48"),
    ("Utah", "UT", "49"), ("Vermont", "VT", "50"), ("Virginia", "VA", "51"),
    ("Washington", "WA", "53"), ("West Virginia", "WV", "54"),
    ("Wisconsin", "WI", "55"), ("Wyoming", "WY", "56"),
]
STATES_DF = pd.DataFrame(STATES, columns=["state_name", "state_abbr", "state_fips"])

COLUMNS = [
    "state_name", "state_abbr", "state_fips", "month",
    "unemployment_rate", "business_applications", "high_propensity_apps",
    "population",
]


def bls_series_id(fips: str) -> str:
    return f"LASST{fips}0000000000003"


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _post_bls(payload: dict, retries: int = 3) -> dict:
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(BLS_URL, json=payload, timeout=60)
            r.raise_for_status()
            body = r.json()
            if body.get("status") != "REQUEST_SUCCEEDED":
                raise RuntimeError(f"BLS API: {body.get('status')} {body.get('message')}")
            return body
        except (requests.RequestException, RuntimeError) as exc:
            if attempt == retries:
                raise
            print(f"  BLS request failed ({exc}); retrying...", file=sys.stderr)
            time.sleep(5 * attempt)
    raise AssertionError("unreachable")


def fetch_bls() -> pd.DataFrame:
    key = os.environ.get("BLS_API_KEY", "").strip()
    max_series, max_years = (50, 20) if key else (25, 10)
    print(f"BLS: {'using' if key else 'no'} API key "
          f"({max_series} series/query, {max_years} years/query)")

    id_to_fips = {bls_series_id(f): f for _, _, f in STATES}
    series_ids = list(id_to_fips)
    years = list(range(START_YEAR, END_YEAR + 1))

    records = []
    for year_block in _chunks(years, max_years):
        for id_block in _chunks(series_ids, max_series):
            payload = {
                "seriesid": id_block,
                "startyear": str(year_block[0]),
                "endyear": str(year_block[-1]),
            }
            if key:
                payload["registrationkey"] = key
            body = _post_bls(payload)
            for msg in body.get("message", []):
                print(f"  BLS note: {msg}")
            for s in body["Results"]["series"]:
                fips = id_to_fips[s["seriesID"]]
                for obs in s["data"]:
                    period = obs["period"]
                    if not period.startswith("M") or period == "M13":  # M13 = annual avg
                        continue
                    try:
                        value = float(obs["value"])
                    except ValueError:  # "-" marks unavailable
                        continue
                    records.append({
                        "state_fips": fips,
                        "month": pd.Timestamp(int(obs["year"]), int(period[1:]), 1),
                        "unemployment_rate": value,
                    })

    df = pd.DataFrame(records).drop_duplicates(["state_fips", "month"])
    print(f"  {len(df):,} rows, {df['state_fips'].nunique()} states")
    return df


def fetch_bfs() -> pd.DataFrame:
    print("Census BFS: downloading monthly CSV")
    r = requests.get(BFS_URL, timeout=120)
    r.raise_for_status()
    raw = pd.read_csv(io.StringIO(r.text), dtype=str)

    months = ["jan", "feb", "mar", "apr", "may", "jun",
              "jul", "aug", "sep", "oct", "nov", "dec"]
    expected = {"sa", "naics_sector", "series", "geo", "year", *months}
    missing_cols = expected - set(raw.columns)
    if missing_cols:
        raise RuntimeError(f"BFS CSV layout changed; missing columns {missing_cols}")

    sub = raw[
        (raw["sa"] == "A")
        & (raw["naics_sector"] == "TOTAL")
        & (raw["series"].isin(["BA_BA", "BA_HBA"]))
        & (raw["geo"].isin(STATES_DF["state_abbr"]))
        & (raw["year"].astype(int) >= START_YEAR)
    ]

    long = sub.melt(id_vars=["series", "geo", "year"], value_vars=months,
                    var_name="mon", value_name="value")
    long["value"] = pd.to_numeric(long["value"].str.replace(",", ""), errors="coerce")
    long = long.dropna(subset=["value"])
    long["month"] = pd.to_datetime(
        long["year"] + "-" + long["mon"].map({m: i + 1 for i, m in enumerate(months)}).astype(str) + "-01"
    )

    wide = (long.pivot_table(index=["geo", "month"], columns="series",
                             values="value", aggfunc="first")
                .reset_index()
                .rename(columns={"geo": "state_abbr",
                                 "BA_BA": "business_applications",
                                 "BA_HBA": "high_propensity_apps"}))
    wide.columns.name = None
    print(f"  {len(wide):,} rows, {wide['state_abbr'].nunique()} states")
    return wide


def fetch_population() -> tuple[pd.DataFrame, int]:
    """Return (state_fips, year, population) from the newest Census vintage."""
    listing = requests.get(POPEST_ROOT, timeout=60)
    listing.raise_for_status()
    vintages = sorted({int(v) for v in re.findall(r'href="2020-(\d{4})/"', listing.text)},
                      reverse=True)
    if not vintages:
        raise RuntimeError("No 2020-YYYY vintages found in Census popest listing")

    for v in vintages:  # newest first; skip a vintage whose state file isn't posted yet
        url = f"{POPEST_ROOT}2020-{v}/state/totals/NST-EST{v}-ALLDATA.csv"
        r = requests.get(url, timeout=60)
        if r.status_code == 404:
            continue
        r.raise_for_status()
        raw = pd.read_csv(io.StringIO(r.content.decode("latin-1")), dtype=str)
        break
    else:
        raise RuntimeError("No state population file found for any vintage")
    print(f"Census population: Vintage {v}")

    raw = raw[raw["SUMLEV"] == "040"]
    year_cols = [c for c in raw.columns if re.fullmatch(r"POPESTIMATE\d{4}", c)]
    pop = raw.melt(id_vars=["STATE"], value_vars=year_cols,
                   var_name="col", value_name="population")
    pop["year"] = pop["col"].str[-4:].astype(int)
    pop["population"] = pop["population"].astype("int64")
    pop = pop.rename(columns={"STATE": "state_fips"})[["state_fips", "year", "population"]]
    pop = pop[pop["state_fips"].isin(STATES_DF["state_fips"])]
    print(f"  {pop['state_fips'].nunique()} states, years {pop['year'].min()}-{pop['year'].max()}")
    return pop, v


def attach_population(df: pd.DataFrame, pop: pd.DataFrame) -> pd.DataFrame:
    lo, hi = pop["year"].min(), pop["year"].max()
    year = pd.to_datetime(df["month"]).dt.year.clip(lo, hi)
    out = df.assign(year=year).merge(pop, on=["state_fips", "year"], how="left")
    return out.drop(columns="year")


def build() -> pd.DataFrame:
    bls = fetch_bls().merge(STATES_DF, on="state_fips", how="left")
    bfs = fetch_bfs().merge(STATES_DF, on="state_abbr", how="left")

    # Outer join so months published by only one source (BFS usually leads BLS
    # by a month) stay visible; the check below reports those gaps.
    df = bls.merge(bfs, on=["state_name", "state_abbr", "state_fips", "month"],
                   how="outer")
    df["business_applications"] = df["business_applications"].round().astype("Int64")
    df["high_propensity_apps"] = df["high_propensity_apps"].round().astype("Int64")
    pop, _ = fetch_population()
    df = attach_population(df, pop)
    df["month"] = df["month"].dt.date  # written as a Parquet DATE
    return df[COLUMNS].sort_values(["state_abbr", "month"]).reset_index(drop=True)


def report(df: pd.DataFrame) -> None:
    print("\n=== Quick check ===")
    print(f"Rows: {len(df):,}   States: {df['state_abbr'].nunique()}")
    print(f"Date range: {df['month'].min()} to {df['month'].max()}")

    all_months = pd.date_range(f"{START_YEAR}-01-01", df["month"].max(), freq="MS").date
    grid = pd.MultiIndex.from_product([STATES_DF["state_abbr"], all_months],
                                      names=["state_abbr", "month"])
    full = df.set_index(["state_abbr", "month"]).reindex(grid)

    for col, label in [("population", "Census population"),
                       ("unemployment_rate", "BLS unemployment"),
                       ("business_applications", "BFS business apps"),
                       ("high_propensity_apps", "BFS high-propensity apps")]:
        gaps = full[full[col].isna()].reset_index()
        if gaps.empty:
            print(f"{label}: complete for all 51 states x {len(all_months)} months")
            continue
        no_state = sorted(set(STATES_DF["state_abbr"]) - set(full[col].dropna().index.get_level_values(0)))
        # Months missing for every state = source hasn't published yet / not covered.
        counts = gaps.groupby("month").size()
        all_missing = [str(m) for m, n in counts.items() if n == len(STATES_DF)]
        partial = gaps[~gaps["month"].astype(str).isin(all_missing)]
        print(f"{label}: {len(gaps)} missing state-months")
        if no_state:
            print(f"  states with no data at all: {no_state}")
        if all_missing:
            print(f"  months missing for all states: {all_missing}")
        if not partial.empty:
            print("  partial gaps (state: months):")
            for st, g in partial.groupby("state_abbr"):
                print(f"    {st}: {[str(m) for m in g['month']]}")

    print("\nLatest month with data, 5 sample states:")
    sample = df[df["state_abbr"].isin(["CA", "TX", "FL", "NY", "DC"])]
    for st, g in sample.groupby("state_abbr"):
        latest_u = g.dropna(subset=["unemployment_rate"]).iloc[-1]
        latest_b = g.dropna(subset=["business_applications"]).iloc[-1]
        print(f"  {st}: unemployment {latest_u['unemployment_rate']:.1f}% ({latest_u['month']})"
              f" | apps {latest_b['business_applications']:,}"
              f" / HBA {latest_b['high_propensity_apps']:,} ({latest_b['month']})"
              f" | pop {latest_b['population']:,}")


def main() -> None:
    df = build()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT_PATH, index=False)
    print(f"\nWrote {OUT_PATH.relative_to(ROOT)}")
    report(df)


if __name__ == "__main__":
    main()
