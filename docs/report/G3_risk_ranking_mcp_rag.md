# Health-access risk, candidate-centre ranking, MCP server and document retrieval

*Draft report sections for package G3 (Basel). Figures were generated on 15 December 2026. Scenario 2 uses the Support Vector Machine (SVM) selected in the final evaluation.*

## 1. Scenario 2: predicting health-access difficulty

**Purpose.** Estimate whether a household is likely to report difficulty reaching health services, explain the estimate, and summarize estimates by community without exposing households.

**Inputs.** Fifteen household and access characteristics defined by the shared SCRUM-6 schema: locality type, the availability of five facility types, distance to the closest facility, transport mode, estimated travel time, closure exposure, household size, elderly and disabled members, health insurance and income band. Every request is validated against that schema before scoring. Values that break its rules, such as more elderly members than household members, are rejected with a coded error.

**Model.** The tool uses the SVM, which ranked first of the five models in the final evaluation (F1 0.778, ROC AUC 0.873 on 979 test records). Its F1 lead over XGBoost was only 0.005, and the bootstrap confidence interval for that difference includes zero, so the two are practically tied. The tool serves the saved pipeline through the team's shared prediction runtime. The pipeline contains its own preprocessing, so the tool and the dashboard score inputs identically. A runtime check compares the tool's scores with the runtime's and with the saved pipeline loaded directly. On four example households, the three SVM scores were identical (difference 0). All five evaluated models agreed within 1e-12, with the same predicted classes.

**Output.** The predicted class (reported or no reported access difficulty), the score, the decision threshold, the model identifier, its evaluation date, and the data status. The SVM returns a decision score, not a probability: scores at or above 0 mean predicted difficulty, and the tool leaves the probability empty. For example, a camp household travelling 22 minutes by taxi, with closure exposure, receives a score of 1.16 and is predicted to have access difficulty.

**Explanation.** For each input, the tool replaces the value with a typical value from the training data (the median or the most common value) and reports how much the score changes. This shows which inputs pushed this prediction up or down. In the example above, closure exposure adds 1.31 to the score and the 22-minute travel time (against a typical 9.2 minutes) adds 0.60. It is not a causal analysis: the changes describe associations learned from synthetic data, and they ignore interactions between inputs.

**Aggregation.** Predictions can be summarized by community or by governorate. No household is ever mapped, because the PCBS data has no household coordinates. A community appears on the map only at its centroid, and only when it has at least five scored records; smaller groups are suppressed. With the SVM, the summary is the share of records predicted to have difficulty; a mean probability is available only from models that produce probabilities.

**Limitations.**
- Earlier project analysis had already seen the test split, so the final metrics are not independent validation.
- The model was trained on synthetic, PCBS-compatible records, not on PCBS household microdata. Its outputs demonstrate the method and are not operational estimates.
- PCBS AHSS 2003 (field period November 2003 to January 2004) defines the variables. It is historical context, not a description of current access.
- Travel time is an estimate supplied by the caller, not a live measurement.

## 2. Scenario 5: ranking candidate emergency-centre zones

**Purpose.** Rank candidate zones for a new emergency centre by how much each would improve coverage, and explain every ranking.

**Inputs.** Coverage gaps from the network analysis (SCRUM-11): each community's modelled travel time to the nearest existing centre. Candidate zones: 50 synthetic pre-screening zones placed at community points, or zones supplied by the user. The road graph (SCRUM-4/10), 2017 census population, and GeoMOLG planning layers.

**Criteria and weights.**

| Criterion | Measure | Weight |
|---|---|---|
| Additional population covered | 2017 residents of communities newly brought within the time threshold | 0.40 |
| Travel-time reduction | Minutes saved by each improving community, multiplied by its population | 0.25 |
| Access risk | Share of records predicted to have access difficulty in each newly covered community, multiplied by its population (from Scenario 2) | 0.20 |
| Planning screen | 1.0 if suitable, 0.5 if caution | 0.15 |

