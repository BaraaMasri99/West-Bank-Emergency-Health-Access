#!/usr/bin/env python3
"""Build cleaned real datasets and explicitly separated synthetic datasets."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
PROCESSED = ROOT / "processed"
SYNTHETIC = ROOT / "synthetic"
METADATA = ROOT / "metadata"
SCENARIOS = ROOT / "scenario_inputs"
SEED = 42
RNG = random.Random(SEED)


def prepare_crs_corrected_inputs() -> None:
    """Correct a PRCS layer delivered with UTM coordinates but a CRS84 declaration."""
    source = RAW / "prcs/Palestine_Health_Facilities_PRCS_GIS.geojson"
    target = PROCESSED / "intermediate/West_Bank_Health_Facilities_PRCS_GIS_WGS84.geojson"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    subprocess.run(
        [
            "ogr2ogr", "-f", "GeoJSON", "-overwrite", str(target), str(source),
            "-s_srs", "EPSG:32636", "-t_srs", "EPSG:4326",
        ],
        check=True,
    )


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))


def save_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows and not fields:
        raise ValueError(f"No rows or fields supplied for {path}")
    fields = fields or list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def normalized(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def numeric_or_zero(value) -> float:
    """Convert source numbers while treating NA/blank/non-numeric values as zero."""
    text = normalized(value).replace(",", "")
    if not text or text.lower() in {"na", "n/a", "null", "none", "-"}:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def slug(value: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return result or "unknown"


def feature_collection(name: str, features: list[dict], source: str) -> dict:
    return {
        "type": "FeatureCollection",
        "name": name,
        "source": source,
        "processed_utc": datetime.now(timezone.utc).isoformat(),
        "features": features,
    }


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    dlon, dlat = lon2 - lon1, lat2 - lat1
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(value))


def point_coordinates(feature: dict) -> tuple[float, float] | None:
    geometry = feature.get("geometry") or {}
    if geometry.get("type") == "Point" and len(geometry.get("coordinates") or []) >= 2:
        lon, lat = geometry["coordinates"][:2]
        return float(lon), float(lat)
    return None


def line_midpoint(feature: dict) -> tuple[float, float] | None:
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates") or []
    if geometry.get("type") == "LineString" and coords:
        lon, lat = coords[len(coords) // 2][:2]
        return float(lon), float(lat)
    if geometry.get("type") == "MultiLineString" and coords and coords[0]:
        line = max(coords, key=len)
        lon, lat = line[len(line) // 2][:2]
        return float(lon), float(lat)
    return None


def iter_coordinate_pairs(value):
    if (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    ):
        yield float(value[0]), float(value[1])
        return
    if isinstance(value, list):
        for child in value:
            yield from iter_coordinate_pairs(child)


def geometry_is_in_west_bank(geometry: dict | None) -> bool:
    pairs = list(iter_coordinate_pairs((geometry or {}).get("coordinates")))
    return bool(pairs) and all(34.7 <= lon <= 35.8 and 31.1 <= lat <= 32.8 for lon, lat in pairs)


def build_real_datasets() -> tuple[list[dict], list[dict], list[dict]]:
    communities_raw = load_json(RAW / "prcs/Palestine_Communities_and_Population_2017_PRCS_GIS.geojson")
    communities: list[dict] = []
    for index, feature in enumerate(communities_raw.get("features", []), start=1):
        props = feature.get("properties") or {}
        if normalized(props.get("Region")).lower() not in {"west bsnk", "west bank"}:
            continue
        clean = {
            "community_id": normalized(props.get("PCODE")) or f"WB_COMM_{index:04d}",
            "community_name_en": normalized(props.get("PCBS_NAME")),
            "community_name_ar": normalized(props.get("NAME_ARB")),
            "governorate": normalized(props.get("District")),
            "locality_type": normalized(props.get("Urban_Rurl")),
            "oslo_classification": normalized(props.get("Oslo_Areas")),
            "population_2017": props.get("pop2017"),
            "population_source": normalized(props.get("Pop_Source")) or "PCBS 2017 census",
            "source_dataset": "PRCS GIS Palestinian communities",
            "is_synthetic": False,
        }
        communities.append({"type": "Feature", "geometry": feature.get("geometry"), "properties": clean})
    save_json(
        PROCESSED / "common/West_Bank_Community_Points_and_Population_2017.geojson",
        feature_collection("West_Bank_Community_Points_and_Population_2017", communities, "PRCS GIS / PCBS 2017"),
    )

    boundaries = load_json(RAW / "geomolg/Palestine_Community_Census_Boundaries_2017_GeoMOLG.geojson")
    boundary_features = []
    for index, feature in enumerate(boundaries.get("features", []), start=1):
        if not geometry_is_in_west_bank(feature.get("geometry")):
            continue
        props = feature.get("properties") or {}
        clean = dict(props)
        clean.update(
            {
                "community_boundary_id": normalized(props.get("ID")) or f"WB_BOUNDARY_{index:04d}",
                "source_dataset": "GeoMOLG Communities Census Boundaries 2017",
                "is_synthetic": False,
            }
        )
        boundary_features.append({"type": "Feature", "geometry": feature.get("geometry"), "properties": clean})
    save_json(
        PROCESSED / "common/West_Bank_Community_Census_Boundaries_2017.geojson",
        feature_collection("West_Bank_Community_Census_Boundaries_2017", boundary_features, "GeoMOLG"),
    )

    roads_raw = load_json(RAW / "prcs/Palestine_Road_Network_PRCS_GIS.geojson")
    roads: list[dict] = []
    for index, feature in enumerate(roads_raw.get("features", []), start=1):
        props = feature.get("properties") or {}
        if normalized(props.get("Region")).lower() != "west bank":
            continue
        clean = {
            "road_id": f"WB_ROAD_{len(roads) + 1:06d}",
            "road_name": normalized(props.get("Name")),
            "road_class": normalized(props.get("Class")) or "Unknown",
            "road_number": normalized(props.get("Road_Numbe")),
            "source_dataset": "PRCS GIS road layer (OSM-derived)",
            "is_synthetic": False,
        }
        roads.append({"type": "Feature", "geometry": feature.get("geometry"), "properties": clean})
    save_json(
        PROCESSED / "common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson",
        feature_collection("West_Bank_Road_Network_OSM_Derived_PRCS", roads, "PRCS GIS / OpenStreetMap-derived"),
    )

    facilities: list[dict] = []
    seen: set[tuple] = set()

    def add_facility(feature: dict, source: str, name, ftype, services="", supervisor="", verified=False):
        coords = point_coordinates(feature)
        if not coords:
            return
        clean_name = normalized(name) or "Unnamed facility"
        clean_type = normalized(ftype) or "Unknown"
        key = (slug(clean_name), round(coords[0], 5), round(coords[1], 5), slug(clean_type))
        if key in seen:
            return
        seen.add(key)
        lower = f"{clean_name} {clean_type} {services}".lower()
        emergency = any(token in lower for token in ["emergency", "ems", "ambulance", "hospital"])
        props = {
            "facility_id": f"WB_FAC_{len(facilities) + 1:05d}",
            "facility_name": clean_name,
            "facility_type": clean_type,
            "service_type": normalized(services),
            "supervising_organization": normalized(supervisor),
            "emergency_capability_indicated": emergency,
            "verification_status": "official_source" if verified else "cross_source_or_osm",
            "source_dataset": source,
            "is_synthetic": False,
        }
        facilities.append({"type": "Feature", "geometry": feature.get("geometry"), "properties": props})

    health_raw = load_json(PROCESSED / "intermediate/West_Bank_Health_Facilities_PRCS_GIS_WGS84.geojson")
    for feature in health_raw.get("features", []):
        props = feature.get("properties") or {}
        if normalized(props.get("Region")).lower() != "west bank":
            continue
        add_facility(
            feature,
            "PRCS GIS health facilities (UTM Zone 36N transformed to WGS84)",
            props.get("FacilityNa"),
            props.get("FacilityTy"),
            props.get("Service_Ty"),
            props.get("Supervisin"),
            verified=True,
        )

    for filename, ftype in [
        ("West_Bank_PRCS_Emergency_Medical_Service_Centers.geojson", "PRCS EMS Center"),
        ("West_Bank_PRCS_Hospitals.geojson", "PRCS Hospital"),
        ("West_Bank_PRCS_Branches.geojson", "PRCS Branch"),
    ]:
        data = load_json(RAW / "prcs" / filename)
        for feature in data.get("features", []):
            props = feature.get("properties") or {}
            add_facility(feature, f"PRCS GIS {ftype}", props.get("Name"), ftype, verified=True)

    geomolg_raw = load_json(RAW / "geomolg/West_Bank_Health_and_Emergency_Facilities_OSM_Source_GeoMOLG.geojson")
    for feature in geomolg_raw.get("features", []):
        props = feature.get("properties") or {}
        add_facility(feature, "GeoMOLG facilities sourced from OSM", props.get("name"), props.get("type"))

    save_json(
        PROCESSED / "common/West_Bank_Health_Facilities_Master.geojson",
        feature_collection("West_Bank_Health_Facilities_Master", facilities, "PRCS GIS + GeoMOLG/OSM"),
    )
    emergency_facilities = [
        feature
        for feature in facilities
        if feature["properties"]["emergency_capability_indicated"]
        or any(
            token in feature["properties"]["facility_type"].lower()
            for token in ["clinic", "emergency", "hospital", "ems"]
        )
    ]
    save_json(
        PROCESSED / "scenario_1/West_Bank_Emergency_and_Clinical_Facilities_for_Routing.geojson",
        feature_collection(
            "West_Bank_Emergency_and_Clinical_Facilities_for_Routing",
            emergency_facilities,
            "Filtered real facilities; service capability must be verified per use",
        ),
    )

    obstacle_sources = [
        (RAW / "ocha/West_Bank_Access_Closures_OCHA_Snapshot_2025.geojson", "OCHA closures 2025 snapshot"),
        (RAW / "ocha/West_Bank_Barrier_Gates_2025_OCHA.geojson", "OCHA barrier gates 2025"),
        (RAW / "ocha/West_Bank_Linear_Access_Closures_2022_OCHA.geojson", "OCHA linear closures 2022"),
        (RAW / "prcs/West_Bank_Access_Closures_PRCS_GIS.geojson", "PRCS GIS closure layer"),
    ]
    obstacles: list[dict] = []
    for path, source in obstacle_sources:
        data = load_json(path)
        for feature in data.get("features", []):
            props = dict(feature.get("properties") or {})
            geometry = feature.get("geometry")
            if path.name == "West_Bank_Access_Closures_OCHA_Snapshot_2025.geojson":
                try:
                    source_x, source_y = float(props.get("x")), float(props.get("y"))
                except (TypeError, ValueError):
                    source_x, source_y = 0.0, 0.0
                if 34.7 <= source_x <= 35.8 and 31.1 <= source_y <= 32.8:
                    geometry = {"type": "Point", "coordinates": [source_x, source_y]}
            if not geometry_is_in_west_bank(geometry):
                continue
            props.update(
                {
                    "obstacle_id": f"WB_OBS_{len(obstacles) + 1:05d}",
                    "source_dataset": source,
                    "is_live": False,
                    "is_synthetic": False,
                }
            )
            obstacles.append({"type": "Feature", "geometry": geometry, "properties": props})
    save_json(
        PROCESSED / "common/West_Bank_Access_Obstacles_and_Closures_Dated.geojson",
        feature_collection("West_Bank_Access_Obstacles_and_Closures_Dated", obstacles, "OCHA + PRCS GIS"),
    )

    planning_sources = [
        (RAW / "geomolg/West_Bank_Areas_A_B_C_Current_GeoMOLG.geojson", "jurisdiction_area"),
        (RAW / "geomolg/West_Bank_Land_Cover_GeoMOLG.geojson", "land_cover"),
        (RAW / "geomolg/West_Bank_Spatial_Development_Guiding_Plan_Boundaries_GeoMOLG.geojson", "spatial_development_plan"),
        (RAW / "geomolg/West_Bank_Natural_Reserves_Proposed_Amendments_GeoMOLG.geojson", "proposed_natural_reserve_amendment"),
        (RAW / "geomolg/West_Bank_Proposed_Public_Facilities_GeoMOLG.geojson", "proposed_public_facility"),
    ]
    planning: list[dict] = []
    for path, constraint_type in planning_sources:
        data = load_json(path)
        for feature in data.get("features", []):
            props = dict(feature.get("properties") or {})
            props.update(
                {
                    "planning_feature_id": f"WB_PLAN_{len(planning) + 1:06d}",
                    "constraint_type": constraint_type,
                    "source_dataset": "GeoMOLG",
                    "is_synthetic": False,
                }
            )
            planning.append({"type": "Feature", "geometry": feature.get("geometry"), "properties": props})
    save_json(
        PROCESSED / "scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson",
        feature_collection("West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG", planning, "GeoMOLG"),
    )

    return communities, roads, facilities


def build_synthetic_datasets(communities: list[dict], roads: list[dict], facilities: list[dict]) -> None:
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    real_emergency = [f for f in facilities if f["properties"].get("emergency_capability_indicated")]
    if not real_emergency:
        real_emergency = facilities[:]
    facility_points = [(f, point_coordinates(f)) for f in real_emergency]
    facility_points = [(f, p) for f, p in facility_points if p]

    capabilities = []
    for feature, _ in facility_points:
        props = feature["properties"]
        ftype = props["facility_type"].lower()
        if "hospital" in ftype:
            ambulances = RNG.randint(2, 8)
            dispatch = RNG.randint(2, 6)
        elif "ems" in ftype or "emergency" in ftype:
            ambulances = RNG.randint(1, 5)
            dispatch = RNG.randint(1, 4)
        else:
            ambulances = RNG.randint(0, 2)
            dispatch = RNG.randint(0, 2)
        capabilities.append(
            {
                "facility_id": props["facility_id"],
                "virtual_operational_status": RNG.choices(["available", "limited", "unavailable"], [0.78, 0.17, 0.05])[0],
                "virtual_ambulance_count": ambulances,
                "virtual_simultaneous_dispatch_capacity": dispatch,
                "virtual_has_24h_emergency_service": "yes" if RNG.random() < (0.85 if ambulances else 0.25) else "no",
                "is_synthetic": True,
                "generation_method": "Deterministic rules by facility type; seed 42",
                "warning": "Not official operational data; demonstration only",
            }
        )
    save_csv(SYNTHETIC / "Virtual_Facility_Operational_Capacity_and_Availability.csv", capabilities)

    speed_map = {
        "Expressway": 80,
        "Main": 60,
        "Main Road": 60,
        "Main (Tunnel)": 50,
        "Regional": 50,
        "Regional Road": 50,
        "Internal Main": 40,
        "Local": 30,
        "Local Road": 30,
        "Local_New": 30,
        "Internal Road": 25,
        "Unknown": 25,
    }
    speed_rows = [
        {
            "road_class": road_class,
            "virtual_assumed_speed_kmh": speed,
            "is_synthetic": True,
            "generation_method": "Academic routing assumption; not live traffic",
        }
        for road_class, speed in speed_map.items()
    ]
    save_csv(SYNTHETIC / "Virtual_Road_Class_Speed_Assumptions.csv", speed_rows)

    usable_roads = [(r, line_midpoint(r)) for r in roads]
    usable_roads = [(r, p) for r, p in usable_roads if p]
    selected_roads = RNG.sample(usable_roads, min(120, len(usable_roads)))
    closure_rows = []
    for index, (feature, point) in enumerate(selected_roads, start=1):
        props = feature["properties"]
        closure_rows.append(
            {
                "virtual_closure_id": f"VCL_{index:04d}",
                "road_id": props["road_id"],
                "road_name": props["road_name"],
                "road_class": props["road_class"],
                "longitude": round(point[0], 7),
                "latitude": round(point[1], 7),
                "virtual_closure_type": RNG.choice(["full_closure", "partial_closure", "checkpoint_delay"]),
                "virtual_delay_minutes": RNG.choice([5, 10, 15, 20, 30, 45]),
                "virtual_duration_hours": RNG.choice([1, 2, 4, 8, 24]),
                "is_synthetic": True,
                "generation_method": "Random selection of real road segments; seed 42",
            }
        )
    save_csv(SYNTHETIC / "Virtual_Road_Closure_What_If_Scenarios.csv", closure_rows)

    candidate_rows = []
    ranked = []
    for community in communities:
        point = point_coordinates(community)
        if not point or not facility_points:
            continue
        population = numeric_or_zero(community["properties"].get("population_2017"))
        nearest = min(haversine_km(point, fp) for _, fp in facility_points)
        proxy = math.log1p(max(population, 0)) * max(nearest, 0.1)
        ranked.append((proxy, nearest, population, community, point))
    ranked.sort(reverse=True, key=lambda row: row[0])
    for index, (proxy, nearest, population, community, point) in enumerate(ranked[:50], start=1):
        props = community["properties"]
        candidate_rows.append(
            {
                "virtual_candidate_zone_id": f"VCZ_{index:03d}",
                "community_id": props["community_id"],
                "community_name_en": props["community_name_en"],
                "governorate": props["governorate"],
                "longitude": round(point[0], 7),
                "latitude": round(point[1], 7),
                "population_2017": int(population),
                "nearest_indicated_emergency_facility_straight_line_km": round(nearest, 2),
                "virtual_pre_screening_score": round(proxy, 3),
                "is_synthetic": True,
                "generation_method": "Real community point ranked by population and straight-line distance proxy; final routing required",
                "warning": "Strategic candidate only; not a construction-ready or approved site",
            }
        )
    save_csv(SYNTHETIC / "Virtual_Strategic_Emergency_Center_Candidate_Zones.csv", candidate_rows)

    response_rows = []
    community_points = [(c, point_coordinates(c)) for c in communities]
    community_points = [(c, p) for c, p in community_points if p]
    for index in range(1, 2501):
        community, origin = RNG.choice(community_points)
        nearest_feature, nearest_point = min(facility_points, key=lambda fp: haversine_km(origin, fp[1]))
        direct_km = haversine_km(origin, nearest_point)
        road_factor = RNG.uniform(1.15, 1.65)
        road_km = direct_km * road_factor
        speed = RNG.uniform(28, 55)
        base_minutes = road_km / speed * 60
        obstacle_delay = RNG.choices([0, 5, 10, 20, 30], [0.56, 0.18, 0.12, 0.09, 0.05])[0]
        dispatch_delay = max(1, RNG.gauss(5, 2.2))
        response_minutes = base_minutes + obstacle_delay + dispatch_delay
        response_rows.append(
            {
                "virtual_response_id": f"VRL_{index:05d}",
                "community_id": community["properties"]["community_id"],
                "facility_id": nearest_feature["properties"]["facility_id"],
                "virtual_road_distance_km": round(road_km, 2),
                "virtual_dispatch_delay_minutes": round(dispatch_delay, 1),
                "virtual_obstacle_delay_minutes": obstacle_delay,
                "virtual_total_response_minutes": round(response_minutes, 1),
                "virtual_priority": RNG.choices(["critical", "high", "medium", "low"], [0.08, 0.22, 0.45, 0.25])[0],
                "is_synthetic": True,
                "generation_method": "Real community/facility points with simulated road and delay factors; seed 42",
            }
        )
    save_csv(SYNTHETIC / "Virtual_Ambulance_Response_Logs.csv", response_rows)

    ml_rows = []
    transport_modes = ["private_car", "taxi", "public_transport", "walking", "ambulance", "other"]
    locality_types = ["urban", "rural", "camp"]
    for index in range(1, 3279):
        locality = RNG.choices(locality_types, [0.62, 0.29, 0.09])[0]
        clinic = int(RNG.random() < (0.82 if locality == "urban" else 0.62))
        health_center = int(RNG.random() < (0.76 if locality == "urban" else 0.58))
        hospital = int(RNG.random() < (0.45 if locality == "urban" else 0.20))
        pharmacy = int(RNG.random() < 0.832)
        mobile_clinic = int(RNG.random() < (0.07 if locality == "urban" else 0.18))
        base_distance = {"urban": 1.8, "rural": 5.5, "camp": 3.2}[locality]
        distance = max(0.1, RNG.lognormvariate(math.log(base_distance), 0.55))
        transport = RNG.choices(transport_modes, [0.29, 0.27, 0.18, 0.15, 0.04, 0.07])[0]
        speed = {"private_car": 38, "taxi": 36, "public_transport": 25, "walking": 4.5, "ambulance": 48, "other": 20}[transport]
        closure = int(RNG.random() < (0.18 if locality != "urban" else 0.10))
        travel_time = distance / speed * 60 * RNG.uniform(1.1, 1.7) + closure * RNG.uniform(8, 30)
        household_size = max(1, min(14, round(RNG.gauss(5.5, 2.1))))
        elderly = max(0, min(5, round(RNG.gauss(0.6, 0.8))))
        disabled = max(0, min(4, round(RNG.gauss(0.25, 0.55))))
        insurance = int(RNG.random() < 0.62)
        income_band = RNG.choices(["low", "middle", "high"], [0.46, 0.44, 0.10])[0]
        score = (
            -2.2
            + 0.10 * min(travel_time, 90)
            + 0.22 * distance
            + 0.9 * closure
            + 0.55 * (transport in {"walking", "public_transport"})
            + 0.35 * disabled
            + 0.15 * elderly
            + 0.45 * (income_band == "low")
            - 0.35 * insurance
            - 0.30 * clinic
            - 0.25 * health_center
            - 0.20 * hospital
        )
        probability = 1 / (1 + math.exp(-score))
        target = int(RNG.random() < probability)
        ml_rows.append(
            {
                "synthetic_household_id": f"SHH_{index:05d}",
                "locality_type": locality,
                "physician_clinic_available": clinic,
                "health_center_available": health_center,
                "hospital_available": hospital,
                "pharmacy_available": pharmacy,
                "mobile_clinic_available": mobile_clinic,
                "closest_health_facility_distance_km": round(distance, 2),
                "transport_mode": transport,
                "estimated_travel_time_minutes": round(travel_time, 1),
                "closure_exposure": closure,
                "household_size": household_size,
                "elderly_members": elderly,
                "disabled_members": disabled,
                "health_insurance": insurance,
                "income_band": income_band,
                "health_access_difficulty": target,
                "is_synthetic": True,
                "source_basis": "PCBS AHSS 2003 metadata and variable labels; not original PCBS microdata",
                "generation_seed": SEED,
            }
        )
    save_csv(SYNTHETIC / "Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv", ml_rows)


def build_scenario_references() -> None:
    scenario_files = {
        "Scenario_1_Nearest_Emergency_Facility_and_Route_Data_References.csv": [
            ("processed/scenario_1/West_Bank_Emergency_and_Clinical_Facilities_for_Routing.geojson", "Real", "Facility candidates"),
            ("processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson", "Real", "Routing network"),
            ("processed/common/West_Bank_Community_Points_and_Population_2017.geojson", "Real", "Place resolution"),
            ("processed/common/West_Bank_Access_Obstacles_and_Closures_Dated.geojson", "Real dated", "Optional route penalties"),
            ("synthetic/Virtual_Road_Class_Speed_Assumptions.csv", "Synthetic", "Estimated travel time"),
            ("synthetic/Virtual_Facility_Operational_Capacity_and_Availability.csv", "Synthetic", "Demonstration availability only"),
        ],
        "Scenario_2_Health_Access_Risk_Prediction_Data_References.csv": [
            ("raw/pcbs_metadata/PCBS_Access_to_Health_Services_Survey_2003_Metadata.json", "Real metadata", "Survey description"),
            ("raw/pcbs_metadata/PCBS_Access_to_Health_Services_Survey_2003_Variables.json", "Real metadata", "Variable definitions"),
            ("synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv", "Synthetic", "ML training fallback"),
        ],
        "Scenario_3_Communities_Outside_Emergency_Coverage_Data_References.csv": [
            ("processed/common/West_Bank_Community_Points_and_Population_2017.geojson", "Real", "Communities and population"),
            ("processed/common/West_Bank_Community_Census_Boundaries_2017.geojson", "Real", "Coverage mapping"),
            ("processed/scenario_1/West_Bank_Emergency_and_Clinical_Facilities_for_Routing.geojson", "Real", "Centers"),
            ("processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson", "Real", "Service-area network"),
            ("synthetic/Virtual_Road_Class_Speed_Assumptions.csv", "Synthetic", "Network time weights"),
        ],
        "Scenario_4_Road_Closure_What_If_Data_References.csv": [
            ("processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson", "Real", "Baseline road graph"),
            ("processed/common/West_Bank_Access_Obstacles_and_Closures_Dated.geojson", "Real dated", "Known obstacles"),
            ("synthetic/Virtual_Road_Closure_What_If_Scenarios.csv", "Synthetic", "Controlled simulation cases"),
            ("synthetic/Virtual_Ambulance_Response_Logs.csv", "Synthetic", "Optional delay-model experiments"),
        ],
        "Scenario_5_New_Emergency_Center_Candidate_Data_References.csv": [
            ("processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson", "Real", "Planning constraints"),
            ("processed/common/West_Bank_Community_Points_and_Population_2017.geojson", "Real", "Demand and population"),
            ("processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson", "Real", "Road accessibility"),
            ("synthetic/Virtual_Strategic_Emergency_Center_Candidate_Zones.csv", "Synthetic", "Initial candidate zones"),
        ],
    }
    for filename, entries in scenario_files.items():
        rows = [{"relative_path": path, "data_status": status, "scenario_use": use} for path, status, use in entries]
        save_csv(SCENARIOS / filename, rows)


def build_catalog() -> None:
    virtual_register = [
        {
            "file": "synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv",
            "reason": "Original PCBS microdata requires remote PCBS access and could not be downloaded; metadata is real.",
            "scenarios": "2, 3, 5",
            "must_not_claim": "Do not claim that records are PCBS observations or that the model is operationally validated.",
        },
        {
            "file": "synthetic/Virtual_Facility_Operational_Capacity_and_Availability.csv",
            "reason": "Live ambulance availability and dispatch capacity are not public.",
            "scenarios": "1, 3, 4",
            "must_not_claim": "Do not present availability or ambulance counts as current PRCS/MoH facts.",
        },
        {
            "file": "synthetic/Virtual_Road_Class_Speed_Assumptions.csv",
            "reason": "Live traffic and complete speed limits are unavailable.",
            "scenarios": "1, 3, 4, 5",
            "must_not_claim": "Travel time is an estimate, not live arrival time.",
        },
        {
            "file": "synthetic/Virtual_Road_Closure_What_If_Scenarios.csv",
            "reason": "Used for controlled what-if demonstrations beyond dated real closure snapshots.",
            "scenarios": "4",
            "must_not_claim": "Do not describe simulated closures as currently active.",
        },
        {
            "file": "synthetic/Virtual_Ambulance_Response_Logs.csv",
            "reason": "Verified operational response logs are restricted/non-public.",
            "scenarios": "Optional ML extension, 4",
            "must_not_claim": "Do not attribute these records to PRCS, MoH or an actual dispatcher.",
        },
        {
            "file": "synthetic/Virtual_Strategic_Emergency_Center_Candidate_Zones.csv",
            "reason": "Candidate zones are generated analytical inputs, not existing official sites.",
            "scenarios": "5",
            "must_not_claim": "Do not describe candidates as approved or construction-ready sites.",
        },
    ]
    save_csv(METADATA / "Virtual_Generated_Data_Register.csv", virtual_register)

    unavailable = [
        {
            "source": "PCBS Access to Health Services Survey 2003 microdata file",
            "status": "Not downloaded",
            "reason": "Catalog metadata is public, but data access is remote through PCBS and the PCBS endpoint blocked automated transfer.",
            "fallback": "Real IHSN/PCBS metadata plus explicitly synthetic compatible ML dataset.",
        },
        {
            "source": "Live traffic and road speed feed",
            "status": "Not publicly available",
            "reason": "No verified public operational feed was identified.",
            "fallback": "Documented synthetic road-class speed table.",
        },
        {
            "source": "Live road closures",
            "status": "Not publicly guaranteed",
            "reason": "Downloaded OCHA/PRCS closure layers are dated snapshots, not a live operational feed.",
            "fallback": "Use real dated closures or synthetic what-if scenarios.",
        },
        {
            "source": "Live ambulance locations, availability and response logs",
            "status": "Restricted/non-public",
            "reason": "Operational and potentially sensitive data.",
            "fallback": "Explicitly synthetic capacity and response-log datasets.",
        },
        {
            "source": "MoH structured facility API/download",
            "status": "Unavailable during fetch",
            "reason": "Official website returned HTTP 503 to automated retrieval.",
            "fallback": "PRCS GIS official facility layers and GeoMOLG/OSM facility cross-check.",
        },
        {
            "source": "Full Geofabrik Israel-and-Palestine PBF",
            "status": "Not retained",
            "reason": "116 MB transfer was too slow in the execution environment; Overpass returned HTTP 503.",
            "fallback": "PRCS GIS OSM-derived road network plus OCHA roads and GeoMOLG OSM-derived facilities.",
        },
    ]
    save_csv(METADATA / "Unavailable_or_Restricted_Data_and_Fallbacks.csv", unavailable)

    catalog = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.name.endswith(".zip"):
            continue
        if ".library-helper" in str(path):
            continue
        relative = path.relative_to(ROOT).as_posix()
        status = "Synthetic" if relative.startswith("synthetic/") else "Real/official metadata" if relative.startswith("raw/") else "Processed/derived"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        catalog.append(
            {
                "relative_path": relative,
                "data_status": status,
                "size_bytes": path.stat().st_size,
                "sha256": digest,
            }
        )
    save_csv(METADATA / "Complete_File_Inventory_and_Checksums.csv", catalog)


def main() -> None:
    for folder in (PROCESSED, SYNTHETIC, METADATA, SCENARIOS):
        folder.mkdir(parents=True, exist_ok=True)
    prepare_crs_corrected_inputs()
    communities, roads, facilities = build_real_datasets()
    build_synthetic_datasets(communities, roads, facilities)
    build_scenario_references()
    build_catalog()
    print(f"Processed {len(communities)} West Bank communities")
    print(f"Processed {len(roads)} West Bank road features")
    print(f"Built master with {len(facilities)} health/emergency facilities")


if __name__ == "__main__":
    main()
