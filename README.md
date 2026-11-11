# NeuroRoute

A self-optimizing inference gateway: for every request it plans a computational pathway (which model
tier, whether to retrieve documents, call tools or verify the answer, how much compute to spend), runs
it, checks how confident it is in the answer, and escalates only when more compute is worth it.

OpenAI-compatible API. Runs on local models (Ollama) or free cloud tiers (Groq, Google Gemini, NVIDIA NIM).

**Status:** work in progress. Architecture, results and setup instructions will be documented here as
the components land.
