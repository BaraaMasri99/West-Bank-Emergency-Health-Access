# SCRUM-3 handoff received for SCRUM-4

Source branch: `SCRUM-3-g1-build-the-facility-inventory-and-spatial-laye`, commit `901bcb0af8fbaf7d1d9d4898da4d11cff056d86f` by Hamza Hbisheh. Relevant catalogue, schema and handoff files were copied into Mohammad's local branch under the existing team baseline. `main` was not changed.

The catalogue has 802 distinct `facility_id` values; every one matches an ID in the local `health_facilities_master` GeoPackage. It has 552 clinics, 207 hospitals, 31 ambulance centres and 12 emergency centres. Its 850 locality centroids provide a proposed `place_id` rule. The facility records use EPSG:4326 longitude then latitude; network nodes use EPSG:32636 metres, so snapping requires an explicit transform and a documented maximum distance.

Hamza marks the ID rule and frontend contract as pending Mohammad/Basel review. `emergency_capability_indicated` and `verification_status` describe evidence in the source package, not current service availability. Do not treat all 802 as operational emergency destinations. No live status feed or source-certified road directions was provided in this handoff.

Next integration: agree the ID/coordinate/verification contract, select eligible facilities with a stated rule, snap them to the reviewed network, record rejected or distant snaps, and test paths/service areas. Route and service-area claims remain provisional until network access and facility availability are verified.
