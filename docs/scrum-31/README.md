# SCRUM-31 — spatial preparation and reference checks

Historical preparation snapshot from 17 December, before the recorded scope
decision in `docs/handoffs/SCRUM-32.md`. The five health scenarios are the scope;
the conditional planning/indicator list below is not additional implementation
work. The auditor's frozen `--require-ready` snapshot is not a current release
gate. For current main-compatible integration and checks, see
[G2 integration](../g2-integration/README.md). Saved evidence remains unmodified.

Prepared 2026-12-17 for Mohammad. Local branch:
`SCRUM-31-g2-follow-up-to-scrum-4-and-scrum-11-deliver-ap`.
Preparation baseline: `57fed5aa7a4581ad0d8aa68c214c69f866299d16`.

This delivery audits the available inputs and existing G2 handoff. It adds a
read-only readiness auditor, adversarial tests and independently executed QGIS
references. Existing routing, coverage and closure services and source data
are unchanged. No new pilot analysis or shared MCP/UI implementation is added.

## Scope decision still required

The authoritative scope record is [SCRUM-30 at 85a44ba](https://github.com/ML-Health-Access/West-Bank-Emergency-Health-Access/blob/85a44ba0629911b59988475368c084e3e33563e8/docs/handoffs/SCRUM-30.md),
blob `ef05420b87b3522cbd90ef703a7dfbee90ca5dda`. Its technical audit is delivered;
the recorded instructor decisions, approved pilot AOI, source reuse decisions
and named reviews remain outstanding. Jira SCRUM-30 being Done does not approve
its conditional extensions. No row in that snapshot is an approved extension.

[SCRUM-31](https://baraamasri99.atlassian.net/browse/SCRUM-31) assigns Mohammad
spatial functions, geography compatibility and independent references. Hamza
supplies the approved layers and interface requirements. Basel owns canonical
MCP registration, the LLM adapter and the statistical/RAG work in SCRUM-32.
This document is Mohammad's preparation evidence, not a competing scope matrix
or a recorded approval from the instructor or another owner.

Before implementing an extension, record the accepted requirement IDs, decision
maker/date/evidence, approved AOI and source/version/reuse handoff in SCRUM-30.
If the decision is that existing health services suffice, link their evidence
and obtain the explicit no-extension decision. Unknown scope cannot close 31.
The readiness command preserves this pending snapshot; it does not query Jira
or discover later approvals automatically.

## Completed preparation

1. Audited all 11 registered source paths, hashes, dates and limitations; inspected
   the eight spatial sources' coordinates, IDs and geometry without rewriting them.
2. Reconciled 850 community access records with 566 census boundaries, saved
   10/20/30-minute coverage totals and their existing geographic crosswalk.
3. Prepared and ran independent QGIS checks of the seven GeoJSON sources,
   derived boundary/point links and three projected census-polygon samples.
4. Added 15 tests for geometry/ID defects, false statistical joins, incompatible
   population years, double counting and missing values. Also ran 41 existing
   routing/coverage/closure regression tests successfully.

These are preparation steps, not a percentage of the undecided extension scope.
No existing task is duplicated and no team member's implementation is changed.

## Measured input findings

The complete, reproducible observations and input hashes are in
[readiness.json](evidence/readiness.json).

- Community source: 850 points. Native `community_id` has duplicate codes
  `502778` and `0`, each appearing twice. The separate stable `place_id` catalogue
  has 850 unique keys. Neither proximity nor a duplicated native code authorizes
  merging records or declaring official locality equivalence.
- Census source: 566 polygons, with two invalid self-intersections at native
  IDs `10175` and `10245`. The existing SCRUM-4 **derived** GeoPackage has 566
  valid boundary geometries and all 850 linked points are covered by their
  recorded boundary. The derived geometries were already repaired by SCRUM-4;
  this preparation applies no further repair to either copy.
- Planning/screening source: 3,760 mixed features, including five invalid
  geometries (`WB_PLAN_001947`, `002233`, `002762`, `003299`, `003537`). These
  layers are screening inputs, not verified municipal zoning designations.
- Master facilities: 1,629 points; routing extract: 804; classified facility
  catalogue: 802 unique IDs. The two extract-only records are `WB_FAC_00516`
  and `WB_FAC_01126`, both typed `doctors`. These are different filtered
  populations. No automatic deletion, addition or deduplication is justified.
- Facility GeoJSONs have 49/35 Z-bearing features respectively. QGIS interprets
  both as **EPSG:4979**, agreeing with their source GeoPackage metadata; the
  runtime catalogue declares **EPSG:4326**. Both files omit a GeoJSON `crs`
  member. Record this dimensional/metadata mismatch before any new metric
  operation; do not certify heights or silently relabel coordinates. A future
  reviewed 2D operation must explicitly define its XY/vertical policy.
- Roads: 19,903 valid MultiLineStrings. Dated obstacles: 1,562 valid mixed
  features. Historical obstacle snapshots do not establish current closure.
- Synthetic candidate CSV: 50 points, retained as synthetic demonstration data.
  The historical survey metadata and synthetic training CSV are not verified
  PCBS indicator imports.
- `data/catalogues/spatial_layers.csv` is zero bytes. Use the existing
  `mcp_sources.json` catalogue as the audit input; older validation claims do
  not establish completeness of the current CSV. No catalogue repair is made.

## Geography and population review for Basel

The 850-to-566 handoff is a recorded geographic containment relation. It links
537 distinct boundaries; 143 boundaries have multiple access points. All 850
point links passed the independent QGIS intersection check. This is not an
approved official-code crosswalk for new PCBS tables.

Source identity classifications remain separate: 510 exact source-ID matches,
21 exact-ID/spatial conflicts, 314 without an exact source ID, and five name/
location candidates without official equivalence. Resolve or explicitly report
conflicts before joining a new indicator. Do not replace these classifications
with the fact that every point has a spatial link.

There are 163 missing point populations and 13 missing boundary populations.
NULL remains unknown and a genuine zero remains zero. Point population stays
in the point record; a boundary total is counted once per distinct linked
boundary. The baseline reconciles to 2,861,049 known residents over linked
boundaries. At 10/20/30 minutes, saved community counts are 455/613/640 and
distinct-boundary population sums are 2,390,932 / 2,753,770 / 2,774,580. These
are the existing 2017 estimated-access outputs, not current population or a
small-site population allocation.

For SCRUM-32, Basel must supply each approved table's publisher/table identity,
published geography/code namespace, boundary edition, reference year/period,
unit, numerator/denominator and missing-value rules. Mohammad can then validate
the geography crosswalk. Preserve unmatched/ambiguous keys. A locality total
cannot become a site or parcel population without an approved estimation method.

## Independent QGIS results

[qgis-reference.json](evidence/qgis-reference.json) records QGIS 3.44.15,
the exact Python-reference hash, input hashes and **66 comparisons: 64 pass,
two CRS mismatches** on the facility layers above. Its overall `passed` value
is deliberately false and its command returns 1. This is an unresolved source
contract finding, not a reason to change source data to produce a green report.

QGIS agrees on counts and validity, including the seven known invalid source
features. It independently verifies every point's linked derived boundary.
It also measures three existing derived census boundaries (`150920`, `301810`,
`10175`, with the `WB_BOUNDARY_GEOMOLG_` prefix) in EPSG:32636 and compares area
in m² and perimeter in metres with the Python result. The comparisons pass at
0.1 m² / 0.01 m tolerance. These are software parity tolerances proposed for
preparation, not instructor-approved acceptance thresholds or source positional
accuracy. These polygons are not an approved pilot AOI or cadastral reference.

## Conditional implementation handoff

The following groups describe what to pick up **only if accepted** in the
canonical matrix; they do not add requirements to the ticket:

- A01–A05 and the spatial part of A19: approved queryable plan polygons,
  designation dictionary, version/document identity and AOI. Then implement
  lookup, clipping, whole-AOI shares (including uncovered area) and ranking.
- A08/A10/A12/A14–A16: approved dated schools/parks/footprints, source IDs,
  duplicate-representation evidence and sufficient coverage outside the AOI.
  Then implement the accepted searches, metric buffers, gaps and dissolved
  building area. Containment alone does not prove two facilities are duplicates.
- A09/A11: existing facility/road data provide prerequisites, but straight-line
  mode and road lengths by class still need explicit scope/AOI and CRS policy.
  Existing network routes do not fulfill those different measurements.
- A06/A07/A13/A17/A20: cadastral, planned-road, walking and neighbourhood work
  remains conditional on approval and the corresponding supported layers.
  Do not reuse motor-vehicle costs as walking time.
- A22/A25/A26 and B01–B06: provide only the accepted spatial inputs/crosswalks
  to Basel. Official indicators, rates and plan-passage retrieval belong to
  SCRUM-32; UI drawing/context and MCP registration remain with their owners.

For an approved function, provide Basel and Hamza a schema and fixtures with
stable dataset/feature/upstream IDs, selected input identity, geometry/display
CRS, measurement CRS/method/units, source/date/version, coverage and limitations.
Distinguish zero matches, outside coverage, missing source, invalid/empty input
and unresolved statistical crosswalk. Supply expected context-preserving
follow-up outputs and independent QGIS feature/geometry/metric references.
Those new-function fixtures and acceptance checks remain pending scope and
data; the auditor's negative tests do not certify unimplemented tools.

## Reproduce locally

From the repository root with the application's dependencies installed:

```powershell
$env:PYTHONPATH = 'src;.'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m emergency_health_access.verification.scrum31
python -B -m unittest discover -s tests/acceptance/scrum31 -p test_readiness.py -q
python -B -m unittest tests.gis.test_scrum4_routing tests.gis.test_scrum20_coverage_closure -q
& 'D:\gislab\QGIS\bin\python-qgis-ltr.bat' -B scripts/verify_scrum31_qgis.py
```

The application commands were run using `.venv-scrum27\Scripts\python.exe`
(Python 3.14.6). [test-results.json](evidence/test-results.json) records results.
The existing regression suite emits Shapely deprecation/SQLite resource warnings;
its 41 tests pass. Fixing those legacy warnings is outside this preparation.

The Python auditor exits 0 for consistent saved-handoff invariants, not release
readiness. `--require-ready` exits **2** while this scope snapshot is pending.
The QGIS command exits **1** for the two recorded CRS mismatches. Re-run both
reports together after changing inputs or audit code. All source files are
opened read-only; hashes detect changes during the run.

## Remaining before Done

Record the scope/deferral decisions and source handoff; resolve or explicitly
accept the geometry/CRS/identity findings for the approved use. Implement only
accepted spatial gaps, then provide approved tolerances, schemas/fixtures,
independent references and a reviewed commit/handoff. If no extension is
accepted, obtain that explicit decision and link the existing verified services.
This local preparation alone does not close SCRUM-31. Nothing is pushed by
these commands.
