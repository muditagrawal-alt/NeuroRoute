# Benchmark results

`latest-<profile>.md` (human-readable) and `latest-<profile>.json` (full records) are written by
`bench/run_bench.py`, one pair per tier profile: `local` (Ollama ladder on an Apple M4) and `cloud`
(Groq / Gemini / NVIDIA free tiers). The dashboard's Benchmark tab (`/v1/bench/latest`) shows the running
profile's report, falling back to the local one. `*.log` and smoke-test files are ignored by git.

`previous-run-with-calculator.md` is the first full run, kept for the record. It used the old calculator tool
(a small model pre-computed expressions that the answering model was told to trust) and a local T3 thinking
tier. Both hurt, and both were removed (see README §5 and the revision notes in `docs/`).
