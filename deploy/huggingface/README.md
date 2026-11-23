---
title: NeuroRoute
emoji: 🧭
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
short_description: Self-optimizing AI inference gateway with live routing graph
---

# NeuroRoute

A self-optimizing inference gateway: for every request it plans the pathway (model tier, retrieval,
tools, vision, verification, reasoning budget), checks its own answer, and escalates only when it's worth it.

- Website at `/`; create an account, then the console opens at `/app` (playground with a live routing graph,
  side-by-side comparison, traces, knowledge base, provider health, API keys)
- OpenAI-compatible API: `POST /v1/chat/completions` with `model="neuroroute/auto"`

Source and docs: see the project's GitHub repository.
