# Where New Employers Are Forming

A lead guide for payroll sales: which US states are forming the most new businesses likely to hire, sized by population. Updated weekly.

**Live site:** https://clintmyrick3-byte.github.io/growth-map/

| Page | What it shows |
|---|---|
| [US Map](https://clintmyrick3-byte.github.io/growth-map/overview.html) | States colored by Likely Employers (high-propensity business applications: new filings likely to hire employees) per 100k residents for the latest complete month, with the Top 10 states to target. Hover a state for Likely Employers per 100k, YoY change, unemployment rate and share of filings. Click a state (map or table) for its detail page. |
| [State Detail](https://clintmyrick3-byte.github.io/growth-map/state_detail.html) | One state's headline numbers for the latest complete month, plus monthly Likely Employers per 100k and unemployment rate since 2019. Pick a state from the dropdown, or arrive from the map. |

## The data

- **Unemployment rate**: BLS Local Area Unemployment Statistics, by state, seasonally adjusted.
- **Business applications**: Census Business Formation Statistics, by state, seasonally adjusted. High-propensity applications are the ones likeliest to become employers with payroll.
- **Population**: Census state population estimates (latest vintage).

One row = one state (50 + DC) in one month, Jan 2019 onward: `docs/state_monthly.parquet`, built by `scripts/build_data.py`.

"Latest complete month" = the newest month where every state has both unemployment and business-application data (the newest month usually has business data but no unemployment yet).

**Notes**
- Wyoming and Delaware are shown in gray and left out of the color scale and the Top 10. Their high rates come from out-of-state LLC registrations (low-cost registered agents), not local hiring.
- October 2025 unemployment is missing for every state (federal shutdown). It shows as a gap, never as zero.

## Files

- `growth.malloy` / `index.malloy`: the semantic model (`state_months`) and its published surface.
- `dashboards/lib/common.malloy`: shared by both dashboards: the `state` drill dimension, the WY/DE flag, the `STATE` given.
- `dashboards/overview.malloy` + `overview.jsx`: page 1. The map is a `<VegaChart>` (see below); the queries are in the `.malloy` file.
- `dashboards/lib/us_states_topo.js`: US state outlines (TopoJSON) for the map, copied from the Malloy renderer bundled with malloyyo.
- `dashboards/state_detail.malloy`: page 2, a tag-only dashboard.
- `scripts/build_data.py`: downloads and builds the parquet. `.github/workflows/update-data.yml` runs it every Monday and commits the new parquet.
- `scripts/fix-bundle-paths.ps1`: a fix for a bundler bug (see below).
- `docs/`: the published site (bundled pages + the parquet).

## Why the map is custom

Malloy's built-in `# shape_map` draws a state map, but as a static picture: no hover and no click, and it colors by one value. So page 1 draws the map with `<VegaChart>`:

- Dashboard charts have no network access, so the state outlines are embedded (`dashboards/lib/us_states_topo.js`).
- WY and DE are drawn in their own gray layer, so they don't stretch the color scale.
- A custom component doesn't get the Malloy renderer, so `# drill` links don't render in it. Clicking a state (in the table, or on the map) sends the runtime's own `navigate` message, the same one `# drill` sends, to open State Detail with that state.

## Bundler bug (malloyyo 0.2.87, Windows)

`malloyyo dashboard bundle` builds dashboard paths with a Windows backslash, never finds the model's data reference, and writes `window.__TABLE_FILES__ = {};`. The published pages then can't find `docs/state_monthly.parquet`. `scripts/fix-bundle-paths.ps1` (copied from my NFL dashboard repo) writes the missing entry (`docs/state_monthly.parquet` -> `./state_monthly.parquet`) after bundling.

## How to rebuild

```powershell
npm run lint    # malloyyo lint
npm run build   # bundle into docs/ with the site title, then run the fix script
npm run dev     # live preview at http://localhost:4173 (no fix needed)
```

Always bundle through `npm run build`. Without `--title` the site falls back to the folder name, and without the fix script the published pages can't find the data. Commit `docs/` and push; GitHub Pages serves `main` / `docs`.

The weekly data refresh only replaces `docs/state_monthly.parquet`. The pages fetch it in the browser, so no rebuild is needed for new data.
