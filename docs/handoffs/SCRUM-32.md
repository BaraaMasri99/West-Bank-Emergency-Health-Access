# SCRUM-32 · Scope decision: no extension needed

Recorded 2026-12-17 by Basel. Baseline: `origin/main` at `0e9f323`.

## Decision

On 2026-12-17 the instructor confirmed that the five emergency-health scenarios are the full GIS scope. The wider municipal-planning examples in the two project-brief files are **approved out of scope**. That covers the SCRUM-32 rows of the [SCRUM-30 matrix](https://github.com/ML-Health-Access/West-Bank-Emergency-Health-Access/blob/85a44ba0629911b59988475368c084e3e33563e8/docs/handoffs/SCRUM-30.md):

| Excluded | What it asked for |
| --- | --- |
| A18, A19, A-R06 | Answers grounded in a pilot master plan, with citations |
| A21–A26, A-R05, A-D02 | PCBS indicator lookups (projections, growth, age and housing shares, schools per resident, enrolment) and their import and crosswalk |
| B01–B06 | Combined planning questions that need these statistics and plan citations |

The same decision settles D01 in SCRUM-30, and it closes the planning work in SCRUM-31 as well.

## What this means for SCRUM-32

- No new tool, data import or document index was added. `mcp_sources.json`, the MCP server and the RAG engine are unchanged.
- The existing G3 tools stay the delivered scope: `predict_health_access_risk`, `explain_risk_prediction`, `aggregate_health_access_risk`, `rank_candidate_centers` and `retrieve_official_documents`. Ask GIS (SCRUM-26) uses them already.
- Aggregate statistics remain separate from household-level prediction inputs, as the ticket requires, because no statistic tool was added.

## Evidence for the five scenarios

Run on `0e9f323` on 2026-12-17 (Python 3.14, Windows):

| Check | Result |
| --- | --- |
| Catalogue, MCP contracts, five-scenario integration, RAG engine and Ask GIS adapter (`tests.registry.test_gis_catalog`, `tests.runtime.test_mcp_contracts`, `tests.gis.test_five_scenario_integration`, `tests.rag.test_rag_engine`, `tests.assistant.test_adapter`) | 69 tests, all passed |
| Full suite (`python -m unittest discover -s tests -t .`) | 215 tests, 2 errors, both in `tests/ml/test_scrum19.py`, which needs SCRUM-19 output files that are missing from the repo. Unrelated to GIS |

Scenario evidence: [SCRUM-10](SCRUM-10.md) (routing), [SCRUM-21](SCRUM-21.md) and [Scenario 3](SCRUM-21-Scenario-3.md) (risk, coverage, closure), [SCRUM-16](SCRUM-16.md) and [SCRUM-23](SCRUM-23.md) (risk, ranking, MCP, RAG), [SCRUM-26](SCRUM-26.md) (Ask GIS).

## For reference: PCBS source check (2026-12-16)

Done before the decision, in case the scope changes. Nothing was imported.

- **Sources exist for Ramallah & Al-Bireh:**
  - [Projections 2017–2026](https://microdata.pcbs.gov.ps/statisticsIndicatorsTables.aspx?lang=en&table_id=701): 80 localities with codes.
  - [2017 census summary](https://www.pcbs.gov.ps/Downloads/book2415.pdf), Table 2 (age) and Table 20 (housing type): by locality name, no codes.
  - [Basic-stage enrolment](https://www.pcbs.gov.ps/Portals/_Rainbow/Documents/Basic_Students_en.html): governorate only. 78,357 students in 2024/25.
- **Checks:** all 243 age rows and 81 housing rows add up to their published totals. 77 of the 80 projection codes match our `community_id`. 301471 Beit Reema, 301472 Deir Ghassana and 301636 Ad Doha did not match.
- **Pitfalls found:**
  - There are three different 2017 governorate totals: 322,193 people counted, 328,861 after the undercount estimate, and 326,008 in the projections.
  - Every locality's projected 2020–2026 growth is between 12.67% and 12.90%, so ranking by percentage is not meaningful. Rank by number of people instead.
- **Reuse:** the PCBS website states CC BY 4.0.
