# NeuroRoute web app

The website, sign-in and console in one static build. Vite + React 19 + TypeScript + Tailwind v4, React Router,
Radix primitives, cmdk, Recharts, Sonner. Motion: [React Bits](https://reactbits.dev) components (GSAP SplitText
and ScrollTrigger, Motion, a canvas dot grid), Motion scroll-linked transforms, Lenis smooth scrolling.

```bash
npm install
npm run dev          # http://localhost:5173, API calls proxied to a gateway on :8000
npm run build        # type-check + static build in dist/
npm run sync-data    # refresh src/data/bench.json from ../bench/results after a benchmark run
```

The gateway serves `dist/` (the Docker image builds it in a Node stage), with client-side routes falling back to
`index.html`:

| Path | What |
|---|---|
| `/`, `/platform`, `/benchmarks`, `/security`, `/developers` | Website (scroll-driven home page; the other pages load on demand) |
| `/login`, `/signup` | Accounts (session cookie) |
| `/app/...` | Console: overview, playground, traces, benchmarks, providers, API keys, settings |

Set `VITE_GITHUB_URL` at build time to show GitHub links.

## Design rules

- Flat colour only: no gradients, glows or glass. One accent (orange). Structure comes from 1 px rules and type.
- Docked navigation, underlined tabs, 6 px controls and 8 px panels; nothing pill-shaped.
- Tier colours (T0 to T3) were checked for colour-blind separation in both themes with the data-viz palette validator.
- Every number on the marketing pages comes from `src/data/bench.json`, generated from the benchmark result files.
- Light and dark themes; reduced-motion support (no smooth scrolling or pinned scenes, content shown without transitions).
- Components in `src/components/reactbits/` are copied from React Bits (registry `https://reactbits.dev/r/<Name>-TS-TW.json`),
  unmodified apart from a `@ts-nocheck` header on ScrollVelocity.

## Home page scenes

| Scene | Component | What it does |
|---|---|---|
| Hero | SplitText, Dither, TextType | Headline letters flip in; the live trace replay sits on a field of dithered waves that follows the cursor; headline, field and demo leave at different speeds |
| Problem | ScrollReveal, FallingText, CountUp | The manifesto sharpens word by word, then the sentence drops into a heap of tiles you can drag |
| Band | ScrollVelocity | Three lines of outlined type that speed up, skew and reverse with scroll speed |
| Story | Motion sticky scene | Six stages of one request, pinned, with a stage numeral that rolls over |
| Capabilities | ScrollFloat, PixelCard | Cards pan sideways while pinned; each shimmers with pixels on hover |
| Arithmetic | DecryptedText | A real wrong sum is struck out and the right total decodes in |
| Attacks | LetterGlitch, ScrambledText | A wall of flickering characters; steering phrases are struck out, prompt text scrambles under the cursor |
| Console | Motion sticky scene | The console screenshot swings up from the floor in 3D |
| Close | TextPressure | The wordmark in a variable font that swells toward the cursor |