Each criterion is divided by the best candidate's value, so it ranges from 0 to 1, and the score is the weighted sum. Without risk input, the risk weight is set to 0 and the other weights are rescaled to sum to 1 (0.50, 0.3125 and 0.1875). The share is used instead of a mean probability because the selected SVM does not produce probabilities. It describes the records supplied, not the whole community.

**Constraints.** A candidate is excluded if its nearest road node is more than 500 m away, if no assessed community can reach it on the network, or if it lies in a natural reserve or on excluded land cover (military camp, settlement, water, dump site, saline land). Area C, H2 and unclassified land are marked for caution.

**Results (30-minute threshold, no risk input).** Of the 50 zones, 36 were ranked: 26 suitable and 10 needing caution. The other 14 were excluded because their nearest road node was 506 to 2,723 m away.

| Rank | Zone | Score | Population newly covered | Resident-minutes saved | Area / screen |
|---|---|---|---|---|---|
| 1 | Umm ad Daraj (Hebron) | 0.594 | 1,464 | 0 | Area C / caution |
| 2 | As Samu' (Hebron) | 0.500 | 0 | 338,816 | Area A / suitable |
| 3 | Qaffin (Tulkarm) | 0.451 | 0 | 285,768 | Area B / suitable |
| 4 | Ya'bad (Jenin) | 0.447 | 0 | 281,293 | Area B / suitable |
| 5 | Surif (Hebron) | 0.424 | 0 | 255,848 | Area B / suitable |

Only five candidates bring any community within 30 minutes. Most coverage gaps are communities that cannot be reached on the road graph at all, rather than communities just beyond the threshold. Because each criterion is scaled to the best candidate, one newly covered community of 1,464 people outranks large time savings elsewhere. This weighting is a design choice for review, not a finding.

**Limitations.** The ranking is indicative. Candidates are not legally approved, available or construction-ready sites, and the planning screen is not a legal, land-ownership or permit determination. Travel times are modelled on the road graph with assumed speeds, not live travel times. Each candidate is assessed on its own; combinations of new centres are not evaluated.

## 3. MCP server

The MCP server exposes all GIS scenario tools to the assistant through one interface. Every tool:

- validates its inputs and returns either a success envelope or a structured error with a code, message, retry flag and trace ID;
- writes JSON log lines carrying the same trace ID, so a failed request can be traced;
- includes source, date, coordinate system (EPSG:4326 for outputs, EPSG:32636 for network distances), units and warnings in its results.

Five G3 tools are registered next to the routing and facility tools built by other team members: `predict_health_access_risk`, `explain_risk_prediction`, `aggregate_health_access_risk`, `rank_candidate_centers` and `retrieve_official_documents`.

**Verification.** 164 automated tests pass across the application. The SCRUM-23 integration tests call the tools through a live MCP client and cover:
- invalid inputs and parameters;
- missing, altered or version-mismatched models;
- candidates in restricted zones or unreachable on the road network;
- missing or corrupt GIS data;
- empty or conflicting retrieval evidence;
- chained requests, such as passing aggregated risk into the candidate ranking.

A further test scans every tool output for unsupported claims about live conditions, site approval or causes, and confirms that the required disclaimers are present.

## 4. Document retrieval (RAG)

**Sources.** The index holds 11 documents split into 73 passages: the PCBS AHSS 2003 study metadata, its variable list, and nine dated source-catalogue records. Synthetic datasets are never indexed. Official Ministry of Health documents can be added with a metadata file giving title, organization, publication date and URL; none are packaged yet because the download was unavailable.

**Retrieval.** Passages of 120 words, overlapping by 25 words, are ranked with BM25 keyword scoring.

**Grounded answers.** Answers are extractive: each sentence is copied from a retrieved passage and carries a numbered citation with title, organization and date. Each result has a status: supported, partial or insufficient evidence. When the evidence is insufficient, no answer is given. When an answer quotes documents with different dates, each sentence keeps its own citation and a warning asks the reader to check which source is current. The engine cannot judge whether two sources contradict each other. Retrieved evidence is always returned separately from computed GIS or model results.

## 5. Use of AI tools

Claude Code (Anthropic) assisted with implementation, testing and drafting under Basel's review.
