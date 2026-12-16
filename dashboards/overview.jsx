import React from "react";
import { VegaChart, filters, useQuery } from "@malloyyo/dashboard";
import { usStatesTopo } from "./lib/us_states_topo.js";

// Page 1: US map of high-propensity business applications (HBA), shown on the
// dashboard as "Likely Employers", per 100k
// residents for the latest complete month, next to the Top 10 states to target.
// Queries live in overview.malloy.
//
// Drill to the state detail page: a custom component doesn't get the Malloy
// renderer (so no `# drill` cells), so clicking a state in the table or on the
// map sends the runtime's own "navigate" message to the trusted parent page
// (the same message `# drill` sends), seeding the STATE given.

const INK = "#111827";
const MUTED = "var(--dash-muted, #6b7280)";
const HAVEN_GRAY = "#9ca3af"; // WY/DE: outside the color scale
const SEQ = ["#cce3fd", "#0e3d7e"]; // one-hue sequential blue, light -> dark

const states = { values: usStatesTopo, format: { type: "topojson", feature: "states" } };
const withShape = [{ lookup: "state_fips", from: { data: states, key: "id" }, as: "geo" }];
const tooltip = [
  { field: "state", title: "State" },
  { field: "hba_per_100k", title: "Likely Employers per 100k residents", format: ".1f" },
  { field: "hba_yoy_change", title: "Likely Employers vs. last year", format: "+.1%" },
  { field: "avg_unemployment_rate", title: "Unemployment rate (%)", format: ".1f" },
  { field: "hba_share", title: "Likely Employers share of all filings", format: ".1%" },
];

const mapSpec = {
  height: 400,
  projection: { type: "albersUsa" },
  layer: [
    // Every state outline, so a state with no data still shows (light gray).
    { data: states, mark: { type: "geoshape", fill: "#efefef", stroke: "#ffffff", strokeWidth: 0.75 } },
    // Colored states (WY and DE excluded, so they don't stretch the scale).
    {
      transform: [{ filter: "!datum.is_registration_haven" }, ...withShape],
      mark: { type: "geoshape", stroke: "#ffffff", strokeWidth: 0.75, tooltip: true },
      encoding: {
        shape: { field: "geo", type: "geojson" },
        color: {
          field: "hba_per_100k",
          type: "quantitative",
          scale: { range: SEQ, zero: false },
          legend: { title: "Likely Employers per 100k", orient: "bottom", gradientLength: 220, format: ".0f" },
        },
        tooltip,
      },
    },
    // WY and DE in gray, with the reason in the tooltip.
    {
      transform: [
        { filter: "datum.is_registration_haven" },
        { calculate: "'Out-of-state LLC registrations, not local hiring'", as: "note" },
        ...withShape,
      ],
      mark: { type: "geoshape", fill: HAVEN_GRAY, stroke: "#ffffff", strokeWidth: 0.75, tooltip: true },
      encoding: {
        shape: { field: "geo", type: "geojson" },
        tooltip: [...tooltip, { field: "note", title: "Gray because" }],
      },
    },
  ],
  config: { view: { stroke: null } },
};

function openState(name) {
  if (!name) return;
  window.parent.postMessage(
    { type: "navigate", dashboard: "state_detail", givens: { STATE: filters.oneOf(name) } },
    "*",
  );
}

// Vega's SVG renderer binds each mark's scenegraph item to its element
// (__data__), so a click on a state shape tells us which row it was.
function onMapClick(e) {
  for (let el = e.target; el && el !== e.currentTarget; el = el.parentNode) {
    const row = el.__data__ && el.__data__.datum;
    if (row && row.state) return openState(row.state);
  }
}

const pctSigned = (x) => (x == null ? "–" : `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(1)}%`);

