# SCRUM-21 · Scenario 3 coverage integration

This handoff covers the completed Scenario 3 baseline community coverage workflow in the GIS Assistant. [Parent Jira task](https://baraamasri99.atlassian.net/browse/SCRUM-21)

## Run the scenario

1. Install the existing project dependencies with `python -m pip install -r requirements.txt`.
2. From the repository root, run `python -m streamlit run app.py`.
3. Open **GIS** and select **Show coverage gaps**, or submit a coverage request such as `show coverage gaps` or `تغطية الطوارئ`.
4. Select **10**, **20**, or **30** minutes. The metrics, map points, legend and table describe the same baseline. The table includes the stable community ID, governorate, coverage status, estimated minutes, network snap distance in metres and nearest centre ID when available.
5. Expand **Retrieved evidence** for the existing population and community boundary references. The panel displays the review date, population reference year, coordinate reference system and assumptions behind the estimates.

## Implementation and dependencies

The GIS page supplies a default Scenario 3 handler through the existing dispatch interface. An explicitly supplied coverage handler still takes precedence, and requests for other scenarios continue through their existing handlers. Scenario 3 uses the reviewed community baseline, which covers the whole snapshot and needs no route origin.

The branch builds on [SCRUM-10's shared map](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/accdf51012177b821beb34ed40ba84d466e3dfb8). The two packaged data files are byte-for-byte Git blob matches from [SCRUM-20 commit 6df8616](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/6df86169636f34ff79b7689bdf45c0eca047cf99). [SCRUM-20 technical handoff](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/blob/6df86169636f34ff79b7689bdf45c0eca047cf99/docs/scrum-20/README.md)

- Each WGS84 point uses longitude then latitude. The table and map use the same record keyed by `place_id`, so reselecting the threshold updates both together.
- The loader uses SCRUM-20's inclusive `within_10_min`, `within_20_min` and `within_30_min` flags. The displayed journey times are rounded and can appear equal to a cutoff even when the original value exceeded it.
- Communities beyond the 500 m network snap limit stay **Unassessed**. Communities with a valid snap and no network path stay **Unreachable**. A community with a path longer than the selected threshold is **Over threshold**.
- The loader verifies IDs, coordinates, units, coverage bands and summary totals. Missing or inconsistent inputs surface a Scenario 3 error while the shared map stays available.
- This is modeled community-point coverage with assumed speeds and directions and unknown facility availability. The remaining SCRUM-21 scenarios and the five-scenario integration review are tracked in the parent task.

## Verified results

| Threshold | Within threshold | Over threshold | Unreachable | Unassessed | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10 min | 455 | 188 | 46 | 161 | 850 |
| 20 min | 613 | 30 | 46 | 161 | 850 |
| 30 min | 640 | 3 | 46 | 161 | 850 |

Verified all 850 community IDs, coverage bands and coordinate pairs against the upstream point GeoJSON. **24 tests passed** on Python 3.14.3 and Streamlit 1.68.0. The suite covered every threshold, rounded cutoff cases, input failure, chart/table/metric parity for every community, English and Arabic requests, evidence, the existing routing and MCP contracts, and the shared app shell. Streamlit integration was exercised using AppTest.

Run the full suite from the repository root in PowerShell.

```powershell
$env:PYTHONPATH = 'src'
$env:PYTHONUTF8 = '1'
python -B -m unittest discover -s tests -v
```

## Changed files

| File | Change |
| --- | --- |
| [coverage.py](../../src/emergency_health_access/gis/coverage.py) | Added validation and threshold selection over the reviewed baseline. |
| [gis_assistant.py](../../src/emergency_health_access/ui/pages/gis_assistant.py) | Connected Scenario 3 to the shared request form, map, summary and evidence panel. |
| [community_coverage.csv](../../data/processed/scenario_3/community_coverage.csv) | Packaged the pinned SCRUM-20 community rows, locations and coverage flags. |
| [coverage_summary.json](../../data/processed/scenario_3/coverage_summary.json) | Packaged the matching SCRUM-20 totals, units, source dates and assumptions. |
| [test_coverage.py](../../tests/gis/test_coverage.py) | Added data contract, threshold, missing-data and map/table integration tests. |
| [test_routing.py](../../tests/gis/test_routing.py) | Updated the existing route-to-coverage smoke test to expect a completed Scenario 3 result. |
| [SCRUM-21-Scenario-3.md](SCRUM-21-Scenario-3.md) | Recorded the implementation, dependencies, verification and reproduction steps. |
