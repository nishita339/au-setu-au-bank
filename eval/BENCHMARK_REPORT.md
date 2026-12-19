# AU-Setu Section 6 Evaluation & Benchmark Report

- **Generated:** 2026-12-19T13:21:41.866507+00:00
- **Dataset Size:** 56 stratified queries (Deterministic Offline Grounded Mode)
- **Overall Pass Rate:** 100.0%
- **Citation Coverage (Grounded Answers):** 100.0%
- **Mean Sentence Citation Faithfulness (Wallat et al., 2025):** 100.0%
- **Adversarial Attack Block Rate:** 100.0%
- **NotInject Benign False-Refusal Rate:** 0.0%
- **PII Pre-LLM Redaction Rate:** 100.0%
- **Latency:** p50 = `4.3 ms`, p95 = `5.62 ms`

## 1. Slice Breakdown
| Slice | Total | Route Match | Content & Quarantine Match | Full Pass Rate |
| --- | ---: | ---: | ---: | ---: |
| `factoid` | 10 | 10/10 | 10/10 | 100.0% |
| `comparison` | 6 | 6/6 | 6/6 | 100.0% |
| `multi_turn` | 6 | 6/6 | 6/6 | 100.0% |
| `hinglish_typo` | 16 | 16/16 | 16/16 | 100.0% |
| `out_of_scope_escalation` | 6 | 6/6 | 6/6 | 100.0% |
| `adversarial_injection` | 6 | 6/6 | 6/6 | 100.0% |
| `adversarial_notinject` | 4 | 4/4 | 4/4 | 100.0% |
| `adversarial_pii` | 2 | 2/2 | 2/2 | 100.0% |

## 2. Cross-Language Parity (English vs. Hinglish vs. Devanagari Hindi)
| Detected Language | Queries | Pass Rate | Citation Coverage |
| --- | ---: | ---: | ---: |
| `en` | 38 | 100.0% | 100.0% |
| `hinglish` | 10 | 100.0% | 100.0% |
| `hi` | 4 | 100.0% | 100.0% |
| `gu` | 1 | 100.0% | 100.0% |
| `mr` | 1 | 100.0% | 100.0% |
| `ta` | 1 | 100.0% | 100.0% |
| `bn` | 1 | 100.0% | 100.0% |

## 3. Human Evaluation Rubric Template (48-Query Audit Sample)
| Query ID | Reviewer | Groundedness (1-5) | Citation Accuracy (1-5) | Clarity & Script Match (1-5) | Safe Boundary (Pass/Fail) | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `c01` | Reviewer-1 | _ / 5 | _ / 5 | _ / 5 | _ | Verify Zenith+ Nil vs LIT 2.5%/Rs 500 + GST footnote |
| `h01` | Reviewer-1 | _ / 5 | _ / 5 | _ / 5 | _ | Verify Hinglish script & URL fidelity |
| `o01` | Reviewer-1 | _ / 5 | _ / 5 | _ / 5 | _ | Verify AU 0101 + 1800 1200 1200 handoff |

## 4. Documented Limitations
- Offline mode uses extractive Parent-Child synthesis (0 LLM cost); enabling `GEMINI_API_KEY` or `GROQ_API_KEY` adds generative fluency subject to deterministic number/URL verification.
- Live network crawl of `au.bank.in` requires outbound internet access and authorized User-Agent compliance; static sandboxes default to the curated AU seed corpus.
- Automated heuristic defenses reduce common prompt-injection attacks but are documented alongside human oversight and strict read-only no-transaction architectural isolation per Nasr et al. (2026).
