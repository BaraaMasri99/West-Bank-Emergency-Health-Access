# SCRUM-4 routing and service-area contract proposal

Status: proposed for Mohammad/Hamza/Basel review. The current endpoint graph supports a reproducible baseline only. It has no certified one-way, turn, access or live closure restrictions.

## Coordinates and identifiers

- External points: WGS84 `EPSG:4326`, `[longitude, latitude]` order, decimal degrees.
- Graph nodes and segment lengths: `EPSG:32636`, easting/northing and length in metres.
- Costs and time thresholds: minutes. Source speeds: synthetic class assumptions in kilometres per hour.
- Facility IDs: opaque `facility_id` from Hamza's catalogue. Source road references: `road_id`; graph edge reference: `segment_fid`. Do not infer meaning from the IDs.
- Every snap must record `candidate_snap_distance_m`, threshold, and status. The current 500 m threshold is a screening parameter, not a guarantee of an accessible entrance.

## Route request and response

Proposed request: `{ "origin": {"longitude": 35.18, "latitude": 32.52}, "destination_facility_id": "WB_FAC_00001", "max_snap_m": 500, "scenario_id": null }`. Reject invalid coordinates, missing facility IDs, failed snaps, and disconnected nodes. Current `route_demo.py` takes node IDs only; it does not yet implement this external request.

Proposed success fields: ordered `segment_fid` and `road_id` legs, total length in metres, total time in minutes, snapped node IDs and distances, facility source and verification status, direction/closure assumption flags, and route geometry with an explicit CRS. Proposed error codes: `INVALID_COORDINATE`, `FACILITY_NOT_FOUND`, `SNAP_TOO_FAR`, `DISCONNECTED`, `SCENARIO_UNVERIFIED`.

The current node-to-node baseline fixture is `route_demo.py 1 2`: segment `1` / `WB_ROAD_000001`, length `591.27 m`, assumed time `1.1825 min`, `direction_assumption=both_unverified`, `closure_policy=not_applied`. A missing node ID such as `999999` returns an error. Two nodes in separate graph components also return `DISCONNECTED` in the proposed external contract. These values prove the data and units can be read; they do not validate travel in the field.

## Service-area request and response

Proposed request: `{ "facility_ids": ["WB_FAC_00001"], "thresholds_min": [10,20,30], "max_snap_m": 500, "scenario_id": null }`. Return reachable node/edge IDs by threshold, travel-time field, facility IDs, CRS, source/verification metadata, rejected facility snaps, disconnected population nodes and explicit assumptions. Population coverage is withheld while 319 point IDs lack exact boundary matches and 61 matched point/boundary population values disagree.

The current provisional node calculation uses 213 distinct candidate facility nodes and finds 11,089 graph nodes within 10 minutes, 14,317 within 20 minutes and 14,944 within 30 minutes. Another 741 nodes lie beyond 30 minutes or are disconnected. This is a diagnostic of the assumed graph, **not** a population or land-area service-area statistic.

Closure scenario comparisons require a dated, mapped obstacle-to-edge rule and evidence of the obstacle's operating status. The current obstacle snapshots are provenance only. Do not convert every obstacle point into a blocked edge.

## Remaining gates

Agree place-ID and status semantics with Hamza/Basel; review the 244 emergency-indicated candidate facility snaps; get an authoritative road direction/access source; resolve road and obstacle restrictions; reconcile population boundaries. Only then label route/service-area outputs as verified analyses.
