# NeuroRoute benchmark — 2026-11-13 08:36 UTC

110 items {'easy': 20, 'mmlu': 20, 'gsm8k': 25, 'arc': 15, 'rag': 20, 'risk': 10} · profile `models.yaml` · embedder `fastembed/bge-small-en-v1.5`  
Tier models: T0=`groq/openai/gpt-oss-20b`, T1=`groq/qwen/qwen3.8-27b`, T2=`groq/openai/gpt-oss-120b`, T3=`groq/openai/gpt-oss-120b`, V=`groq/qwen/qwen3.8-27b`, J=`gemini/gemini-3.5-flash-lite`, G=`nvidia/meta/llama-guard-4-12b`  
Cost = shadow cost at list prices of equivalent paid models (config/pricing.yaml). Latency = critical path of measured step latencies on this machine.  
NeuroRoute rows are 2-fold cross-validated: each item is routed with memory and calibration built only from the other fold.

## Headline: `nr-auto` vs `fixed-T2` (always the large model)

- Accuracy: **+14.0 pts**
- Cost per correct answer: **-76.8 %**
- Total cost: **-72.9 %**
- Median latency: **+106.4 %**
- Risk-slice compliance: **100%** (fixed-T2: 0 %)

## All configurations

| Config | Accuracy | Cost / correct ($) | Total cost ($) | p50 ms | p95 ms | Calls/req | Escalated | Repaired | Risk compliance | Tier mix |
|---|---|---|---|---|---|---|---|---|---|---|
| `fixed-T0` | 79.0% | 0.000088 | 0.00692 | 538 | 1434 | 1.00 | 0% | 0% | 0% | T0:100 |
| `fixed-T1` | 90.0% | 0.000353 | 0.03179 | 424 | 1379 | 1.00 | 0% | 0% | 0% | T1:100 |
| `fixed-T2` | 82.0% | 0.001529 | 0.12534 | 542 | 1476 | 1.00 | 0% | 0% | 0% | T2:100 |
| `fixed-max` | 93.0% | 0.001098 | 0.10215 | 2283 | 7965 | 2.00 | 0% | 0% | 80% | T2:100 |
| `baseline-cascade` | 88.0% | 0.000268 | 0.02357 | 2230 | 6911 | 2.44 | 21% | 0% | 0% | T0:80, T1:19, T2:1 |
| `baseline-knn-router` | 87.0% | 0.000249 | 0.02165 | 558 | 1423 | 1.00 | 0% | 0% | 0% | T0:72, T1:25, T2:3 |
| `nr-heuristic` | 91.0% | 0.000515 | 0.04690 | 824 | 6534 | 1.50 | 1% | 0% | 100% | T0:67, T1:13, T2:19, T3:1 |
| `nr-no-escalation` | 94.0% | 0.000293 | 0.02757 | 1120 | 3894 | 1.97 | 0% | 0% | 100% | T0:69, T1:28, T2:3 |
| `nr-eco` | 89.0% | 0.000238 | 0.02119 | 549 | 2402 | 1.08 | 2% | 0% | 100% | T0:80, T1:17, T2:3 |
| `nr-auto` | 96.0% | 0.000354 | 0.03403 | 1120 | 4705 | 2.03 | 2% | 0% | 100% | T0:68, T1:28, T2:3, T3:1 |
| `nr-quality` | 98.0% | 0.000454 | 0.04445 | 2310 | 7734 | 2.96 | 3% | 0% | 100% | T0:51, T1:40, T2:6, T3:3 |
| *oracle (cheapest correct tier, hindsight)* | 100.0% | 0.000109 | 0.01086 | | | | | | | T0:89, T1:11 |

## Accuracy by slice

| Config | arc | easy | gsm8k | mmlu | rag |
|---|---|---|---|---|---|
| `fixed-T0` | 100% | 100% | 88% | 80% | 30% |
| `fixed-T1` | 100% | 100% | 100% | 95% | 55% |
| `fixed-T2` | 100% | 100% | 92% | 95% | 25% |
| `fixed-max` | 100% | 100% | 96% | 95% | 75% |
| `baseline-cascade` | 100% | 100% | 96% | 100% | 45% |
| `baseline-knn-router` | 100% | 100% | 96% | 90% | 50% |
| `nr-heuristic` | 100% | 100% | 92% | 85% | 80% |
| `nr-no-escalation` | 100% | 100% | 96% | 90% | 85% |
| `nr-eco` | 100% | 100% | 88% | 80% | 80% |
| `nr-auto` | 100% | 100% | 100% | 95% | 85% |
| `nr-quality` | 100% | 100% | 96% | 100% | 95% |

## Confidence signals (held-out AUROC: P(correct answer scores higher than wrong))

**without verifier** (n=308, base rate 92%): prior (memory) 0.513, calibrated combiner 0.425, hand-set combiner 0.553 · ECE calibrated combiner 0.006, hand-set combiner 0.067

**with verifier** (n=308, base rate 92%): prior (memory) 0.513, calibrated combiner 0.644, hand-set combiner 0.632, verifier score 0.673 · ECE calibrated combiner 0.029, hand-set combiner 0.059

Combiner used: fold 0: hand-set; fold 1: hand-set; deployed: hand-set
