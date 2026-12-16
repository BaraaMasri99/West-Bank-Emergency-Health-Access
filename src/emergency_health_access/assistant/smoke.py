"""Real-provider smoke test. Makes up to 7 free requests and sends no household data.

Run from the repository root after setting OPENROUTER_API_KEY or .streamlit/secrets.toml:
    $env:PYTHONPATH = "src;."; $env:PYTHONUTF8 = "1"
    python -m emergency_health_access.assistant.smoke
"""
from __future__ import annotations

import argparse
import json
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from emergency_health_access.assistant import AskGIS, OpenRouterProvider, ProviderConfig
from emergency_health_access.assistant.provider import ProviderError

ROOT = Path(__file__).resolve().parents[3]
# Question, expected status, expected scenario tool, whether to keep the previous context.
CASES = (
    ("وين أقرب مستشفى من نابلس؟", "answered", "nearest_facility", False),
    ("Show coverage within 10 minutes", "answered", "get_coverage_baseline", False),
    ("خلّي نفس المنطقة وغيّر التغطية إلى 20 دقيقة", "answered", "get_coverage_baseline", True),
    ("وين أقرب مستشفى؟", "clarification", None, False),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, help="Save the evidence as JSON.")
    output = parser.parse_args().output
    secrets_file = ROOT / ".streamlit/secrets.toml"
    secrets = tomllib.loads(secrets_file.read_text("utf-8-sig")) if secrets_file.exists() else {}
    try:
        gis = AskGIS(ROOT, OpenRouterProvider(ProviderConfig.load(secrets)))
    except ProviderError as exc:
        print(f"Not run: {exc.code}. Set OPENROUTER_API_KEY (see docs/handoffs/SCRUM-26.md).")
        return 2

    records, context = [], None
    for question, status, tool, keep in CASES:
        result = gis.ask(question, context if keep else None)
        context = result["context"]
        ran = [c["tool"] for c in result["tool_calls"] if c["purpose"] == "scenario"]
        passed = result["status"] == status and ran == ([tool] if tool else [])
        records.append({
            "question": question, "passed": passed, "expected": {"status": status, "tool": tool},
            **{key: result[key] for key in ("status", "answer", "answer_source", "error", "tool_calls",
                                            "provider", "request_id")}})
        print(f"{'PASS' if passed else 'FAIL'} | {question} | {result['status']} | {ran} | "
              f"{(result['provider'] or {}).get('model')}\n     {result['answer']}")
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(), "cases": records},
                                     ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if all(r["passed"] for r in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
