"""Build the SCRUM-3 facility and locality catalogues from supplied data.

The builder reads the preserved processed GeoJSON files and writes new CSV
deliverables. It never edits the source data and uses only Python's standard
library so the catalogue can be reproduced without installing dependencies.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


CRS = "EPSG:4326"
PACKAGE_PREPARED_DATE = "2026-11-27"
UNKNOWN = "unknown"

FACILITY_CLASS_BY_SOURCE_TYPE = {
    "hospital": "hospital",
    "PRCS Hospital": "hospital",
    "clinic": "clinic",
    "Clinic | عيادة": "clinic",
    "Combined Clinic | عيادة مشتركة": "clinic",
    "Mobile Clinic | عيادة متنقلة": "clinic",
    "Emergency Center | مركز طوارئ": "emergency_center",
    "emergency_access": "emergency_center",
    "PRCS EMS Center": "ambulance_center",
}

FACILITY_FIELDS = (
    "facility_id",
    "facility_name",
    "facility_class",
    "source_facility_type",
    "longitude",
    "latitude",
    "crs",
    "emergency_capability_indicated",
    "emergency_capability_verification",
    "verification_status",
    "source_dataset",
    "source_date",
    "package_prepared_date",
    "is_synthetic",
)

LOCALITY_FIELDS = (
    "place_id",
    "place_id_status",
    "source_place_id",
    "community_name_en",
    "community_name_ar",
    "governorate",
    "locality_type",
    "oslo_classification",
    "population_2017",
    "population_2017_source_value",
    "population_source",
    "longitude",
    "latitude",
    "crs",
    "verification_status",
    "source_dataset",
    "source_date",
    "reference_year",
    "package_prepared_date",
    "is_synthetic",
)

SPATIAL_LAYER_FIELDS = (
    "layer_id",
    "layer_name",
    "source_family",
    "provider",
    "coverage",
    "geometry_type",
    "geometry_validation_method",
    "invalid_geometry_count",
    "feature_count",
    "attribute_count",
    "available_attributes",
    "source_service_crs",
    "local_file_crs",
    "access_service_type",
    "access_service_url",
    "supported_query_formats",
    "capabilities",
    "estimated_source_date",
    "date_status",
    "reference_year",
    "raw_local_file",
    "metadata_local_file",
    "project_ready_file",
    "data_status",
    "intended_use",
    "limitations",
    "verification_status",
    "is_synthetic",
)

SPATIAL_LAYER_SPECS = (
    {
        "layer_id": "WB_LAYER_GEOMOLG_COMMUNITY_UMP",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "Palestine attribute table",
        "analysis_file": "data/raw/geomolg/GeoMOLG_Community_UMP_Attribute_Table_No_Geometry.geojson",
        "metadata_file": "data/raw/geomolg/GeoMOLG_Community_UMP_Attribute_Table_No_Geometry.metadata.json",
        "project_ready_file": "not_spatially_used",
        "access_service_type": "ArcGIS REST MapServer table",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/Communities_06/MapServer/3",
        "reference_year": UNKNOWN,
        "data_status": "real_attribute_table",
        "intended_use": "Reference for community urban master plans and approval status",
        "limitations": "No geometry; excluded from spatial analysis and site screening",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_COMMUNITIES_2017",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "Palestine; project use must filter to West Bank",
        "analysis_file": "data/raw/geomolg/Palestine_Communities_and_Population_2017_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/Palestine_Communities_and_Population_2017_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/common/West_Bank_Community_Points_and_Population_2017.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/Communities_06/MapServer/1",
        "reference_year": "2017",
        "data_status": "real",
        "intended_use": "Community lookup, population context and place evidence",
        "limitations": "Raw layer covers Palestine; population reference year is 2017",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_CENSUS_BOUNDARIES_2017",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "Palestine; processed to West Bank",
        "analysis_file": "data/raw/geomolg/Palestine_Community_Census_Boundaries_2017_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/Palestine_Community_Census_Boundaries_2017_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/common/West_Bank_Community_Census_Boundaries_2017.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/Boundaries_03/MapServer/4",
        "reference_year": "2017",
        "invalid_geometry_count": 2,
        "data_status": "real",
        "intended_use": "Mapping, community joins and service-coverage aggregation",
        "limitations": "Raw layer also contains Gaza; use the explicit West Bank processed subset. OGR found self-intersections in source OBJECTID 457 and 467; repair topology before polygon analysis",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_AREAS_ABC",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Areas_A_B_C_Current_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Areas_A_B_C_Current_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/ABC_Areas_JurisdictionBorders_07/MapServer/0",
        "reference_year": UNKNOWN,
        "data_status": "real",
        "intended_use": "Jurisdiction and candidate-site screening",
        "limitations": "Legal interpretation and current status require confirmation by the competent planning authority",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_OSM_HEALTH_FACILITIES",
        "source_family": "GeoMOLG/OSM-derived",
        "provider": "GeoMOLG; source labelled OpenStreetMap",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Health_and_Emergency_Facilities_OSM_Source_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Health_and_Emergency_Facilities_OSM_Source_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/common/West_Bank_Health_Facilities_Master.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/Facilities_OMS_02/MapServer/0",
        "reference_year": UNKNOWN,
        "data_status": "real_open_map_records",
        "intended_use": "Facility discovery and cross-source evidence",
        "limitations": "Open-map classification and emergency capability require verification; direct OSM snapshot timestamp is unavailable",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_LAND_COVER",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Land_Cover_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Land_Cover_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/MiscellaneousLayers_02/MapServer/1",
        "reference_year": UNKNOWN,
        "invalid_geometry_count": 5,
        "data_status": "real",
        "intended_use": "Land-cover constraints and candidate-site screening",
        "limitations": "Official layer vintage is not exposed in the supplied metadata. OGR found ring self-intersections in source OBJECTID 1706, 1992, 2521, 3058 and 3296; repair topology before polygon analysis",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_NATURAL_RESERVES_PROPOSED",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Natural_Reserves_Proposed_Amendments_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Natural_Reserves_Proposed_Amendments_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/NaturalReserves_Amendments/MapServer/0",
        "reference_year": UNKNOWN,
        "data_status": "real",
        "intended_use": "Environmental exclusion and candidate-site screening",
        "limitations": "Proposed amendments are not approved reserve boundaries; only three features were returned",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_NATURAL_RESERVES_APPROVED",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Natural_Reserves_Approved_Amendments_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Natural_Reserves_Approved_Amendments_GeoMOLG.metadata.json",
        "project_ready_file": "not_in_combined_output_because_source_returned_zero_features",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/NaturalReserves_Amendments/MapServer/1",
        "reference_year": UNKNOWN,
        "data_status": "real_service_empty_download",
        "intended_use": "Potential environmental exclusion reference",
        "limitations": "The service metadata exists but the supplied download returned zero features",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_PROPOSED_PUBLIC_FACILITIES",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Proposed_Public_Facilities_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Proposed_Public_Facilities_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/SpatialDevlopmentGuidingPlans_02/MapServer/0",
        "reference_year": UNKNOWN,
        "data_status": "real_proposal_records",
        "intended_use": "Candidate-site screening and planning context",
        "limitations": "Proposed facilities are planning records, not approved or operational facilities",
    },
    {
        "layer_id": "WB_LAYER_GEOMOLG_SPATIAL_DEVELOPMENT_PLANS",
        "source_family": "GeoMOLG",
        "provider": "GeoMOLG",
        "coverage": "West Bank",
        "analysis_file": "data/raw/geomolg/West_Bank_Spatial_Development_Guiding_Plan_Boundaries_GeoMOLG.geojson",
        "metadata_file": "data/raw/geomolg/West_Bank_Spatial_Development_Guiding_Plan_Boundaries_GeoMOLG.metadata.json",
        "project_ready_file": "data/processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson",
        "access_service_type": "ArcGIS REST MapServer layer",
        "access_service_url": "https://orthophotos.geomolg.ps/adaptor/rest/services/SpatialDevlopmentGuidingPlans_02/MapServer/3",
        "reference_year": UNKNOWN,
        "data_status": "real",
        "intended_use": "Spatial-planning context and candidate-site screening",
        "limitations": "Only ten plan-boundary features are present in the supplied download",
    },
    {
        "layer_id": "WB_LAYER_OSM_DERIVED_ROADS_PRCS",
        "source_family": "OSM-derived",
        "provider": "PRCS GIS / OpenStreetMap-derived",
        "coverage": "West Bank subset",
        "analysis_file": "data/processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson",
        "raw_local_file": "data/raw/prcs/Palestine_Road_Network_PRCS_GIS.geojson",
        "metadata_file": UNKNOWN,
        "project_ready_file": "data/processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson",
        "access_service_type": "PRCS GIS portal; local OSM-derived extract",
        "access_service_url": "https://gis.palestinercs.org/",
        "reference_year": UNKNOWN,
        "data_status": "real_osm_derived",
        "intended_use": "Routing graph, accessibility and service-area analysis",
        "limitations": "Not live traffic data; the direct OSM snapshot timestamp and exact PRCS layer endpoint are not exposed",
    },
)


def _load_feature_collection(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("type") != "FeatureCollection":
        raise ValueError(f"Expected a GeoJSON FeatureCollection: {path}")
    features = data.get("features")
    if not isinstance(features, list):
        raise ValueError(f"GeoJSON features must be a list: {path}")
    return features


def _point_coordinates(feature: dict[str, Any], record_id: str) -> tuple[float, float]:
    geometry = feature.get("geometry") or {}
    if geometry.get("type") != "Point":
        raise ValueError(f"{record_id}: expected Point geometry")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError(f"{record_id}: missing point coordinates")
    longitude, latitude = coordinates[0], coordinates[1]
    if not isinstance(longitude, (int, float)) or not isinstance(latitude, (int, float)):
        raise ValueError(f"{record_id}: coordinates must be numeric")
    if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
        raise ValueError(f"{record_id}: coordinates are outside WGS84 bounds")
    return float(longitude), float(latitude)


def _required_text(properties: dict[str, Any], field: str, record_id: str) -> str:
    value = properties.get(field)
    if value is None or not str(value).strip():
        raise ValueError(f"{record_id}: missing required field {field}")
    return str(value).strip()


def _csv_boolean(value: Any) -> str:
    return "true" if value is True else "false"


def _normalise_population(value: Any) -> tuple[str, str]:
    """Return a typed population value while preserving the exact source value.

    Eight supplied Jerusalem records contain relationship notes such as
    ``with At Tur`` instead of a population. Those notes are evidence, but they
    are not numbers. The catalogue therefore publishes ``unknown`` for the
    typed value and retains the original text in a separate provenance field.
    """

    source_value = str(value if value is not None else UNKNOWN).strip() or UNKNOWN
    if source_value in {"NA", UNKNOWN}:
        return source_value, source_value
    try:
        number = float(source_value)
    except ValueError:
        return UNKNOWN, source_value
    if number < 0:
        return UNKNOWN, source_value
    return source_value, source_value


def _stable_place_id(
    source_place_id: str,
    name_en: str,
    governorate: str,
    longitude: float,
    latitude: float,
) -> str:
    """Create an order-independent ID while preserving the supplied source ID."""

    safe_source_id = re.sub(r"[^A-Za-z0-9]+", "_", source_place_id).strip("_") or "UNKNOWN"
    identity = "|".join(
        (
            source_place_id,
            name_en.casefold(),
            governorate.casefold(),
            f"{longitude:.7f}",
            f"{latitude:.7f}",
        )
    )
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:10].upper()
    return f"WB_PLACE_PRCS_{safe_source_id}_{digest}"


def build_facility_rows(source_path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for feature in _load_feature_collection(source_path):
        properties = feature.get("properties") or {}
        facility_id = _required_text(properties, "facility_id", "facility record")
        source_type = _required_text(properties, "facility_type", facility_id)
        facility_class = FACILITY_CLASS_BY_SOURCE_TYPE.get(source_type)
        if facility_class is None:
            continue

        longitude, latitude = _point_coordinates(feature, facility_id)
        emergency_indicated = properties.get("emergency_capability_indicated") is True
        rows.append(
            {
                "facility_id": facility_id,
                "facility_name": _required_text(properties, "facility_name", facility_id),
                "facility_class": facility_class,
                "source_facility_type": source_type,
                "longitude": f"{longitude:.8f}",
                "latitude": f"{latitude:.8f}",
                "crs": CRS,
                "emergency_capability_indicated": _csv_boolean(emergency_indicated),
                "emergency_capability_verification": (
                    "indicated_not_operationally_verified"
                    if emergency_indicated
                    else "not_indicated_not_operationally_verified"
                ),
                "verification_status": _required_text(
                    properties, "verification_status", facility_id
                ),
                "source_dataset": _required_text(properties, "source_dataset", facility_id),
                "source_date": UNKNOWN,
                "package_prepared_date": PACKAGE_PREPARED_DATE,
                "is_synthetic": _csv_boolean(properties.get("is_synthetic")),
            }
        )

    rows.sort(key=lambda row: row["facility_id"])
    _assert_unique(rows, "facility_id")
    return rows


def build_locality_rows(source_path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for feature in _load_feature_collection(source_path):
        properties = feature.get("properties") or {}
        source_place_id = _required_text(properties, "community_id", "community record")
        name_en = _required_text(properties, "community_name_en", source_place_id)
        governorate = _required_text(properties, "governorate", source_place_id)
        longitude, latitude = _point_coordinates(feature, source_place_id)
        place_id = _stable_place_id(
            source_place_id, name_en, governorate, longitude, latitude
        )
        population_2017, population_source_value = _normalise_population(
            properties.get("population_2017", UNKNOWN)
        )
        rows.append(
            {
                "place_id": place_id,
                "place_id_status": "proposed_pending_mohammad_basel_review",
                "source_place_id": source_place_id,
                "community_name_en": name_en,
                "community_name_ar": str(properties.get("community_name_ar") or UNKNOWN).strip(),
                "governorate": governorate,
                "locality_type": str(properties.get("locality_type") or UNKNOWN).strip(),
                "oslo_classification": str(
                    properties.get("oslo_classification") or UNKNOWN
                ).strip(),
                "population_2017": population_2017,
                "population_2017_source_value": population_source_value,
                "population_source": str(
                    properties.get("population_source") or UNKNOWN
                ).strip(),
                "longitude": f"{longitude:.8f}",
                "latitude": f"{latitude:.8f}",
                "crs": CRS,
                "verification_status": "source_record_not_currently_reverified",
                "source_dataset": _required_text(properties, "source_dataset", source_place_id),
                "source_date": UNKNOWN,
                "reference_year": "2017",
                "package_prepared_date": PACKAGE_PREPARED_DATE,
                "is_synthetic": _csv_boolean(properties.get("is_synthetic")),
            }
        )

    rows.sort(key=lambda row: row["place_id"])
    _assert_unique(rows, "place_id")
    return rows


def _geojson_layer_summary(path: Path) -> tuple[int, list[str], list[str]]:
    features = _load_feature_collection(path)
    geometry_types = sorted(
        {
            str((feature.get("geometry") or {}).get("type"))
            for feature in features
            if feature.get("geometry")
        }
    )
    attributes = sorted(
        {
            field
            for feature in features
            for field in (feature.get("properties") or {}).keys()
        }
    )
    return len(features), geometry_types, attributes


def _metadata_geometry_type(metadata: dict[str, Any]) -> str:
    value = metadata.get("geometryType")
    mapping = {
        "esriGeometryPoint": "Point",
        "esriGeometryPolyline": "LineString",
        "esriGeometryPolygon": "Polygon",
    }
    return mapping.get(str(value), str(value or "None"))


def build_spatial_layer_rows(project_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spec in SPATIAL_LAYER_SPECS:
        analysis_relative = str(spec["analysis_file"])
        feature_count, actual_geometry_types, attributes = _geojson_layer_summary(
            project_root / analysis_relative
        )
        metadata_relative = str(spec.get("metadata_file", UNKNOWN))
        metadata: dict[str, Any] = {}
        if metadata_relative != UNKNOWN:
            with (project_root / metadata_relative).open(encoding="utf-8") as handle:
                metadata = json.load(handle)

        is_attribute_table = metadata.get("type") == "Table"
        if actual_geometry_types:
            geometry_type = "|".join(actual_geometry_types)
        elif is_attribute_table:
            geometry_type = "None (attribute table)"
        elif metadata:
            geometry_type = f"{_metadata_geometry_type(metadata)} (metadata; 0 local features)"
        else:
            geometry_type = "None"

        if not attributes and metadata:
            attributes = sorted(
                str(field.get("name"))
                for field in metadata.get("fields", [])
                if field.get("name")
            )

        source_spatial_reference = metadata.get("sourceSpatialReference") or {}
        source_wkid = source_spatial_reference.get("latestWkid") or source_spatial_reference.get(
            "wkid"
        )
        source_service_crs = (
            f"EPSG:{source_wkid}"
            if source_wkid
            else ("not_applicable" if is_attribute_table else UNKNOWN)
        )
        local_file_crs = "not_applicable" if is_attribute_table else CRS
        raw_local_file = str(spec.get("raw_local_file", analysis_relative))
        verification_status = (
            "source_metadata_verified_empty_download"
            if feature_count == 0
            else "source_metadata_and_local_file_verified"
        )
        if not metadata:
            verification_status = "local_derived_file_verified_metadata_unavailable"

        rows.append(
            {
                "layer_id": spec["layer_id"],
                "layer_name": metadata.get("name") or spec["layer_id"],
                "source_family": spec["source_family"],
                "provider": spec["provider"],
                "coverage": spec["coverage"],
                "geometry_type": geometry_type,
                "geometry_validation_method": (
                    "not_applicable_no_geometry"
                    if is_attribute_table
                    else "QGIS_3.44.15_OGR_ST_IsValid"
                ),
                "invalid_geometry_count": int(
                    spec.get("invalid_geometry_count", 0)
                ),
                "feature_count": feature_count,
                "attribute_count": len(attributes),
                "available_attributes": "|".join(attributes) if attributes else "none",
                "source_service_crs": source_service_crs,
                "local_file_crs": local_file_crs,
                "access_service_type": spec["access_service_type"],
                "access_service_url": spec["access_service_url"],
                "supported_query_formats": metadata.get("supportedQueryFormats") or UNKNOWN,
                "capabilities": metadata.get("capabilities") or UNKNOWN,
                "estimated_source_date": PACKAGE_PREPARED_DATE,
                "date_status": "estimated_from_package_prepared_date_not_source_update_date",
                "reference_year": spec["reference_year"],
                "raw_local_file": raw_local_file,
                "metadata_local_file": metadata_relative,
                "project_ready_file": spec["project_ready_file"],
                "data_status": spec["data_status"],
                "intended_use": spec["intended_use"],
                "limitations": spec["limitations"],
                "verification_status": verification_status,
                "is_synthetic": "false",
            }
        )

    rows.sort(key=lambda row: row["layer_id"])
    _assert_unique(rows, "layer_id")
    return rows


def _assert_unique(rows: Iterable[dict[str, Any]], field: str) -> None:
    values = [row[field] for row in rows]
    duplicates = sorted(value for value, count in Counter(values).items() if count > 1)
    if duplicates:
        raise ValueError(f"Duplicate {field} values: {duplicates[:10]}")


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def build_catalogues(project_root: Path, output_dir: Path | None = None) -> dict[str, int]:
    output_dir = output_dir or project_root / "data" / "catalogues"
    common = project_root / "data" / "processed" / "common"
    facilities = build_facility_rows(common / "West_Bank_Health_Facilities_Master.geojson")
    localities = build_locality_rows(
        common / "West_Bank_Community_Points_and_Population_2017.geojson"
    )
    spatial_layers = build_spatial_layer_rows(project_root)
    _write_csv(output_dir / "facilities.csv", FACILITY_FIELDS, facilities)
    _write_csv(output_dir / "locality_centroids.csv", LOCALITY_FIELDS, localities)
    _write_csv(output_dir / "spatial_layers.csv", SPATIAL_LAYER_FIELDS, spatial_layers)
    return {
        "facilities": len(facilities),
        "locality_centroids": len(localities),
        "spatial_layers": len(spatial_layers),
    }


def main() -> None:
    project_root = Path(__file__).resolve().parents[3]
    counts = build_catalogues(project_root)
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
