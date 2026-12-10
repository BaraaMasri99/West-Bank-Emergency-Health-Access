# Dataset selection and provenance

## Candidate comparison (catalog metadata)
| PCBS study | Version identifier | Relevance | Decision |
|---|---|---|---|
| Access to Health Services Survey 2003 (fieldwork 2003–04) | PSE-PCBS-AHSS-2003-V1.0 | Household access and service availability | Selected as metadata reference |
| Expenditure on Health Survey 2004 | PSE-PCBS-EHS-2004-V1.0 | Household expenditure, utilization and insurance | Supplementary context; different primary outcome |
| Health Care Providers and Beneficiaries 2005 | PSE-PCBS-HPBS-2005-V1.0 | Provider/patient services and expenditure | Supplementary context; different focus |

These are distinct surveys, not successive releases of AHSS. No other AHSS release was verified; catalog comparison does not establish microdata access. Sources: [AHSS English](https://microdata.pcbs.gov.ps/PCBS-Metadata-en-v5.2/index.php/catalog/466/study-description), [AHSS Arabic](https://microdata.pcbs.gov.ps/PCBS-Metadata-ar-v5.2/index.php/catalog/424/study-description), [IHSN](https://catalog.ihsn.org/catalog/9816), [EHS](https://microdata.pcbs.gov.ps/PCBS-Metadata-en-v5.2/index.php/catalog/472/study-description), [HPBS](https://microdata.pcbs.gov.ps/PCBS-Metadata-en-v5.2/index.php/catalog/467). Reviewed 2026-12-10.

## Access and selected data
Project README and generation code supplied by Baraa report original AHSS microdata unavailable through the public endpoint; metadata and variable labels only were used. No direct microdata download was verified for this handoff. Selected fallback: `Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv`, 3,278 generated records, seed 42. All rows synthetic; not PCBS observations. Unit: synthetic household. Target: simulated binary healthcare access difficulty (1=difficulty, 0=no difficulty).

## Target generation and leakage
The generator assigns an assumed weighted score and applies sigmoid, then samples a Bernoulli label. Time contribution caps at 90 minutes. Distance, closures, transport, household vulnerability, insurance, income and selected facility flags enter the formula. Coefficients are assumptions, not estimates from PCBS. No direct target leakage was identified in the proposed inputs if available before prediction; a model learns synthetic rules. Never feed the target, household ID, provenance or generation seed into the model. The derived facility count duplicates information from five flags; retained for compatibility with previous experiments, review separately before changing the contract. Locality indirectly influences generation. Time/distance must correspond to the same facility and scenario; live data not verified.

## Quality decisions
Historical audit: 3,278 raw rows; 14 elderly-count violations and 2 disability-count violations; 16 rows removed, 3,262 retained. Counts independently generated without household size bounds. Keep plausible right-tail distances and times (IQR flags are not errors). Historical flags: 224 distance, 281 time; all time >53 minutes labeled positive in the historical data. No missing values reported. Duplicate counts to be regenerated. No empirical population inference or operational use. Candidate approval pending reviewer and source checksum verification.
