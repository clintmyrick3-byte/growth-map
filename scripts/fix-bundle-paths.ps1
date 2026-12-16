# Run after `malloyyo dashboard bundle --out docs` on Windows.
#
# malloyyo 0.2.87's bundler builds the dashboard entry path with a Windows
# backslash (dashboards\overview.malloy), so it never finds the model files it
# imports and writes an empty table map: window.__TABLE_FILES__ = {};
# The bundled page then asks DuckDB-WASM for 'docs/state_monthly.parquet', which
# does not exist relative to the site root ("No files found that match the
# pattern"). On macOS/Linux the bundler writes the map below itself; this
# script writes the same entry. The model keeps its project-relative path, so
# `malloyyo dashboard dev` is unaffected.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$file = Join-Path $root 'docs\assets\model-files.js'

$tableFiles = '{"docs/state_monthly.parquet":"./state_monthly.parquet"}'

$js = [IO.File]::ReadAllText($file)
$fixed = [regex]::Replace($js, 'window\.__TABLE_FILES__ = \{[^\r\n]*\};', "window.__TABLE_FILES__ = $tableFiles;")
if ($fixed -notmatch [regex]::Escape($tableFiles)) { throw "window.__TABLE_FILES__ not found in $file" }
[IO.File]::WriteAllText($file, $fixed, (New-Object Text.UTF8Encoding $false))
Write-Output "Patched $file -> __TABLE_FILES__ = $tableFiles"
