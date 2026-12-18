# SCRUM-20 technical verification

Verification covers directed routing, disconnected graphs, assumed speeds, multiple centres, coverage boundaries and exact thresholds, population joins, closure detours and before/after consistency.

Integration update, 18 December 2026: [main-compatible verification](../g2-integration/README.md)
supersedes the separate MCP registry described in the original delivery. Install
`requirements-gis-tools.txt` for the full G2 suite. The 87-test count below is
the historical run; current results are recorded in the integration handoff.

Two defects were corrected:

- Coverage bands now use the same inclusive, unrounded thresholds as the coverage flags. A tiny excess above a threshold no longer receives the lower band.
- Partial coverage of a one-way self-loop uses its separate forward and reverse costs. Segment 7702 no longer gains access through its forbidden direction. The baseline and closure 30-minute layers were regenerated; community totals are unchanged.

The current baseline serves 455/613/640 communities within 10/20/30 minutes. There are 46 graph-unreachable communities, 3 beyond 30 minutes and 161 unassessed beyond the 500 m snap limit. Synthetic closure VCL_0018 increases travel times for three communities and reduces 10-minute coverage from 455 to 454. Urif changes from 9.4337 to 10.1075 minutes to the same facility.

## Reproduce verification

From the application root in PowerShell, with project dependencies installed:

```powershell
$env:PYTHONPATH = 'src'
$env:PYTHONUTF8 = '1'
python -B -m unittest discover -s tests/gis -v
python -B -m unittest discover -s tests/registry -v
python -B -m unittest discover -s tests/runtime -v
python -B -m unittest discover -s tests/integration -v
python -B scripts/rehearse_scrum20_demo.py --output "$env:TEMP\scrum20_demo.json"
```

The four suites pass 87 tests: GIS 60, registry 3, runtime 12 and shared consumer integration 12. The local MCP rehearsal checks 12 successful calls and the expected `INVALID_THRESHOLD` rejection for 15 minutes. Choose any writable local path for `--output`; its transcript is generated evidence and does not need committing.

Scenario 1/5 tests now import main's actual production modules from `src`, without
adding the old upstream fixture package to Python's path or replacing production
geometry with a fixture. The pinned sources in [fixture provenance](../../tests/integration/upstream/PROVENANCE.json)
remain historical evidence only. Scenario 5 benefits use point populations; G2
coverage population counts each linked boundary once.

## Remaining acceptance

The integration retains main as the sole route-tool owner, with main's arguments,
error envelopes and alternative-route meaning. The G2-specific registry is
removed and the rehearsal uses the same canonical tools as the app. Current
local verification is recorded separately; hosted release verification and
named reviewer/demo sign-off remain distinct from these automated checks.

Facility availability is unknown. Speeds, directions and the selected closure are academic assumptions. The network uses EPSG:32636 metres; GeoJSON uses EPSG:4326 longitude then latitude; times are minutes. Historical obstacles do not automatically close roads, and population estimates use 2017 data as access-point proxies.
