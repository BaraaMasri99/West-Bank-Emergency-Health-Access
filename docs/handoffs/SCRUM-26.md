# SCRUM-26: Ask GIS language-model adapter

[SCRUM-26 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-26) · Owner: Basel · For: Hamza (SCRUM-28) and Mohammad (SCRUM-27)

`AskGIS.ask()` takes an Arabic or English question, lets a language model choose one read-only GIS tool, checks the request locally, runs the tool through the existing MCP server and returns one structured result.

## Status

| Acceptance criterion | Status |
|---|---|
| Adapter tests: five scenarios, Arabic and English, invalid calls, ambiguous input, timeout | Done with scripted model replies and the real MCP tools |
| Multi-turn tests: keep place, change place, reset, unsupported threshold or method | Done |
| Safe structured failures; no credentials or household inputs in model payloads | Done. See the limit on free text below |
| Real provider smoke test | Done on 16 December 2026: 4 of 4 questions passed, including an Arabic follow-up and a clarification with no GIS calls. Evidence: `artifacts/evaluation/ask_gis_smoke.json` |
| Context and result contract agreed with SCRUM-28 | Done. Defined in `schemas/assistant_result.schema.json`. Hamza's SCRUM-28 page (`ui/pages/ask_gis.py` on branch `SCRUM-28-ask-gis-streamlit`) is built on `AskGIS`, `new_context` and `context_with_place`, and links this file as its adapter contract |
| Final acceptance | Done. No extension needed: on 17 December 2026 the instructor confirmed the five scenarios are the full scope, so SCRUM-31 and SCRUM-32 add nothing here. See [SCRUM-32](SCRUM-32.md) |

## Provider

OpenRouter, free models only. The client refuses any model ID that does not end in `:free` (or `openrouter/free`), so a fallback cannot create a charge. Checked on 16 December 2026:

| Order | Model | Served by | Uptime over the last day |
|---|---|---|---|
| 1 | `z-ai/glm-5.3:free` | Decart; on OpenRouter's zero-data-retention list | 97% (70% in the last 30 minutes) |
| 2 | `google/gemma-4-31b-it:free` | Google AI Studio | 100% |
| 3 | `nvidia/nemotron-3.5-super-vl:free` | Nvidia | 99% |

OpenRouter tries the next model if one fails. In the smoke test, Nemotron (third) answered most questions, so do not assume the zero-retention model is the one in use. `provider.model` in each result names the model that chose the tool. Arabic has only been tested on three real questions; the wording was understandable but sometimes mixed in an English word.

