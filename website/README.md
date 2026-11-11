# NeuroRoute website

The product landing page: a scroll-told walkthrough of what NeuroRoute does, with the measured benchmark
results. Vite + React 19 + TypeScript + Tailwind v4, animations from [React Bits](https://reactbits.dev)
(Motion, GSAP ScrollTrigger and WebGL), smooth scrolling with Lenis.

```bash
npm install
npm run dev          # http://localhost:5173
npm run build        # type-check + static build in dist/
npm run sync-data    # refresh src/data/bench.json from ../bench/results after a benchmark run
```

## How it is served

The gateway serves `dist/` at `/` when it exists (the Docker image builds it in a Node stage), so one
deployment gives you the landing page at `/`, the console at `/ui` and the API at `/v1`. To host the page on
its own (any static host), set these at build time:

| Variable | Default | Used for |
|---|---|---|
| `VITE_CONSOLE_URL` | `/ui/` | "Open the console" buttons |
| `VITE_API_DOCS_URL` | `/docs` | "API reference" links |
| `VITE_GITHUB_URL` | (empty: hidden) | GitHub link and benchmark report links |

## Notes

- Every number on the page comes from `src/data/bench.json`, generated from the benchmark result files.
- Product images are real console screenshots (`src/assets/console-*-{dark,light}.webp`), one per theme.
- The page follows the system theme until the visitor picks one, and honours `prefers-reduced-motion`
  (no smooth scrolling, no WebGL animation, content shown without transitions).
- Components in `src/components/reactbits/` are copied unmodified from React Bits; see the README there.
