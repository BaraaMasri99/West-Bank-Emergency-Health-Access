# SCRUM-6 acceptance checklist
**Reviewer:** Ali · **Recipients:** Ali, Basel, Hamza · **Status:** Candidate

| Jira requirement | Evidence | Remaining gate |
|---|---|---|
| Compare PCBS survey versions and document access | `DATASET_DECISION.md`, 01 §1 | Verify any alternative AHSS release/access; reviewer accepts synthetic fallback |
| Define unit, binary target, approved features and dictionary | 01 §1, 02 §2, dictionary | Team approval |
| Remove IDs and leakage variables | Shared feature allowlist, 01 §8 | Verify on actual CSV |
| Publish EDA (class balance, missingness, duplicates, categories, distributions, charts and notes) | 01 §§2–10, `outputs/eda/` | Run and review actual outputs |
| Shared imputation, encoding, scaling | Module, 02 §4 | Verify transformed columns and dependency versions |
| 70/30 stratified split, seed 42 | 02 §§3, 6 | Run, freeze and distribute identical manifest and checksum |
| Train-only preprocessing | Module, 02 §4, README | Teammates fit fresh pipelines in each CV fold |
| Prediction input and validation schema | JSON Schema, module, 02 §5, tests | Integration review |
| Handoff to Ali, Basel and Hamza | README, outputs | Share files and get acknowledgement |
| Ali's review | Jira | Obtain approval |

- [ ] Original CSV SHA-256 and row counts confirmed.
- [ ] EDA and preprocessing notebooks executed and saved with actual results.
- [ ] Manifest covers every retained ID exactly once; no cross-split overlap.
- [ ] Feature schema and software versions accepted by team.
- [ ] Generated artifacts shared; reviewers aware of synthetic labels and historical test exposure.
- [ ] Ali approves; update Jira only after completion.

Ticket: https://baraamasri99.atlassian.net/browse/SCRUM-6
