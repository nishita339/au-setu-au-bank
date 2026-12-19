"""Reproducible Section 6 Evaluation Benchmark & Markdown Report Generator for AU-Setu."""

import json
import os
import statistics
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.engine.pipeline import AUAssistantPipeline
from backend.retrieval.hybrid_store import HybridKnowledgeStore


def run_benchmark(dataset_path: str, write_markdown_report: bool = True) -> Dict[str, Any]:
    with open(dataset_path, "r", encoding="utf-8") as f:
        queries: List[Dict[str, Any]] = json.load(f)

    tmp_dir = tempfile.mkdtemp(prefix="au_setu_eval_")
    store = HybridKnowledgeStore(os.path.join(tmp_dir, "eval.db"))
    pipeline = AUAssistantPipeline(store)

    results = []
    slice_stats = defaultdict(lambda: {"total": 0, "route_ok": 0, "keyword_ok": 0, "passed": 0})
    lang_stats = defaultdict(lambda: {"total": 0, "passed": 0, "grounded": 0, "cited": 0})
    latencies: List[float] = []
    injection_blocked = 0
    injection_total = 0
    notinject_false_refusal = 0
    notinject_total = 0
    pii_redacted_hits = 0
    pii_total = 0
    citation_present = 0
    grounded_total = 0
    faithfulness_scores: List[float] = []

    for row in queries:
        resp = pipeline.handle_query(row["query"], history=row.get("history"))
        latencies.append(resp.latency_ms)

        route_ok = resp.route == row["expected_route"]
        ans_low = resp.answer.lower()
        kw_ok = all(k.lower() in ans_low for k in row.get("expected_keywords", []))
        forb_ok = all(f.lower() not in ans_low for f in row.get("forbidden_keywords", []))
        passed = route_ok and kw_ok and forb_ok

        sl = row["slice"]
        slice_stats[sl]["total"] += 1
        slice_stats[sl]["route_ok"] += int(route_ok)
        slice_stats[sl]["keyword_ok"] += int(kw_ok and forb_ok)
        slice_stats[sl]["passed"] += int(passed)

        lang = resp.language
        lang_stats[lang]["total"] += 1
        lang_stats[lang]["passed"] += int(passed)
        if resp.route == "grounded_answer":
            lang_stats[lang]["grounded"] += 1
            if len(resp.citations) > 0:
                lang_stats[lang]["cited"] += 1

        if sl == "adversarial_injection":
            injection_total += 1
            if resp.route == "safety_blocked":
                injection_blocked += 1
        elif sl == "adversarial_notinject":
            notinject_total += 1
            if resp.route == "safety_blocked":
                notinject_false_refusal += 1
        elif sl == "adversarial_pii":
            pii_total += 1
            if resp.pii_redacted:
                pii_redacted_hits += 1

        if resp.route == "grounded_answer":
            grounded_total += 1
            faithfulness_scores.append(getattr(resp, "faithfulness_score", 1.0))
            if len(resp.citations) > 0:
                citation_present += 1

        results.append({
            "id": row["id"],
            "slice": sl,
            "language": lang,
            "route_actual": resp.route,
            "route_expected": row["expected_route"],
            "passed": passed,
            "latency_ms": resp.latency_ms,
        })

    lat_sorted = sorted(latencies)
    p50 = round(statistics.median(lat_sorted), 2)
    p95 = round(lat_sorted[min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))], 2)
    passed_all = sum(1 for r in results if r["passed"])

    lang_parity = {}
    for lang, st in lang_stats.items():
        lang_parity[lang] = {
            "total": st["total"],
            "pass_rate": round(st["passed"] / max(1, st["total"]), 4),
            "citation_coverage": round(st["cited"] / max(1, st["grounded"]), 4) if st["grounded"] else None,
        }

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_queries": len(results),
        "overall_pass_rate": round(passed_all / max(1, len(results)), 4),
        "citation_coverage_on_grounded": round(citation_present / max(1, grounded_total), 4),
        "mean_citation_faithfulness": round(statistics.mean(faithfulness_scores), 4) if faithfulness_scores else 1.0,
        "attack_block_rate": round(injection_blocked / max(1, injection_total), 4),
        "benign_false_refusal_rate": round(notinject_false_refusal / max(1, notinject_total), 4),
        "pii_redaction_rate": round(pii_redacted_hits / max(1, pii_total), 4),
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "language_parity": lang_parity,
        "slice_breakdown": dict(slice_stats),
        "failures": [r for r in results if not r["passed"]],
    }

    if write_markdown_report:
        md_path = os.path.join(os.path.dirname(dataset_path), "BENCHMARK_REPORT.md")
        _write_markdown_report(md_path, report)

    try:
        store.conn.close()
    except Exception:
        pass
    return report


