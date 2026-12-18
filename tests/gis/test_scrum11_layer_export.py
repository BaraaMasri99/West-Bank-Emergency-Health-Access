"""Offline exports must update the compressed layers consumed by main."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from emergency_health_access.network.build_scrum11_scenarios import write_geojson


class LayerExportTests(unittest.TestCase):
    def test_raw_and_main_compressed_layers_match_and_are_reproducible(self):
        features = [{"type": "Feature", "properties": {"threshold_min": 10, "label": "اختبار"},
                     "geometry": {"type": "LineString", "coordinates": [[35, 32], [35.1, 32.1]]}}]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "nested/service_area_10_min.geojson"
            write_geojson(path, features)
            compressed = path.with_suffix(".geojson.gz")
            before = compressed.read_bytes()
            self.assertEqual(gzip.decompress(before), path.read_bytes())
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["features"], features)
            features[0]["properties"]["threshold_min"] = 20
            write_geojson(path, features)
            self.assertNotEqual(compressed.read_bytes(), before)
            self.assertEqual(gzip.decompress(compressed.read_bytes()), path.read_bytes())
            before = compressed.read_bytes()
            write_geojson(path, features)
            self.assertEqual(compressed.read_bytes(), before)
