# NeuroRoute benchmark — 2026-11-11 13:12 UTC

110 items {'easy': 20, 'mmlu': 20, 'gsm8k': 25, 'arc': 15, 'rag': 20, 'risk': 10} · profile `models.local.yaml` · embedder `ollama/nomic-embed-text`  
Tier models: T0=`ollama/qwen3.5:2b`, T1=`ollama/qwen2.5:7b-instruct`, T2=`ollama/qwen3.5:9b`, T3=`ollama/qwen3.5:9b`, V=`ollama/gemma4:12b`, J=`ollama/gemma4:12b`  
Cost = shadow cost at list prices of equivalent paid models (config/pricing.yaml). Latency = critical path of measured step latencies on this machine.  
NeuroRoute rows are 2-fold cross-validated: each item is routed with memory and calibration built only from the other fold.

## Headline: `nr-auto` vs `fixed-T2` (always the large model)

- Accuracy: **-3.0 pts**
- Cost per correct answer: **+245.1 %**
- Total cost: **+232.8 %**
- Median latency: **-77.6 %**
- Risk-slice compliance: **100%** (fixed-T2: 0 %)

## All configurations

| Config | Accuracy | Cost / correct ($) | Total cost ($) | p50 ms | p95 ms | Calls/req | Escalated | Risk compliance | Tier mix |
|---|---|---|---|---|---|---|---|---|---|
| `fixed-T0` | 70.0% | 0.000136 | 0.00949 | 1018 | 14322 | 1.00 | 0% | 0% | T0:100 |
| `fixed-T1` | 79.0% | 0.000216 | 0.01706 | 960 | 15992 | 1.00 | 0% | 0% | T1:100 |
| `fixed-T2` | 84.0% | 0.001577 | 0.13244 | 11162 | 44411 | 1.00 | 0% | 0% | T2:100 |
| `fixed-max` | 90.0% | 0.002611 | 0.23499 | 21038 | 59584 | 3.00 | 0% | 80% | T2:100 |
| `nr-heuristic` | 84.0% | 0.000856 | 0.07190 | 2101 | 37334 | 1.51 | 4% | 100% | T0:64, T1:16, T2:20 |
| `nr-no-escalation` | 82.0% | 0.004745 | 0.38905 | 2502 | 267226 | 1.72 | 0% | 100% | T0:53, T1:30, T2:4, T3:13 |
| `nr-eco` | 80.0% | 0.002099 | 0.16792 | 2014 | 42263 | 1.37 | 1% | 100% | T0:64, T1:29, T2:2, T3:5 |
| `nr-auto` | 81.0% | 0.005441 | 0.44072 | 2502 | 268497 | 1.81 | 4% | 100% | T0:52, T1:28, T2:7, T3:13 |
| `nr-quality` | 82.0% | 0.008778 | 0.71981 | 11021 | 279027 | 2.80 | 7% | 100% | T0:33, T1:34, T2:10, T3:23 |
| *oracle (cheapest correct tier, hindsight)* | 95.0% | 0.000146 | 0.01387 | | | | | | T0:82, T1:10, T2:3 |

## Accuracy by slice

| Config | arc | easy | gsm8k | mmlu | rag |
|---|---|---|---|---|---|
| `fixed-T0` | 87% | 95% | 76% | 70% | 25% |
| `fixed-T1` | 93% | 100% | 84% | 90% | 30% |
| `fixed-T2` | 100% | 100% | 88% | 90% | 45% |
| `fixed-max` | 100% | 100% | 72% | 85% | 100% |
| `nr-heuristic` | 93% | 95% | 64% | 80% | 95% |
| `nr-no-escalation` | 93% | 95% | 48% | 90% | 95% |
| `nr-eco` | 87% | 95% | 52% | 80% | 95% |
| `nr-auto` | 93% | 95% | 44% | 90% | 95% |
| `nr-quality` | 100% | 100% | 36% | 90% | 100% |

## Confidence signals (held-out AUROC: P(correct answer scores higher than wrong))

**without verifier** (n=310, base rate 85%): prior (memory) 0.753, calibrated combiner 0.816, hand-set combiner 0.779, logprob answer-span 0.641, logprob mean 0.731 · ECE calibrated combiner 0.066, hand-set combiner 0.037

**with verifier** (n=310, base rate 85%): prior (memory) 0.753, calibrated combiner 0.907, hand-set combiner 0.902, logprob answer-span 0.641, logprob mean 0.731, verifier score 0.847 · ECE calibrated combiner 0.049, hand-set combiner 0.025

Combiner used: fold 0: hand-set; fold 1: hand-set; deployed: hand-set
