# West-Bank-Emergency-Health-Access
A GIS and machine learning tool for the West Bank that maps emergency facilities, estimates travel times and service coverage, simulates road closures, and predicts barriers to healthcare access.

## Shared data baseline

The supplied data package is preserved under `data/`, including its original relative paths. Read [data/README.md](data/README.md) and [data/TEAM_DATA_NOTES.md](data/TEAM_DATA_NOTES.md) before use. This is a scaffold, not a completed application.

## MCP GIS data server

Install dependencies with `python -m pip install -r requirements.txt`, then add this repository's `.vscode/mcp.json` to your VS Code workspace (or run `python -m emergency_health_access.runtime.mcp_server` from this project directory with `PYTHONPATH=src`). The server uses MCP stdio; its stdout is reserved for the protocol.

The server exposes a validated source catalogue and read-only search tools. It does not publish raw geometries or make operational routing or clinical decisions. Read [docs/architecture/MCP_GIS_Core.md](docs/architecture/MCP_GIS_Core.md) for the architecture, data cautions, and draft contracts.
