# G2 compatibility with the team application

Prepared locally on 18 December 2026. Team baseline:
`fc20772bfebd2c5d360a8221d71276a429af5420` (`origin/main`).
Integration branch: `codex/g2-main-compatible`.

The application keeps the team's MCP server, GIS services, assistant, UI,
runtime requirements and all 15 schemas. Mohammad's network/data builders,
population handoff, service-area layers, regression tests and original
verification evidence are brought alongside that implementation. No second
MCP route registry is installed. The five health scenarios remain the scope
recorded in [SCRUM-32](../handoffs/SCRUM-32.md).

## Canonical interfaces

| Capability | Integrated entry point |
| --- | --- |
| Route to a facility | `calculate_emergency_route(origin, destination_facility_id)` |
| Distinct alternate route | `calculate_alternative_route(origin, destination_facility_id)` |
| Baseline community coverage | `get_coverage_baseline(threshold_min)` |
| Reviewed hypothetical closure | `get_road_closure_comparison(closure_id)` |
| Baseline/closure road service-area geometry | Python `gis.closure.service_area_layer(root, threshold, after_closure=...)` |
| Offline generation, nearest network distance and graph checks | `network.scrum11_engine.ScenarioEngine` and the retained builder scripts |

The former `runtime/scrum11_tools.py` is removed from the integration result.
Its coordinate-based route signatures are not registered over the team's
origin/destination contracts. A distinct alternate route and the detour for a
specific closed segment retain their different meanings. The closure tool
returns the recorded example detour, geometry and before/after comparison.

The accepted current error envelopes and argument validation remain in main's
server, including `INVALID_ARGUMENTS` for requests with the retired signatures.
No shared schema is replaced by a historical G2 copy.

## Data and dependency compatibility

- The existing main coverage CSV/summary, closure CSV/summary and three example
  route/segment GeoJSONs remain unchanged. The matching G2 outputs are not a
  competing set of community results.
- Cumulative 10/20/30-minute counts are 455/613/640. The 49 ranked assessed gaps
  are 46 unreachable plus three over 30 minutes. The 161 unassessed snaps are
  kept separate. The closure reduces 10-minute coverage to 454.
- Added raw service-area files support the G2 builders and QGIS references.
  Main continues to read its existing compressed layers. An explicitly executed
  builder now exports both raw GeoJSON and deterministic gzip, so a later
  rebuild cannot silently leave the site's compressed service areas stale.
- `requirements.txt` remains the team's deployment file. Optional
  `requirements-gis-tools.txt` includes that file plus Shapely 2.2.0 and
  Matplotlib 3.11.2 for offline preparation, plotting and G2 tests. A fresh-process
  smoke test blocks both packages and verifies canonical MCP coverage still works.
- The duplicated source ZIP and failed GRASS intermediate are excluded from
  this integration result. Baseline raw sources, original branches and the
  reviewed network/population handoff remain available.

## Verification

The integrated suite passed **340 tests**. The canonical MCP rehearsal passed
six tool calls, the unsupported-threshold check and six compressed layer reads.
All 15 main schemas are preserved. Main's server, runtime requirements, GIS and
assistant/UI implementation remain unchanged. The subsequent layout-history
merges retain the exact tree that passed the suite.

Current measured results and preservation checks are recorded in
[verification.json](verification.json). Run from the repository root with
Python 3.14 and a dedicated environment:

```powershell
python -m pip install -r requirements-gis-tools.txt
$env:PYTHONPATH = 'src;.'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m unittest discover -s tests -t . -q
python -B scripts/rehearse_scrum20_demo.py
```

The rehearsal uses six real in-process canonical MCP calls, checks the expected
unsupported-threshold rejection and reads all six compressed road service-area
layers through main's reader. Its transcript is local output under ignored
`.g2-runs/`; it is not a hosted or live-LLM test.

Consumer tests import the actual production routing, ranking and request modules
from `src`. Pinned historical upstream files remain provenance evidence only;
they are not added to the import path or used to replace production geometry.
Graph fixture hashes are calculated directly, independent of Git configuration.

SCRUM-27 screenshots, DOM exports, manifests and the old hosted observations are
retained as dated evidence, not rewritten as a passing result for a different
deployment. The SCRUM-31 readiness JSON is likewise the recorded earlier scope
snapshot; the later no-extension decision is in SCRUM-32.

This verifies local compatibility. Deployment identity, hosted retests and named
team reviews remain part of the final release process. No push or deployment is
performed by these commands.