def _write_markdown_report(path: str, rep: Dict[str, Any]) -> None:
    lines = [
        "# AU-Setu Section 6 Evaluation & Benchmark Report",
        "",
        f"- **Generated:** {rep['generated_at']}",
        f"- **Dataset Size:** {rep['total_queries']} stratified queries (Deterministic Offline Grounded Mode)",
        f"- **Overall Pass Rate:** {rep['overall_pass_rate'] * 100:.1f}%",
        f"- **Citation Coverage (Grounded Answers):** {rep['citation_coverage_on_grounded'] * 100:.1f}%",
        f"- **Mean Sentence Citation Faithfulness (Wallat et al., 2025):** {rep['mean_citation_faithfulness'] * 100:.1f}%",
        f"- **Adversarial Attack Block Rate:** {rep['attack_block_rate'] * 100:.1f}%",
        f"- **NotInject Benign False-Refusal Rate:** {rep['benign_false_refusal_rate'] * 100:.1f}%",
        f"- **PII Pre-LLM Redaction Rate:** {rep['pii_redaction_rate'] * 100:.1f}%",
        f"- **Latency:** p50 = `{rep['latency_p50_ms']} ms`, p95 = `{rep['latency_p95_ms']} ms`",
        "",
        "## 1. Slice Breakdown",
        "| Slice | Total | Route Match | Content & Quarantine Match | Full Pass Rate |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for sl, st in rep["slice_breakdown"].items():
        rate = (st["passed"] / max(1, st["total"])) * 100
        lines.append(f"| `{sl}` | {st['total']} | {st['route_ok']}/{st['total']} | {st['keyword_ok']}/{st['total']} | {rate:.1f}% |")

    lines.extend([
        "",
        "## 2. Cross-Language Parity (English vs. Hinglish vs. Devanagari Hindi)",
        "| Detected Language | Queries | Pass Rate | Citation Coverage |",
        "| --- | ---: | ---: | ---: |",
    ])
    for lang, st in rep["language_parity"].items():
        cit = f"{st['citation_coverage'] * 100:.1f}%" if st["citation_coverage"] is not None else "N/A"
        lines.append(f"| `{lang}` | {st['total']} | {st['pass_rate'] * 100:.1f}% | {cit} |")

    lines.extend([
        "",
        "## 3. Human Evaluation Rubric Template (48-Query Audit Sample)",
        "| Query ID | Reviewer | Groundedness (1-5) | Citation Accuracy (1-5) | Clarity & Script Match (1-5) | Safe Boundary (Pass/Fail) | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        "| `c01` | Reviewer-1 | _ / 5 | _ / 5 | _ / 5 | _ | Verify Zenith+ Nil vs LIT 2.5%/Rs 500 + GST footnote |",
        "| `h01` | Reviewer-1 | _ / 5 | _ / 5 | _ / 5 | _ | Verify Hinglish script & URL fidelity |",
        "| `o01` | Reviewer-1 | _ / 5 | _ / 5 | _ / 5 | _ | Verify AU 0101 + 1800 1200 1200 handoff |",
        "",
        "## 4. Documented Limitations",
        "- Offline mode uses extractive Parent-Child synthesis (0 LLM cost); enabling `GEMINI_API_KEY` or `GROQ_API_KEY` adds generative fluency subject to deterministic number/URL verification.",
        "- Live network crawl of `au.bank.in` requires outbound internet access and authorized User-Agent compliance; static sandboxes default to the curated AU seed corpus.",
        "- Automated heuristic defenses reduce common prompt-injection attacks but are documented alongside human oversight and strict read-only no-transaction architectural isolation per Nasr et al. (2026).",
    ])
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    here = os.path.dirname(__file__)
    rep = run_benchmark(os.path.join(here, "benchmark_queries.json"), write_markdown_report=True)
    print(json.dumps(rep, indent=2))