function TopTable({ rows }) {
  const th = { textAlign: "left", fontWeight: 600, fontSize: 12, color: MUTED, padding: "6px 8px", borderBottom: "1px solid var(--dash-border, #e5e7eb)" };
  const td = { padding: "7px 8px", fontSize: 14, borderBottom: "1px solid #f1f2f4", fontVariantNumeric: "tabular-nums" };
  return (
    <table style={{ width: "100%", borderCollapse: "collapse" }}>
      <thead>
        <tr>
          <th style={{ ...th, width: 28 }}>#</th>
          <th style={th}>State</th>
          <th style={{ ...th, textAlign: "right" }}>Likely Employers per 100k</th>
          <th style={{ ...th, textAlign: "right" }}>vs. last year</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={r.state}>
            <td style={{ ...td, color: MUTED }}>{i + 1}</td>
            <td style={td}>
              <a
                href="#"
                onClick={(e) => { e.preventDefault(); openState(r.state); }}
                style={{ color: "var(--dash-accent, #2563eb)", textDecoration: "none", fontWeight: 500 }}
              >
                {r.state}
              </a>
            </td>
            <td style={{ ...td, textAlign: "right" }}>{r.hba_per_100k == null ? "–" : r.hba_per_100k.toFixed(1)}</td>
            <td style={{ ...td, textAlign: "right" }}>{pctSigned(r.hba_yoy_change)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const monthLabel = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" }) : "";

const card = {
  background: "var(--dash-panel-bg, #fff)",
  color: INK,
  border: "1px solid var(--dash-border, #e5e7eb)",
  borderRadius: "var(--dash-radius, 8px)",
  padding: 16,
  minWidth: 0,
};
const h2 = { fontSize: 15, fontWeight: 600, margin: "0 0 2px" };
const note = { fontSize: 12, color: MUTED, margin: "8px 0 0", lineHeight: 1.45 };

export default function Dashboard({ givens }) {
  const { rows, loading, error } = useQuery({ query: "map_rows", givens });
  const top = useQuery({ query: "top_states", givens });
  const month = monthLabel(rows?.[0]?.latest_month);

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <h1 style={{ fontSize: 24, lineHeight: 1.25, margin: "0 0 4px" }}>Where New Employers Are Forming</h1>
      <p style={{ fontSize: 14, color: MUTED, margin: "0 0 16px" }}>
        A lead guide for payroll sales: states where new businesses likely to hire are being formed, sized
        by population. Updated weekly.
      </p>
      {(error || top.error) && <pre style={{ color: "crimson", whiteSpace: "pre-wrap" }}>{String(error || top.error)}</pre>}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "flex-start" }}>
        <div style={{ ...card, flex: "3 1 560px" }}>
          <h2 style={h2}>Likely Employers per 100k residents{month && `, ${month}`}</h2>
          <p style={{ ...note, marginTop: 0 }}>
            <b>Likely Employers</b> = new business filings likely to hire employees. Hover a state for
            details; click it for its monthly trend.
          </p>
          <div style={{ opacity: loading ? 0.5 : 1, cursor: "pointer" }} onClick={onMapClick}>
            <VegaChart spec={mapSpec} data={rows || []} />
          </div>
          <p style={note}>
            <span
              style={{
                display: "inline-block", width: 10, height: 10, background: HAVEN_GRAY,
                borderRadius: 2, marginRight: 6, verticalAlign: "-1px",
              }}
            />
            <b>Wyoming and Delaware are gray</b>: their high rates come from out-of-state LLC registrations,
            not local hiring, so they're left out of the color scale and the Top 10.
          </p>
        </div>

        <div style={{ ...card, flex: "2 1 320px" }}>
          <h2 style={h2}>Top 10 states to target</h2>
          <p style={{ ...note, marginTop: 0 }}>
            Ranked by Likely Employers per 100k residents{month && ` (${month})`}, excluding WY and DE. Click a state for
            its monthly trend.
          </p>
          <div style={{ opacity: top.loading ? 0.5 : 1 }}>
            <TopTable rows={top.rows || []} />
          </div>
        </div>
      </div>

      <p style={{ ...note, marginTop: 16 }}>
        Latest complete month = the newest month with both unemployment (BLS) and business-application
        (Census BFS) data for every state. October 2025 unemployment is missing for all states (federal
        shutdown). All series are seasonally adjusted.
      </p>
    </div>
  );
}
