"""Rebuild experimental directions from the supplied synthetic assumptions.

Source geometry defines forward order. Per-segment costs always come from
segment travel_time_min, never the full parent-road cost in the assumptions.
"""
import csv
import json
import math

from pyproj import Transformer


class VirtualDirectionRules:
    def __init__(self, project_root):
        table = project_root / 'data/synthetic/Virtual_Road_Directions.csv'
        with table.open(encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.rules = {row['road_id']: row for row in rows}
        if len(self.rules) != len(rows):
            raise ValueError('Duplicate road IDs in virtual-direction assumptions')
        source = project_root / 'data/processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson'
        with source.open(encoding='utf-8-sig') as handle:
            features = json.load(handle)['features']
        self.geometry = {f['properties']['road_id']: f['geometry'] for f in features}
        if len(self.geometry) != len(features):
            raise ValueError('Duplicate source road IDs')
        self.transform = Transformer.from_crs(4326, 32636, always_xy=True)

    def fields(self, road_id, start_xy, end_xy, minutes):
        if road_id not in self.rules:
            raise ValueError(f'Missing virtual direction for {road_id}')
        direction = self.rules[road_id]['scenario_direction']
        if direction not in {'both', 'forward', 'reverse', 'excluded', 'closed', 'none'}:
            raise ValueError(f'Unsupported virtual direction {direction!r}')
        if direction in {'forward', 'reverse'}:
            geometry = self.geometry[road_id]
            if geometry['type'] == 'LineString':
                coordinates = geometry['coordinates']
            elif geometry['type'] == 'MultiLineString' and len(geometry['coordinates']) == 1:
                coordinates = geometry['coordinates'][0]
            else:
                raise ValueError(f'One-way assumption on multipart road {road_id} needs explicit orientation')
            first = self.transform.transform(*coordinates[0][:2])
            last = self.transform.transform(*coordinates[-1][:2])
            same = math.dist(start_xy[:2], first) < 0.1 and math.dist(end_xy[:2], last) < 0.1
            flipped = math.dist(start_xy[:2], last) < 0.1 and math.dist(end_xy[:2], first) < 0.1
            if not same and not flipped:
                raise ValueError(f'Unverified segment orientation for {road_id}')
            if flipped and not same:
                direction = 'reverse' if direction == 'forward' else 'forward'
        seconds = float(minutes) * 60
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError(f'Invalid travel time for {road_id}')
        return {
            'direction_sim': direction,
            'cost_sim_sec': format(seconds if direction in {'both', 'forward'} else -1, '.10g'),
            'reverse_cost_sim_sec': format(seconds if direction in {'both', 'reverse'} else -1, '.10g'),
        }
