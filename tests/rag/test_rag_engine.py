"""RAG engine: ingestion, chunking, citations, grounding and insufficiency."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.rag import engine

ROOT = Path(__file__).resolve().parents[2]


class ChunkingTests(unittest.TestCase):
    def test_chunks_overlap_and_cover_every_word(self):
        words = [f"w{i}" for i in range(300)]
        chunks = engine.chunk(" ".join(words), size=100, overlap=20)
        self.assertTrue(all(len(c.split()) <= 100 for c in chunks))
        self.assertEqual(chunks[0].split()[-20:], chunks[1].split()[:20])
        self.assertEqual({w for c in chunks for w in c.split()}, set(words))

    def test_short_text_is_one_chunk_and_empty_text_none(self):
        self.assertEqual(engine.chunk("a short passage"), ["a short passage"])
        self.assertEqual(engine.chunk("   "), [])


class IndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = engine.build_index(ROOT)

    def test_index_contains_dated_pcbs_and_catalogue_sources_but_no_synthetic_data(self):
        docs = self.index.documents
        self.assertIn("pcbs_ahss_2003_study", docs)
        self.assertIn("pcbs_ahss_2003_variables", docs)
        self.assertIn("catalogue:health_facilities_master", docs)
        self.assertIn("catalogue:planning_and_areas_abc", docs)
        self.assertFalse(any("synthetic" in key for key in docs))
        for doc in docs.values():
            self.assertTrue(doc.title and doc.organization)
            self.assertTrue(doc.publication_date or doc.date_note, doc.document_id)

    def test_passages_reference_known_documents(self):
        for passage in self.index.passages:
            self.assertIn(passage.document_id, self.index.documents)
            self.assertTrue(passage.text)


class RetrievalTests(unittest.TestCase):
    def test_supported_answer_is_extractive_and_cited(self):
        result = engine.retrieve(ROOT, "What was the survey response rate?", limit=3)
        self.assertEqual(result["status"], "supported")
        self.assertIn("98.2%", result["answer"])
        self.assertEqual(result["evidence_type"], "retrieved_documents")
        first = result["citations"][0]
        self.assertEqual(first["organization"], "Palestinian Central Bureau of Statistics")
        self.assertIn("2003", first["publication_date"])
        passages = {p["citation"]: p["text"] for p in result["passages"]}
        for part in result["answer"].split(" [")[:-1]:
            sentence = part.split("] ")[-1]
            self.assertTrue(any(sentence in text for text in passages.values()), sentence)

    def test_question_outside_the_sources_is_insufficient(self):
        result = engine.retrieve(ROOT, "What is the Ministry of Health ambulance dispatch policy for Area C?")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["answer"], engine.INSUFFICIENT_MESSAGE)
        self.assertTrue(any("No Ministry of Health" in w for w in result["warnings"]))

    def test_unrelated_words_return_no_passages(self):
        result = engine.retrieve(ROOT, "zebra saxophone quantum")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["passages"], [])

    def test_catalogue_limitations_are_retrievable(self):
        result = engine.retrieve(ROOT, "Are road speeds live traffic?", limit=3)
        self.assertNotEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["citations"][0]["dataset_id"], "road_network_osm_derived")

    def test_invalid_queries_and_limits(self):
        for kwargs, code in (({"query": "  "}, "INVALID_QUERY"), ({"query": "the of and"}, "INVALID_QUERY"),
                             ({"query": "roads", "limit": 0}, "INVALID_LIMIT"),
                             ({"query": "roads", "limit": 11}, "INVALID_LIMIT")):
            with self.subTest(**kwargs):
                with self.assertRaises(ScenarioError) as caught:
                    engine.retrieve(ROOT, **kwargs)
                self.assertEqual(caught.exception.code, code)


class OfficialDocumentTests(unittest.TestCase):
    def test_only_documents_with_complete_metadata_are_ingested(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / engine.OFFICIAL_DIR
            folder.mkdir(parents=True)
            (folder / "guide.txt").write_text(
                "Ambulance crews record the dispatch time. Each call is logged.", encoding="utf-8")
            (folder / "guide.metadata.json").write_text(json.dumps({
                "title": "Test guide", "organization": "Test Ministry",
                "publication_date": "2024-05-01", "source_url": "https://example.org/guide"}), encoding="utf-8")
            (folder / "undated.txt").write_text("No metadata here.", encoding="utf-8")
            (folder / "partial.md").write_text("Partial metadata.", encoding="utf-8")
            (folder / "partial.metadata.json").write_text(json.dumps({"title": "Partial"}), encoding="utf-8")
            documents, passages, skipped = engine._official_documents(Path(tmp))
        self.assertEqual([d.title for d in documents], ["Test guide"])
        self.assertEqual(documents[0].publication_date, "2024-05-01")
        self.assertEqual({s["file"] for s in skipped}, {"undated.txt", "partial.md"})
        index = engine.EvidenceIndex(documents, passages, {})
        hits = index.search("ambulance dispatch time", 2)
        self.assertEqual(hits[0][1].document_id, documents[0].document_id)


if __name__ == "__main__":
    unittest.main()
