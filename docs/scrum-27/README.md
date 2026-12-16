# SCRUM-27 acceptance references

This task commit adds only verification code, query cases and instructions.
The integrated backend is an external dependency. Team notebooks, model bundles,
presentations and other tasks' deliverables are not copied into this commit.
Virtual environments, caches and generated evidence are ignored.

## Cases and acceptance status

[cases.json](../../tests/acceptance/scrum27/cases.json) contains 25 Arabic prompts
and five English comparisons covering routing, risk, coverage, hypothetical
closure, ranking, evidence and interaction failures. There are 25 executable
backend references and five assistant-only cases. Calls explicitly declare their
tool and arguments; they do not test an LLM's understanding or tool selection.
All 30 assistant cases remain unexecuted and assistant metrics remain null.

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

The retained local integration passed 25 backend references and 17 independent
QGIS checks on 2026-12-16. No hosted assistant acceptance was executed.