**Limits.** 20 requests a minute and 50 a day for the whole account, or 1,000 a day once the account has bought 10 credits ([OpenRouter limits](https://openrouter.ai/docs/api/reference/limits)). A question uses at most two requests, so 50 a day is about 25 questions. Mohammad's 35 cases will not fit in one day unless `explain=False` is used, which needs one request per question.

**Privacy.** Models 2 and 3 are not on the zero-retention list, so treat question text sent to them as if it may be stored or used for training. Set `ASK_GIS_DATA_COLLECTION` to `deny` to exclude providers that collect data. That may leave only model 1.

## Settings

Create a key at [openrouter.ai/keys](https://openrouter.ai/keys). Locally, put it in `.streamlit/secrets.toml`, which Git ignores. On Streamlit Cloud, use the app's Secrets setting. Environment variables with the same names take priority.

```toml
OPENROUTER_API_KEY = "..."
```

| Optional setting | Default |
|---|---|
| `ASK_GIS_MODELS` (comma-separated, in order) | The three models above |
| `ASK_GIS_TIMEOUT_SECONDS` (per request) | 45 |
| `ASK_GIS_MAX_TOKENS` | 4000 |
| `ASK_GIS_DATA_COLLECTION` (`allow` or `deny`) | `allow` |

`httpx2` is now pinned in `requirements.txt`. It was already installed as a dependency of `mcp`.

## Use from Streamlit

```python
from emergency_health_access.assistant import (
    AskGIS, OpenRouterProvider, ProviderConfig, context_with_place, new_context)

gis = AskGIS(root, OpenRouterProvider(ProviderConfig.load(st.secrets)))
result = gis.ask(question, st.session_state.get("gis_context"),
                 risk_input=record_or_list, community_risk=risk_by_community)
st.session_state["gis_context"] = result["context"]
```

`ProviderConfig.load` raises `ProviderError` with code `PROVIDER_NOT_CONFIGURED` when there is no key. Catch it, show a status and keep the scenario buttons.

- **Always** show `answer`, `labels`, `warnings` and `citations`. A citation `date` of `null` must be shown as unknown.
- **`status`:** on `answered`, replace the old map and table with `result`. On `clarification`, show `clarification.options` if there are any; the user's reply goes through `ask()` with the returned context. On `reset`, clear the page. On `unsupported`, `no_result` or `error`, clear the old scenario output. The context still holds the last valid place.
- **Map or manual selection:** call `context_with_place(context, place)`. For a new chat, use `new_context()`.
- **`result.data`** is the unmodified MCP output. `get_coverage_baseline` returns display rows, not the `load_coverage` structure that `coverage_panel` takes today. `risk_panel` needs `explanation`, which only `explain_risk_prediction` returns.

## Tools the model can choose

`nearest_facility`, `calculate_emergency_route`, `calculate_alternative_route`, `get_coverage_baseline`, `get_road_closure_comparison`, `rank_candidate_centers`, `predict_health_access_risk`, `explain_risk_prediction`, `aggregate_health_access_risk`, `retrieve_official_documents`, `get_gis_source`. It can also ask a clarification or reset the chat. Names match the MCP tools, but the arguments are narrower: the model passes a place name, not an origin, and never household values. The adapter looks up sources itself and checks place and facility names against the local catalogues. No SCRUM-31 or SCRUM-32 capability is included.

## Checks made outside the model

- A place, coordinate, threshold or ID must come from the question, the active context or an offered option. Otherwise the user is asked.
- Thresholds other than 10, 20 and 30 minutes are refused, never converted. Walking, straight-line and distance limits are refused.
- Model wording is used only if it passes these checks. Otherwise fixed wording is used (`answer_source: "local"`):
  - Every number, ID and citation marker appears in the tool result.
  - No sentence claims live or current conditions without negating them. For example, "all roads are open now" or "كل الطرق مفتوحة الآن" is rejected, but "not live" is allowed. Added after SCRUM-27 AR-27.
  - If passages make the same statement with different numbers, the answer must say the sources disagree and cite every passage involved. Otherwise the fixed wording quotes all sides, and a warning is added. Added after SCRUM-27 AR-26.

  These are pattern checks, not a full reading of meaning. A conflict worded differently in each source is not detected.

  Since SCRUM-28, answers from `retrieve_official_documents` are never worded by the model: the passages are quoted locally, and the answer opens by saying the sources disagree when a conflict is detected. The checks above still apply to model wording for the other tools.
- The wording request has no tools, so instructions inside a retrieved document cannot run one.
- Risk inputs and risk results are never sent. Questions that appear to contain household details or an ID number are stopped before sending. This is a pattern check and can miss cases, so **the page should tell users not to type personal details**.

## Notes for verification (SCRUM-27)

- `tool_calls` lists each call with its `purpose` (`scenario` or `citation`), arguments and trace ID. Trace IDs restart for each question, so use `request_id` with them.
- For the AR-26 and AR-27 fixtures, pass a fixture server: `AskGIS(root, provider, server=fixture_server)`.
- AR-13 is stopped before any request, because the question contains household details.

- If a place or facility name is shared or unknown, the adapter asks the user, offers the matches and makes zero GIS tool calls.

## Tests

```powershell
$env:PYTHONPATH = "src;."; $env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests/assistant -t .
.\.venv\Scripts\python.exe -m emergency_health_access.assistant.smoke --output artifacts/evaluation/ask_gis_smoke.json
```
