# West Bank Emergency Health Access

This research prototype combines a Streamlit dashboard with a GIS Assistant. It uses historical GIS layers and synthetic PCBS-compatible household data. Travel estimates, simulated closures and model predictions are research outputs.

## Run locally

Use Python 3.14 in an isolated environment. Install dependencies and launch the application from the repository root.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

- **Data Explorer** previews the packaged dataset or a synthetic CSV upload. Uploads stay in the current session and are used for preview only.
- **Training & Tuning** shows recorded cross-validation and permits experiments on the frozen training partition.
- **Results & Explainability** displays the published locked evaluation and its limits.
- **Registry & Prediction** loads five evaluated bundles and selects the SVM winner by default.
- **GIS Assistant** runs five scenarios. Its risk scenario defaults to the same SVM registry bundle as the prediction dashboard.

## Streamlit Community Cloud

[Open the deployed research demo](https://west-bank-emergency-health-access.streamlit.app/) · [SCRUM-18 release report](docs/handoffs/SCRUM-18.md)

Deploy `app.py` from `ML-Health-Access/West-Bank-Emergency-Health-Access`, branch `SCRUM-18-deploy-integrated-ml-gis-and-verify-predictions`. Set **Python 3.14** in Advanced settings. Keep `requirements.txt`, `packages.txt`, `artifacts` and the supplied data paths with the entrypoint. No app secrets are required for this research demo. [Streamlit deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

The [SCRUM-18 release handoff](docs/handoffs/SCRUM-18.md) contains the registry contract, tested cases, screenshots and deployment status.

## MCP and model runtime

The stdio MCP server uses the same GIS services and prediction registry. Run it from the repository root.

```powershell
$env:PYTHONPATH = 'src;.'
python -m emergency_health_access.runtime.mcp_server
```

The [runtime registry index](artifacts/evaluation/runtime_registry.json) identifies each versioned bundle and its load-test result. For a custom integration, initialize `RegistryPredictor` with `artifacts/models` and pass the selected model ID and a request matching [the prediction schema](schemas/prediction_request.schema.json). Keep each bundle's metadata and fitted pipeline together.

See [GIS sources and limitations](data/TEAM_DATA_NOTES.md), [MCP architecture](docs/architecture/MCP_GIS_Core.md), and [SCRUM-21 GIS verification](docs/handoffs/SCRUM-21.md).

## G2 network preparation and verification

The retained SCRUM-4/11/20 builders reproduce the reviewed network, population
handoff and saved coverage/closure layers. The application uses main's canonical
MCP tools and schemas; there is no second route-tool registry.

For offline preparation, figure rendering and G2 regression tests, install
`python -m pip install -r requirements-gis-tools.txt`. The deployment continues
to use `requirements.txt`; Shapely and Matplotlib are offline tools here.
See [G2 integration and verification](docs/g2-integration/README.md).
