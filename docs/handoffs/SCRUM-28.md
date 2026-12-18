# SCRUM-28 · Ask GIS in Streamlit

[SCRUM-28 acceptance criteria](https://baraamasri99.atlassian.net/browse/SCRUM-28) · [Adapter contract](SCRUM-26.md) · [Hosted acceptance](https://baraamasri99.atlassian.net/browse/SCRUM-27)

## Interaction and result contract

Select **GIS** in the sidebar and submit an Arabic or English question in **Ask GIS**. Example questions include `Nearest hospital from Nablus`, `اعرض التغطية خلال ٢٠ دقيقة` and `غير الحد إلى ٣٠ دقيقة`. The versioned SCRUM-26 context stays in the Streamlit session. The context panel shows the health study area, place or coordinates, network measurement and threshold, reference period and source IDs. A map pick, a changed locality or coordinate control and a manual scenario participate in this context. **New GIS chat** clears the conversation, result and saved aggregate.

The UI renders the validated MCP response with the same route, coverage, closure, ranking and risk panels used by the manual flow. Coverage uses the exact returned rows and threshold. A risk prediction has a feature-contribution table when the explanation tool supplies one. Assistant citations display title, organization, data status, a date or unknown-date note, and links where available. OpenStreetMap attribution links to its copyright and licence information next to the map.

The form shows a loading indicator. Clarification may offer choices, and a submitted choice reuses the adapter's pending context. A reset, failed request or new explicit place clears the old scenario output. Provider failures and missing settings leave the manual scenario buttons available. Risk inputs use a synthetic demo record by default or synthetic JSON provided through the separate local input control. The adapter receives those records locally. Keep personal information out of the question field.

The current capabilities are the five emergency-health scenarios and source retrieval. Approved wider planning or statistical capabilities require usable SCRUM-30/31/32 handoffs and an updated SCRUM-26 contract before the UI can show them.

## Candidate deployment and SCRUM-27 handoff

[Hosted review app](https://5pyujnknjmas7zhmadpwkx.streamlit.app/) was verified on 16 December 2026 from implementation commit `25903c1`. The browser showed Ask GIS and the Arabic missing-provider status. The five manual controls returned the Nablus route, access-risk decision score, coverage count, hypothetical closure comparison and candidate ranking on that URL. A configured OpenRouter secret enabled the live verification below. The broader SCRUM-27 acceptance matrix remains tracked by its own ticket.

Use repository `ML-Health-Access/West-Bank-Emergency-Health-Access`, branch `SCRUM-28-ask-gis-streamlit`, entrypoint `app.py`, and the existing Python 3.14 deployment setup. Use a review deployment for SCRUM-27. Set `OPENROUTER_API_KEY` as a server-side Streamlit secret. Configure provider data collection according to the project decision and use synthetic demo inputs. A valid provider key is required to sign off the hosted LLM flow.

For hosted acceptance, start at a fresh session and run a route, then a coverage question followed by a threshold change. Compare the map, metrics, sources and context with the recorded tool outputs. Try closure, ranking, risk, a clarification with choices, no evidence, provider unavailability and a new chat. Repeat an equivalent request in both languages and include the deployed commit and URL in SCRUM-27 evidence.

## Hosted verification on 16 December 2026

Ask GIS selected all five scenario tools with a live OpenRouter model. The displayed outputs matched direct MCP results. All 14 citation entries matched the MCP title, organization, date or unknown-date label, data status, and primary URL.

| Scenario | Verified result | Source entries |
| --- | --- | --- |
| Route from Nablus, Arabic and English | Al Watani Hospital (`WB_FAC_01300`), 376.08 m and 0.632 estimated min. | 4. Includes explicit unknown dates for roads and facilities. |
| Historical access risk, Arabic | Synthetic profile class 0, SVM decision score −1.6923 and 15 feature contributions. | 2. Historical PCBS AHSS and 2017 population. |
| Coverage, Arabic | 613 of 850 within 20 min, 30 outside, 46 unreachable and 161 unassessed. A follow-up kept Nablus active and returned 640 within 30 min. The modelled 0.632 min goes from Nablus to the emergency centre. | 2. 2017 populations and boundaries. |
| Hypothetical closure, English | `VCL_0018` changes the 10-minute count from 455 to 454. The 20- and 30-minute counts stay 613 and 640. Urif changes from 9.4337 to 10.1075 estimated min. | 2. Dated OCHA/PRCS obstacles and roads. |
| Candidate ranking, English | At 30 min, `VCZ_015`, `VCZ_020`, and `VCZ_006` ranked first through third. Direct scores were 0.5937, 0.5000 and 0.4511. | 4. Planning, population, roads and synthetic-zone provenance. |

A model paraphrase initially reversed the coverage journey direction. The provider still chooses the tool. The adapter now phrases selected-community coverage from the tool result with an explicit community-to-centre direction. Arabic answers use right-to-left rendering with escaped text. All 220 regression tests passed, including the direction and Arabic layout checks.

Streamlit briefly logged import errors during the preview hot reload. A reboot of the review app restored the service. The broader acceptance matrix remains in SCRUM-27.

## Verification and changed files

The initial regression suite passed 219 tests. A real local browser check displayed the Arabic and English provider-not-configured states and verified that manual coverage still returned 455 communities within 10 minutes. Run the regression suite from the repository root.

```powershell
$env:PYTHONPATH = 'src;.'
$env:PYTHONUTF8 = '1'
python -B -m unittest discover -s tests -t .
```

- `src/emergency_health_access/ui/pages/ask_gis.py` adds the controls, context, status handling, citations and scenario payload mapping.
- `src/emergency_health_access/ui/pages/gis_assistant.py` connects the chat and manual workflows to the shared map and scenario panels.
- `src/emergency_health_access/assistant/adapter.py` carries source and measurement context into provider tool selection.
- `src/emergency_health_access/ui/pages/gis_results.py` renders either a plain risk prediction or a prediction with feature contributions.
- `tests/gis/test_ask_gis_page.py` drives Streamlit with scripted model replies and the real in-process MCP server. It checks the five scenarios, bilingual requests, follow-ups, map/source selection, reset, failure states and the fallback controls.
- `ml/SCRUM12/outputs/gaussian_nb_verified/` restores the exact SCRUM-19 artifacts from commit `dde39a3`. The recorded classifier and CV results are prerequisites of the existing regression suite.
