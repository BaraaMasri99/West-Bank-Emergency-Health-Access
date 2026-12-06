# Team data baseline

Source: West_Bank_Emergency_Access_Data_Package_Complete.zip, prepared 2026-11-27.
Drive: https://drive.google.com/file/d/1IF3__kXjYI8w9CzTdK3k1vXWw60KgTNe/view

- `raw/`: original source downloads; do not edit in place.
- `processed/`: supplied preprocessed spatial inputs, not team-approved final outputs.
- `synthetic/`: six virtual academic datasets; never represent them as official observations.
- `metadata/`: source catalog, checksums, field guide and limitations.
- `scenario_inputs/`: five scenario reference tables.
- `scripts/`: original data-package scripts, preserved with relative paths; Bash/GDAL may be needed. Do not run regeneration on the baseline without reviewing it.
- `catalogues/`: empty team deliverables for SCRUM-3; populate and validate in the task branch.

PCBS original household microdata is absent; only metadata and a synthetic fallback are included. SCRUM-6 owner must approve the training dataset. Road times are estimates; facility capability and closure status are not live verified. Academic prototype only.

Before pushing to the public GitHub repository, confirm redistribution permission and attribution requirements for each external source (PRCS, OCHA, GeoMOLG, OSM, PCBS/IHSN). Public access does not establish redistribution rights. If permission is unclear, keep the affected data outside Git and share through the authorized source.

All 68 entries in the original checksum inventory were verified against the downloaded archive. No source data was modified. The original package README and metadata are preserved.
