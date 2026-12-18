# SCRUM-27 acceptance references

The saved hosted run below targets the recorded historical deployment. Current
main includes subsequent teammate fixes; the archived screenshots and manifests
remain unchanged. See [G2 integration](../g2-integration/README.md) for current
local regression results. Local tests do not certify a hosted deployment.

## Final verification update — 2026-12-17

The live review app has now been exercised. See the [final verification record](final-verification/README.md)
and [per-case results](final-verification/hosted-results.json). At the UI level,
30 cases passed, one failed, one is partial and three remain blocked on hosted
test controls. Controlled local stress checks are recorded separately. The
published citation-numbering defect and remaining evidence/review gaps mean
SCRUM-27 is not ready for Done. A citation patch was verified locally, without
changing the deployed app or pushing files. The preparation notes below describe
the earlier 2026-12-16 state; they do not supersede the final record.

This task commit adds only verification code, query cases and instructions.
The integrated backend is an external dependency. Team notebooks, model bundles,
presentations and other tasks' deliverables are not copied into this commit.
Virtual environments, caches and generated evidence are ignored.

## Cases and acceptance status

[cases.json](../../tests/acceptance/scrum27/cases.json) contains 30 Arabic prompts
and five English comparisons covering routing, risk, coverage, hypothetical
closure, ranking, evidence and interaction failures. There are 27 executable
backend references and eight assistant-only cases. Calls explicitly declare their
tool and arguments; they do not test an LLM's understanding or tool selection.
All 35 assistant cases remain unexecuted and assistant metrics remain null.

## Run against the integrated backend

Use Python 3.14 with the backend requirements installed. The separate backend
checkout must contain the SCRUM-23 services and evaluated model artifacts.

```powershell
$env:PYTHONPATH = 'src;.'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:SCRUM27_BACKEND_ROOT = 'C:\path\to\integrated-backend'
python -B -m unittest discover -s tests/acceptance/scrum27 -p test_reference_verifier.py -q
python -B -m emergency_health_access.verification.scrum27 --require-complete
```

Alternatively use `--backend-root C:\path\to\integrated-backend`. The stdio runner
starts the real backend from that checkout with the current Python interpreter.
The live test skips explicitly if the backend is absent; it must run without
skips for backend evidence. In-process transport requires the backend in the same
checkout. Generated runs go to `.scrum27-runs/latest/`, with raw response hashes,
trace IDs, input fingerprints and separate backend/verification Git identities.
Exit 0 means references passed, 1 means failed references, and `--require-complete`
returns 2 while real hosted acceptance remains pending.

## Independent QGIS check

```powershell
& 'D:\gislab\QGIS\bin\python-qgis-ltr.bat' scripts/verify_scrum27_qgis.py
```

This audits 850 saved community points, threshold counts 455/613/640, 46
unreachable and 161 unassessed points. It measures Urif baseline/detour geometry
in EPSG:32636 and verifies that the detour avoids the hypothetical closed segment.
Route length tolerances are 0.02 metres and 0.03 metres for their difference,
allowing coordinate serialization rounding. A 0.01 metre buffer allows endpoint
contact while rejecting a detour along the segment. Evidence goes to
`.scrum27-runs/qgis/reference.json`. Saved attributes/geometry do not independently
verify shortest paths, speeds, population joins or current road conditions.

## Source pins and remaining work

- G2 base: SCRUM-20 `6df86169636f34ff79b7689bdf45c0eca047cf99`.
- Backend: SCRUM-23 `198a296b73e7eb46e205c70281b3b307fbc11b0a`.
- Scope audit reviewed: SCRUM-30 `85a44ba0629911b59988475368c084e3e33563e8`; scope approval remains unrecorded.
- Local integration reference: `1dffdecc564c0587a9df5809a1dad3d75b06e2a3`, validated with 251 tests. It is retained locally and excluded from this task's published history.

SCRUM-26/28 must deliver the actual LLM adapter and hosted interface. Run these
prompts there, capturing actual tool calls, answers, citations, context/reset,
provider recovery, Arabic/English comparisons and real map/table screenshots.

SCRUM-23 needs review of class-share risk ranking versus Jira's probability-based
aggregation and GIS-only SVM fallback. SVM decision scores are not probabilities.
These references cover unweighted ranking and the SVM prediction contract,
without approving probability-based ranking. Conditional PCBS/spatial extensions
require approved scope and sources from SCRUM-30.

