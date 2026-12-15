import json
import tempfile
import unittest
from pathlib import Path

from emergency_health_access.registry.gis_catalog import CatalogError, load_catalog


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class GISCatalogTests(unittest.TestCase):
    def test_registered_assets_exist_and_have_unique_ids(self):
        sources = load_catalog(PROJECT_ROOT)

        self.assertEqual(len(sources), len({source.dataset_id for source in sources}))
        self.assertTrue(all((PROJECT_ROOT / source.relative_path).is_file() for source in sources))
        self.assertTrue(all(source.source_date_note for source in sources))
        self.assertTrue(all(source.units for source in sources))

    def test_synthetic_sources_are_not_evidence(self):
        sources = load_catalog(PROJECT_ROOT)

        self.assertTrue(
            all(
                not source.rag_eligible
                for source in sources
                if source.data_status == "synthetic"
            )
        )

    def test_catalog_rejects_paths_that_escape_the_project(self):
        catalog = json.loads(
            (PROJECT_ROOT / "data/catalogues/mcp_sources.json").read_text(
                encoding="utf-8"
            )
        )
        catalog["datasets"][0]["relative_path"] = "../../README.md"

        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            catalog_path = temporary_root / "data/catalogues/mcp_sources.json"
            catalog_path.parent.mkdir(parents=True)
            catalog_path.write_text(json.dumps(catalog), encoding="utf-8")

            with self.assertRaises(CatalogError):
                load_catalog(temporary_root)


if __name__ == "__main__":
    unittest.main()
