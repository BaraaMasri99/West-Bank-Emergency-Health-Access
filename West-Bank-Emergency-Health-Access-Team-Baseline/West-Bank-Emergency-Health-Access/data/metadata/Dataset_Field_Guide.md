# Dataset Field Guide

## Real processed spatial datasets

### `West_Bank_Community_Points_and_Population_2017.geojson`

Key fields: `community_id`, English/Arabic community names, `governorate`, `locality_type`, `oslo_classification`, `population_2017`, `population_source`, `source_dataset`, `is_synthetic`.

### `West_Bank_Community_Census_Boundaries_2017.geojson`

Key fields: source `ID`, English/Arabic names, `Population`, area/length attributes, `community_boundary_id`, `source_dataset`, `is_synthetic`.

### `West_Bank_Road_Network_OSM_Derived_PRCS.geojson`

Key fields: `road_id`, `road_name`, `road_class`, `road_number`, `source_dataset`, `is_synthetic`.

### `West_Bank_Health_Facilities_Master.geojson`

Key fields: `facility_id`, `facility_name`, `facility_type`, `service_type`, `supervising_organization`, `emergency_capability_indicated`, `verification_status`, `source_dataset`, `is_synthetic`.

`emergency_capability_indicated=true` means that an emergency-related term appears in the source record; it is not a guarantee of current operational capability.

### `West_Bank_Access_Obstacles_and_Closures_Dated.geojson`

This keeps original OCHA/PRCS attributes because closure types and status fields vary by source. Standard package fields are `obstacle_id`, `source_dataset`, `is_live=false`, and `is_synthetic=false`.

### `West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson`

The common fields are `planning_feature_id`, `constraint_type`, `source_dataset`, and `is_synthetic`. `constraint_type` identifies `jurisdiction_area`, `land_cover`, `spatial_development_plan`, `proposed_natural_reserve_amendment`, or `proposed_public_facility`. Original source attributes are preserved.

## Virtual CSV datasets

### Health-access ML table

Target: `health_access_difficulty` (0/1). Predictors include locality type, availability of nearby health services, distance, transport, estimated travel time, closure exposure, household size, elderly/disabled members, insurance and income band.

### Facility operational table

Join key: `facility_id`. Virtual fields describe status, ambulance count, simultaneous dispatch capacity and 24-hour emergency service.

### Road speed assumptions

Join key: `road_class`. `virtual_assumed_speed_kmh` is an academic network-cost assumption, not a measured speed.

### Road-closure what-if table

Join key: `road_id`. Includes virtual closure type, delay and duration for Scenario 4 simulations.

### Ambulance response logs

Join keys: `community_id` and `facility_id`. All distance, dispatch, obstacle-delay, total-response and priority values are generated.

### Candidate center zones

Join key: `community_id`. The score is a preliminary proxy based on real community population and straight-line distance to an indicated emergency facility. Final selection requires network analysis and planning/legal validation.
