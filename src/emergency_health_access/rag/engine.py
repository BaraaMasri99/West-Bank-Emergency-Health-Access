"""RAG engine: ingest, chunk, index and retrieve dated sources with citations.

Sources indexed:
* PCBS Access to Health Services Survey 2003 study metadata and variable list.
* Every RAG-eligible record of the MCP source catalogue (facilities, roads,
  population, planning and obstacle layers) with its source date or the
  explicit reason the date is unknown.
* Official documents placed in ``data/raw/moh_reference`` as ``.txt`` or
  ``.md`` files, each with a ``<name>.metadata.json`` sidecar giving title,
  organization, publication_date and source_url. Files without complete
  metadata are skipped and reported; they are never cited.

Synthetic datasets are never indexed. Answers are extractive: every sentence
in an answer is copied from a retrieved passage and carries its citation. If
the passages do not cover the question, the engine says the evidence is
insufficient instead of answering.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.registry.gis_catalog import load_catalog

PCBS_METADATA = Path("data/raw/pcbs_metadata/PCBS_Access_to_Health_Services_Survey_2003_Metadata.json")
PCBS_VARIABLES = Path("data/raw/pcbs_metadata/PCBS_Access_to_Health_Services_Survey_2003_Variables.json")
OFFICIAL_DIR = Path("data/raw/moh_reference")
OFFICIAL_SUFFIXES = (".txt", ".md")
REQUIRED_SIDECAR = ("title", "organization", "publication_date", "source_url")
CHUNK_WORDS = 120
CHUNK_OVERLAP = 25
VARIABLES_PER_PASSAGE = 10
MAX_LIMIT = 10
SUPPORTED_COVERAGE = 0.6
PARTIAL_COVERAGE = 0.34
BM25_K1 = 1.5
BM25_B = 0.75

PCBS_SECTIONS = [
    ("study_desc/study_info/abstract", "Abstract"),
    ("study_desc/series_statement/series_info", "Series information"),
    ("study_desc/study_info/geog_coverage", "Geographic coverage"),
    ("study_desc/study_info/universe", "Universe"),
    ("study_desc/study_info/notes", "Scope notes"),
    ("study_desc/method/data_collection/sampling_procedure", "Sampling procedure"),
    ("study_desc/method/data_collection/research_instrument", "Research instrument"),
    ("study_desc/method/data_collection/coll_situation", "Data collection"),
    ("study_desc/method/data_collection/act_min", "Field supervision"),
    ("study_desc/method/data_collection/weight", "Weighting"),
    ("study_desc/method/data_collection/cleaning_operations", "Data processing"),
    ("study_desc/method/analysis_info/response_rate", "Response rate"),
    ("study_desc/method/analysis_info/sampling_error_estimates", "Sampling error"),
    ("study_desc/data_access/dataset_use/conf_dec/0/txt", "Confidentiality"),
    ("study_desc/data_access/dataset_use/conditions", "Conditions of use"),
    ("study_desc/data_access/dataset_use/cit_req", "Citation requirement"),
    ("study_desc/data_access/dataset_use/disclaimer", "Disclaimer"),
]
STOPWORDS = frozenset("""a an and are as at be by can do does for from has have how i in is it its
of on or that the their there these this to was were what when where which who why will with
about any into than then they them our we you your should would could please tell me""".split())
INSUFFICIENT_MESSAGE = ("The indexed official sources do not contain enough evidence to answer this "
                        "question. No answer is given rather than an unsupported one.")
GROUNDING_NOTE = ("Every sentence is copied from a cited passage. Retrieved evidence is kept separate "
                  "from computed GIS or model results and does not describe current conditions "
                  "unless the cited source date says so.")


@dataclass(frozen=True)
class Document:
    document_id: str
    title: str
    organization: str
    publication_date: str | None
    date_note: str | None
    source_url: str | None
    dataset_id: str | None
    document_type: str
    data_status: str


@dataclass(frozen=True)
class Passage:
    passage_id: str
    document_id: str
    section: str
    text: str


# --------------------------------------------------------------------------- text

def _clean(text: str) -> str:
    return " ".join(str(text).replace("�", "").split())


def _stem(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokens(text: str) -> list[str]:
    return [_stem(t) for t in re.findall(r"\w+", text.casefold()) if t not in STOPWORDS and len(t) > 1]


def chunk(text: str, size: int = CHUNK_WORDS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    words = _clean(text).split()
    if len(words) <= size:
        return [" ".join(words)] if words else []
    step = size - overlap
    return [" ".join(words[start:start + size])
            for start in range(0, max(len(words) - overlap, 1), step)]


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", _clean(text))
    return [p for p in parts if len(p) > 3]


def _get(payload, path):
    for part in path.split("/"):
        payload = payload[int(part)] if isinstance(payload, list) else payload.get(part)
        if payload is None:
            return None
    return payload


# --------------------------------------------------------------------------- ingestion

def _pcbs_documents(root: Path, catalogue: dict):
    documents, passages = [], []
    meta_source = catalogue.get("pcbs_ahss_2003_metadata")
    path = root / PCBS_METADATA
    if path.is_file():
        dataset = json.loads(path.read_text(encoding="utf-8"))["dataset"]
        doc = Document(
            document_id="pcbs_ahss_2003_study",
            title=f"{dataset['title']}: study description",
            organization=dataset["authoring_entity"],
            publication_date=(meta_source.source_date if meta_source else None),
            date_note=(f"Survey years {dataset['year_start']}-{dataset['year_end']}; "
                       f"metadata catalogued {dataset['created'][:10]}."),
            source_url=dataset.get("remote_data_url"),
            dataset_id="pcbs_ahss_2003_metadata",
            document_type="survey_metadata",
            data_status="metadata",
        )
        documents.append(doc)
        sections = [("Identification", f"{dataset['title']} ({dataset['idno']}) was produced by the "
                     f"{dataset['authoring_entity']} for {dataset['nation']}, covering "
                     f"{dataset['year_start']} to {dataset['year_end']}.")]
        for key, label in PCBS_SECTIONS:
            value = _get(dataset["metadata"], key)
            if isinstance(value, str) and value.strip():
                sections.append((label, value))
        for label, text in sections:
            for index, piece in enumerate(chunk(text)):
                passages.append(Passage(f"{doc.document_id}:{_slug(label)}:{index}",
                                        doc.document_id, label, piece))
    var_source = catalogue.get("pcbs_ahss_2003_variables")
    path = root / PCBS_VARIABLES
    if path.is_file():
        variables = json.loads(path.read_text(encoding="utf-8"))["variables"]
        doc = Document(
            document_id="pcbs_ahss_2003_variables",
            title="Access to Health Services Survey 2003: variable list",
            organization="Palestinian Central Bureau of Statistics",
            publication_date=(var_source.source_date if var_source else None),
            date_note="Variable labels from the PCBS metadata catalogue (version 2021).",
            source_url=(var_source.source_urls[0] if var_source and var_source.source_urls else None),
            dataset_id="pcbs_ahss_2003_variables",
            document_type="variable_dictionary",
            data_status="metadata",
        )
        documents.append(doc)
        for start in range(0, len(variables), VARIABLES_PER_PASSAGE):
            group = variables[start:start + VARIABLES_PER_PASSAGE]
            text = " ".join(_variable_sentence(v) for v in group)
            label = f"Variables {group[0]['vid']}-{group[-1]['vid']}"
            passages.append(Passage(f"{doc.document_id}:{start // VARIABLES_PER_PASSAGE}",
                                    doc.document_id, label, text))
    return documents, passages


def _catalogue_documents(catalogue: dict):
    documents, passages = [], []
    for source in catalogue.values():
        if not source.rag_eligible or source.data_status == "synthetic":
            continue
        doc = Document(
            document_id=f"catalogue:{source.dataset_id}",
            title=source.title,
            organization=source.source_name,
            publication_date=source.source_date,
            date_note=source.source_date_note,
            source_url=source.source_urls[0] if source.source_urls else None,
            dataset_id=source.dataset_id,
            document_type="source_catalogue_record",
            data_status=source.data_status,
        )
        documents.append(doc)
        texts = [("Summary", source.rag_summary)]
        texts += [("Limitation", item) for item in source.limitations]
        if source.warning:
            texts.append(("Warning", source.warning))
        for index, (label, text) in enumerate(texts):
            passages.append(Passage(f"{doc.document_id}:{index}", doc.document_id, label, _clean(text)))
    return documents, passages


def _official_documents(root: Path):
    documents, passages, skipped = [], [], []
    directory = root / OFFICIAL_DIR
    if not directory.is_dir():
        return documents, passages, skipped
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in OFFICIAL_SUFFIXES:
            continue
        sidecar = path.with_name(path.stem + ".metadata.json")
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            skipped.append({"file": path.name, "reason": "missing or unreadable metadata sidecar"})
            continue
        missing = [key for key in REQUIRED_SIDECAR if not str(meta.get(key, "")).strip()]
        if missing:
            skipped.append({"file": path.name, "reason": f"metadata lacks {', '.join(missing)}"})
            continue
        doc = Document(
            document_id=f"official:{_slug(path.stem)}",
            title=meta["title"], organization=meta["organization"],
            publication_date=str(meta["publication_date"]), date_note=meta.get("date_note"),
            source_url=meta["source_url"], dataset_id=None,
            document_type="official_document", data_status="real",
        )
        documents.append(doc)
        text = path.read_text(encoding="utf-8")
        for index, piece in enumerate(chunk(text)):
            passages.append(Passage(f"{doc.document_id}:{index}", doc.document_id,
                                    meta.get("section") or "Text", piece))
    return documents, passages, skipped


def _variable_sentence(variable: dict) -> str:
    label = _clean(variable.get("labl", ""))
    return f"{variable['name']}: {label}" + ("" if label.endswith((".", "?", "!")) else ".")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")


# --------------------------------------------------------------------------- index

class EvidenceIndex:
    def __init__(self, documents: list[Document], passages: list[Passage], report: dict):
        self.documents = {d.document_id: d for d in documents}
        self.passages = passages
        self.report = report
        self._terms = [tokens(f"{self.documents[p.document_id].title} {p.section} {p.text}")
                       for p in passages]
        self._counts = [Counter(terms) for terms in self._terms]
        self._avg_len = (sum(len(t) for t in self._terms) / len(self._terms)) if self._terms else 0.0
        frequency = Counter(term for terms in self._terms for term in set(terms))
        n = len(passages)
        self._idf = {term: math.log(1 + (n - df + 0.5) / (df + 0.5)) for term, df in frequency.items()}

    def _bm25(self, index: int, query: list[str]) -> float:
        counts, length = self._counts[index], len(self._terms[index])
        score = 0.0
        for term in query:
            tf = counts.get(term, 0)
            if tf:
                norm = tf + BM25_K1 * (1 - BM25_B + BM25_B * length / (self._avg_len or 1))
                score += self._idf.get(term, 0.0) * tf * (BM25_K1 + 1) / norm
        return score

    def search(self, query: str, limit: int = 5) -> list[tuple[float, Passage, set]]:
        terms = list(dict.fromkeys(tokens(query)))
        scored = []
        for index, passage in enumerate(self.passages):
            score = self._bm25(index, terms)
            if score > 0:
                scored.append((score, passage, set(terms) & set(self._counts[index])))
        scored.sort(key=lambda item: (-item[0], item[1].passage_id))
        return scored[:limit]


def build_index(root: Path) -> EvidenceIndex:
    root = Path(root)
    catalogue = {source.dataset_id: source for source in load_catalog(root)}
    documents, passages = _pcbs_documents(root, catalogue)
    more_docs, more_passages = _catalogue_documents(catalogue)
    official_docs, official_passages, skipped = _official_documents(root)
    documents += more_docs + official_docs
    passages += more_passages + official_passages
    report = {
        "documents": len(documents),
        "passages": len(passages),
        "by_type": dict(Counter(d.document_type for d in documents)),
        "official_documents_skipped": skipped,
        "official_documents_available": bool(official_docs),
    }
    return EvidenceIndex(documents, passages, report)


@lru_cache(maxsize=4)
def _cached_index(root: str) -> EvidenceIndex:
    return build_index(Path(root))


# --------------------------------------------------------------------------- answers

def _best_sentence(text: str, terms: set) -> str:
    sentences = _sentences(text) or [text]
    return max(sentences, key=lambda s: (len(terms & set(tokens(s))), -sentences.index(s)))


def _answer_sources(citations: list[dict], numbers: list[int]) -> list[dict]:
    """One entry per distinct document the answer quotes, with its date or date note."""
    sources, seen = [], set()
    for number in numbers:
        citation = citations[number - 1]
        if citation["document_id"] in seen:
            continue
        seen.add(citation["document_id"])
        sources.append({
            "citation": number,
            "document_id": citation["document_id"],
            "title": citation["title"],
            "organization": citation["organization"],
            "date": citation.get("publication_date") or citation.get("date_note") or "date unknown",
        })
    return sources


def retrieve(root: Path, query: str, *, limit: int = 5) -> dict:
    """Return cited passages and an extractive, grounded answer or an insufficiency notice."""
    if not isinstance(query, str) or not query.strip():
        raise ScenarioError("INVALID_QUERY", "query must not be empty.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIMIT:
        raise ScenarioError("INVALID_LIMIT", f"limit must be between 1 and {MAX_LIMIT}.")
    terms = set(tokens(query))
    if not terms:
        raise ScenarioError("INVALID_QUERY", "query has no searchable terms.")
    index = _cached_index(str(Path(root).resolve()))
    hits = index.search(query, limit)
    best = max((len(matched) / len(terms) for _, _, matched in hits), default=0.0)
    union = set().union(*(matched for _, _, matched in hits)) if hits else set()
    coverage = len(union) / len(terms)
    if not hits or best < PARTIAL_COVERAGE:
        status = "insufficient_evidence"
    elif best >= SUPPORTED_COVERAGE:
        status = "supported"
    else:
        status = "partial"

    passages, citations = [], []
    for number, (score, passage, matched) in enumerate(hits, start=1):
        doc = index.documents[passage.document_id]
        citation = {"citation": number, **asdict(doc)}
        citations.append(citation)
        passages.append({
            "citation": number,
            "passage_id": passage.passage_id,
            "document_id": passage.document_id,
            "section": passage.section,
            "text": passage.text,
            "score": round(score, 4),
            "matched_terms": sorted(matched),
        })

    answer_citations: list[int] = []
    if status == "insufficient_evidence":
        answer = INSUFFICIENT_MESSAGE
    else:
        candidates = []
        for item in passages[:3]:
            sentence = _best_sentence(item["text"], terms)
            candidates.append((len(terms & set(tokens(sentence))) / len(terms), sentence, item["citation"]))
        top = max(score for score, _, _ in candidates)
        floor = max(PARTIAL_COVERAGE, 0.6 * top)
        used, lines = set(), []
        for score, sentence, number in candidates:
            if score >= floor and sentence not in used:
                used.add(sentence)
                lines.append(f"{sentence} [{number}]")
                answer_citations.append(number)
        answer = " ".join(lines) if lines else INSUFFICIENT_MESSAGE
        if status == "partial":
            answer = "The sources only partly cover this question. " + answer

    warnings = []
    if not index.report["official_documents_available"]:
        warnings.append("No Ministry of Health or other official policy documents are packaged; "
                        "evidence is limited to PCBS survey metadata and the source catalogue.")
    if any(c["document_id"].startswith("pcbs_") for c in citations):
        warnings.append("PCBS AHSS 2003 is historical (field period 2003-11-15 to 2004-01-07).")
    answer_sources = _answer_sources(citations, answer_citations)
    dates = {source["date"] for source in answer_sources}
    if len(answer_sources) > 1 and len(dates) > 1:
        # The engine cannot judge whether sources contradict each other; it can
        # show that the answer mixes sources from different dates.
        warnings.append(
            "The answer cites documents from different dates ("
            + "; ".join(f"[{s['citation']}] {s['title']}: {s['date']}" for s in answer_sources)
            + "). Each sentence comes from its own cited source; check which source is current "
            "before relying on any statement, and do not combine them.")
    return {
        "query": query,
        "evidence_type": "retrieved_documents",
        "status": status,
        "answer": answer,
        "grounding_note": GROUNDING_NOTE,
        "query_term_coverage": round(coverage, 4),
        "answer_sources": answer_sources,
        "passages": passages,
        "citations": citations,
        "index": {k: index.report[k] for k in ("documents", "passages", "by_type")},
        "warnings": warnings,
    }
