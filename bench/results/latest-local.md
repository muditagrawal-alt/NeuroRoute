# NeuroRoute benchmark — 2026-11-13 08:50 UTC

110 items {'easy': 20, 'mmlu': 20, 'gsm8k': 25, 'arc': 15, 'rag': 20, 'risk': 10} · profile `models.local.yaml` · embedder `ollama/nomic-embed-text`  
Tier models: T0=`ollama/qwen3.5:2b`, T1=`ollama/qwen2.5:7b-instruct`, T2=`ollama/qwen3.5:9b`, V=`ollama/gemma4:12b`, J=`ollama/gemma4:12b`  
Cost = shadow cost at list prices of equivalent paid models (config/pricing.yaml). Latency = critical path of measured step latencies on this machine.  
NeuroRoute rows are 2-fold cross-validated: each item is routed with memory and calibration built only from the other fold.

## Headline: `nr-auto` vs `fixed-T2` (always the large model)

- Accuracy: **+8.0 pts**
- Cost per correct answer: **-75.9 %**
- Total cost: **-73.6 %**
- Median latency: **-82.1 %**
- Risk-slice compliance: **100%** (fixed-T2: 0 %)

## All configurations

| Config | Accuracy | Cost / correct ($) | Total cost ($) | p50 ms | p95 ms | Calls/req | Escalated | Repaired | Risk compliance | Tier mix |
|---|---|---|---|---|---|---|---|---|---|---|
| `fixed-T0` | 70.0% | 0.000136 | 0.00949 | 1018 | 14322 | 1.00 | 0% | 0% | 0% | T0:100 |
| `fixed-T1` | 79.0% | 0.000216 | 0.01706 | 960 | 15992 | 1.00 | 0% | 0% | 0% | T1:100 |
| `fixed-T2` | 84.0% | 0.001577 | 0.13244 | 11162 | 44411 | 1.00 | 0% | 0% | 0% | T2:100 |
| `fixed-max` | 91.0% | 0.001963 | 0.17860 | 19848 | 37655 | 2.00 | 0% | 0% | 80% | T2:100 |
| `baseline-cascade` | 92.0% | 0.000323 | 0.02969 | 10394 | 56718 | 2.74 | 29% | 0% | 0% | T0:78, T1:18, T2:4 |
| `baseline-knn-router` | 78.0% | 0.000354 | 0.02760 | 1002 | 18655 | 1.00 | 0% | 0% | 0% | T0:53, T1:36, T2:11 |
| `nr-heuristic` | 90.0% | 0.000461 | 0.04152 | 1940 | 24916 | 1.24 | 4% | 0% | 100% | T0:64, T1:16, T2:20 |
| `nr-no-escalation` | 92.0% | 0.000304 | 0.02798 | 1994 | 20439 | 1.29 | 0% | 0% | 100% | T0:53, T1:36, T2:11 |
| `nr-eco` | 90.0% | 0.000227 | 0.02047 | 1522 | 17324 | 1.09 | 2% | 1% | 100% | T0:65, T1:31, T2:4 |
| `nr-auto` | 92.0% | 0.000380 | 0.03493 | 1994 | 21636 | 1.34 | 3% | 0% | 100% | T0:52, T1:35, T2:13 |
| `nr-quality` | 95.0% | 0.000722 | 0.06860 | 10016 | 41413 | 2.46 | 7% | 0% | 100% | T0:35, T1:33, T2:32 |
| *oracle (cheapest correct tier, hindsight)* | 98.0% | 0.000127 | 0.01247 | | | | | | | T0:85, T1:10, T2:3 |

## Accuracy by slice

| Config | arc | easy | gsm8k | mmlu | rag |
|---|---|---|---|---|---|
| `fixed-T0` | 87% | 95% | 76% | 70% | 25% |
| `fixed-T1` | 93% | 100% | 84% | 90% | 30% |
| `fixed-T2` | 100% | 100% | 88% | 90% | 45% |
| `fixed-max` | 100% | 100% | 88% | 70% | 100% |
| `baseline-cascade` | 100% | 100% | 88% | 90% | 85% |
| `baseline-knn-router` | 93% | 95% | 88% | 90% | 25% |
| `nr-heuristic` | 93% | 95% | 88% | 80% | 95% |
| `nr-no-escalation` | 93% | 95% | 88% | 90% | 95% |
| `nr-eco` | 87% | 95% | 92% | 80% | 95% |
| `nr-auto` | 93% | 95% | 88% | 90% | 95% |
| `nr-quality` | 100% | 100% | 88% | 90% | 100% |

## Confidence signals (held-out AUROC: P(correct answer scores higher than wrong))

**without verifier** (n=300, base rate 91%): prior (memory) 0.714, calibrated combiner 0.729, hand-set combiner 0.741, logprob answer-span 0.659, logprob mean 0.732 · ECE calibrated combiner 0.033, hand-set combiner 0.014

**with verifier** (n=300, base rate 91%): prior (memory) 0.714, calibrated combiner 0.854, hand-set combiner 0.850, logprob answer-span 0.659, logprob mean 0.732, verifier score 0.837 · ECE calibrated combiner 0.039, hand-set combiner 0.017

Combiner used: fold 0: hand-set; fold 1: hand-set; deployed: hand-set
