#!/usr/bin/env python3
"""Download a complete ArcGIS REST feature layer as GeoJSON.

Uses only the Python standard library. The original layer metadata is saved
beside the GeoJSON so that fields, CRS, dates and source information remain
traceable.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path


USER_AGENT = "WestBankEmergencyAccessAcademicProject/1.0"


def get_json(url: str, params: dict[str, object] | None = None, retries: int = 4) -> dict:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                return json.load(response)
        except Exception as exc:  # network retries are intentionally broad
            last_error = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def chunks(values: list[int], size: int = 100):
    for start in range(0, len(values), size):
        yield values[start : start + size]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("layer_url", help="ArcGIS MapServer/FeatureServer layer URL")
    parser.add_argument("output", type=Path, help="Output GeoJSON path")
    parser.add_argument("--where", default="1=1")
    args = parser.parse_args()

    layer_url = args.layer_url.rstrip("/")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    metadata = get_json(layer_url, {"f": "pjson"})
    if "error" in metadata:
        raise RuntimeError(json.dumps(metadata["error"], ensure_ascii=False))
    metadata_path = args.output.with_suffix(".metadata.json")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    id_result = get_json(
        f"{layer_url}/query",
        {"f": "json", "where": args.where, "returnIdsOnly": "true"},
    )
    object_ids = sorted(id_result.get("objectIds") or [])
    features: list[dict] = []

    if object_ids:
        for batch in chunks(object_ids):
            payload = get_json(
                f"{layer_url}/query",
                {
                    "f": "geojson",
                    "objectIds": ",".join(map(str, batch)),
                    "outFields": "*",
                    "returnGeometry": "true",
                    "outSR": "4326",
                },
            )
            if "error" in payload:
                raise RuntimeError(json.dumps(payload["error"], ensure_ascii=False))
            features.extend(payload.get("features") or [])
    else:
        offset = 0
        page_size = min(int(metadata.get("maxRecordCount") or 1000), 1000)
        while True:
            payload = get_json(
                f"{layer_url}/query",
                {
                    "f": "geojson",
                    "where": args.where,
                    "outFields": "*",
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "resultOffset": offset,
                    "resultRecordCount": page_size,
                    "orderByFields": metadata.get("objectIdField") or "OBJECTID",
                },
            )
            page = payload.get("features") or []
            features.extend(page)
            if len(page) < page_size:
                break
            offset += len(page)

    collection = {
        "type": "FeatureCollection",
        "name": args.output.stem,
        "features": features,
        "source": layer_url,
        "downloaded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    args.output.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
    print(f"{args.output}: {len(features)} features")


if __name__ == "__main__":
    main()
