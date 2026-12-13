# SCRUM-6 acceptance checklist
**Reviewer:** Ali · **Recipients:** Ali, Basel, Hamza · **Status:** Candidate

| Jira requirement | Evidence | Remaining gate |
|---|---|---|
| Compare PCBS survey versions and document access | `DATASET_DECISION.md`, 01 §1 | Verify any alternative AHSS release/access; reviewer accepts synthetic fallback |
| Define unit, binary target, approved features and dictionary | 01 §1, 02 §2, dictionary | Team approval |
| Remove IDs and leakage variables | Shared feature allowlist, 01 §8 | Team review on actual CSV |
| Publish EDA (class balance, missingness, duplicates, categories, distributions, charts and notes) | Executed 01 §§2–10, `outputs/eda/` | Team review of results |
| Shared imputation, encoding, scaling | Module, executed 02 §4, `outputs/transformed_features.csv` | Team review of feature contract and dependency versions |
| Stratified 70/15/15 train/validation/test split, seed 42 | Executed 02 §§3, 6, `outputs/split_manifest.csv`, `outputs/handoff_metadata.json` | Distribute manifest and checksum; confirm this split with the team because the original ticket specified 70/30 |
| Train-only preprocessing | Module, 02 §4, README | Teammates fit fresh pipelines in each CV fold |
| Prediction input and validation schema | JSON Schema, module, 02 §5, tests | Integration review |
| Handoff to Ali, Basel and Hamza | README, outputs | Share files and get acknowledgement |
| Ali's review | Jira | Obtain approval |

- [x] Original CSV SHA-256 and row counts confirmed.
- [x] EDA and preprocessing notebooks executed and saved with actual results.
- [x] Manifest covers every retained ID exactly once; no cross-split overlap.
- [ ] Feature schema and software versions accepted by team.
- [ ] Generated artifacts shared; reviewers aware of synthetic labels and historical test exposure.
- [ ] Ali approves; update Jira only after completion.

Ticket: https://baraamasri99.atlassian.net/browse/SCRUM-6