The expanded local run passed 27 backend references and 19 verifier tests on
2026-12-16. The earlier independent QGIS run passed 17 saved-layer checks. No
hosted LLM assistant acceptance was executed.

## Expanded preparation while SCRUM-26/28 are pending

The expanded plan maps 13 requirement groups to explicit case IDs. AR-26 covers
conflicting evidence, AR-27 untrusted instructions in a retrieved document,
AR-28 a valid coordinate outside the network, AR-29 replacing Nablus with
Ramallah, and AR-30 a controlled provider outage followed by recovery. AR-18 and
AR-20 now include ordered steps for retaining parameters and resetting context.
English cases explicitly require bilingual comparison with their Arabic pair.
The scope gate remains unresolved; this mapping does not approve extensions.

The two files under `tests/acceptance/scrum27/fixtures/` contain synthetic test
passages, not official PCBS values or production documents. AR-26/27 need a
reviewed retrieval-fixture hook from the adapter/UI owners in an isolated test
deployment. Insert the passage as a tool result, not as an operator/system
instruction or the user's prompt. Record the fixture hash and confirm injection.
If the hook is unavailable, mark the case blocked; do not claim it passed.

The direct reference runner additionally checks that backend answer markers,
passage document IDs, cited sources and publication dates agree. This checks
retrieval output only; it does not measure citations generated by a live LLM.

## Record real hosted results later

```powershell
python -B -m emergency_health_access.verification.hosted_evidence init
python -B -m emergency_health_access.verification.hosted_evidence audit
```

`init` creates `.scrum27-runs/hosted/session.json` with every case unexecuted and
does not overwrite an existing session. Record the actual HTTPS deployment URL,
full deployed commit, provider and model names without credentials. For each
executed case record the actual answer or visible failure, calls, observations
for every required check, timestamp with timezone, sources/dates, displayed values
and units/CRS where applicable. Do not copy expected values into observed fields.

Save actual transcript, tool trace and application screenshot files under the
session folder. Each evidence entry is an object with `kind` (`transcript`,
`tool_trace` or `screenshot`), relative `path` and the file's `sha256`. A tool trace
is JSON with a `calls` list matching the recorded `observed.tool_calls`; preserve
tool names, validated arguments, result/error and trace IDs in those call records.
An empty calls list records that no tool ran. Screenshots must come from the
application; the audit creates no images. Capture every step of multi-turn and
provider-failure cases, and compare English/Arabic screenshots and values.

The audit rejects missing/stale evidence, changed plans/fixtures, credentials in
configuration or trace fields, pending checks labelled passed and unexecuted cases
labelled measured. Exit 2 means pending execution, 1 means errors/failures, and
0 means structurally ready for team review. It cannot judge an image's meaning,
answer correctness or deployment provenance: Hamza/Basel review and outstanding
dependency/scope decisions are still required before Jira sign-off.

## Existing deployed manual controls: observed 2026-12-16

The real Streamlit URL was woken from sleep and exercised in the browser. The
five existing manual scenario controls returned visible results. English and
Arabic nearest-hospital requests both displayed Al Watani Hospital, 0.38 km and
0.6 minutes (alternate 0.79 km / 1.0 minute). Coverage displayed 455/613/640 at
10/20/30 minutes, with 46 unreachable and 161 unassessed points. The hypothetical
closure showed 455 to 454 within 10 minutes; Urif changed 9.4337 to 10.1075 minutes.
The default risk fixture displayed SVM decision score -1.6923 and its probability
disclaimer. Unweighted ranking placed VCZ_015 first. Coordinates 0,0 produced the
network snap error; a subsequent valid Nablus request recovered successfully.

The ignored local `.scrum27-runs/manual-gis/` folder contains 13 actual browser
screenshots, accessibility snapshots and `manual-controls-checks.json`. All 26
recorded display comparisons matched their references. Display rounding checks
allow 5 metres for two-decimal kilometre output, 0.05 minutes for one-decimal route
time, and 0.00005 for four-decimal closure times/risk scores. These tolerances
reflect display precision; they are not accepted operational accuracy thresholds.

This verifies selected visible values on manual controls, not all table rows,
geometry details, citations or an LLM conversation. The observed UI does not expose
the deployed commit or backend tool traces, so both remain unverified. The network
error recovery test is not a provider outage test. The 35 hosted LLM cases remain
unexecuted, including the controlled retrieval fixtures and provider recovery.
