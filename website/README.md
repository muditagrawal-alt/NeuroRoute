# NeuroRoute web app

The website, sign-in and console in one static build. Vite + React 19 + TypeScript + Tailwind v4, React Router,
Radix primitives, cmdk, Recharts, Sonner. Motion: [React Bits](https://reactbits.dev) components (GSAP SplitText
and ScrollTrigger, Motion, a canvas dot grid), Motion scroll-linked transforms, Lenis smooth scrolling.

```bash
npm install
npm run dev          # http://localhost:5173, API calls proxied to a gateway on :8000
                     # (another port: GATEWAY_URL=http://localhost:8010 npm run dev)
npm run build        # type-check + static build in dist/
npm run sync-data    # refresh src/data/bench.json from ../bench/results after a benchmark run
npm run clean        # delete dist/ (builds don't empty it, so a running gateway never loses files mid-session)
```

The gateway serves `dist/` (the Docker image builds it in a Node stage), with client-side routes falling back to
`index.html`:

| Path | What |
|---|---|
| `/`, `/platform`, `/benchmarks`, `/security`, `/developers` | Website (scroll-driven home page; the other pages load on demand) |
| `/login`, `/signup` | Accounts (session cookie) |
| `/app/...` | Console: overview, playground (with plan-only dry runs), compare, traces (CSV export), knowledge, providers, API keys, settings, and Admin (accounts, sign-ups) for admins |

Set `VITE_GITHUB_URL` at build time to show GitHub links.

## Design rules

- Flat colour only: no gradients, glows or glass. One accent (orange). Structure comes from 1 px rules and type.
- The website's navigation bar floats (solid surface, 12 px corners): it narrows on scroll, hides on the way down and
  returns on the way up. Underlined tabs, 6 px controls and 12 px panels; only on/off switches are pill-shaped.
- The logo is `LogoMark` in `src/components/ui.tsx`: a request routed to one of two destinations on an accent tile.
  A packet keeps travelling the chosen lane. `node scripts/favicon.mjs` writes the still version to `public/favicon.svg`.
- Sections on the website have no dividing rules: the page reads as one continuous scroll.
- New accounts get a guided tour of the console (`src/app/Tour.tsx`): a spotlight moves between the real controls.
  It runs once, and can be replayed from the account menu or the command palette.
- Hop, the cat in the corner of the website (`src/marketing/cat/`), answers free-form questions about the product
  with no model and no API: `engine.ts` is a small BM25 search (synonyms, typo tolerance, follow-ups, an off-topic
  guard) over the facts in `kb.ts`. To teach it something, add a fact there. It loads only when opened.
- Profile pictures come from Gravatar by a hash of the account email, with the initial as fallback.
- Console shell: a floating sidebar that collapses to an icon rail from the logo (or ⌘B), on a React Bits DotGrid that
  reacts to the pointer; React Bits ClickSpark throws sparks on every click. Both stop under reduced motion.
- Tier colours (T0 to T3) were checked for colour-blind separation in both themes with the data-viz palette validator.
- Every number on the marketing pages comes from `src/data/bench.json`, generated from the benchmark result files.
- Light and dark themes; reduced-motion support (no smooth scrolling or pinned scenes, content shown without transitions).
- Components in `src/components/reactbits/` are copied from React Bits (registry `https://reactbits.dev/r/<Name>-TS-TW.json`),
  unmodified apart from a `@ts-nocheck` header on ScrollVelocity. Sign-in and sign-up use Waves as their background.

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
| Try it | (plain form) | A real request with no account, shown only when the gateway sets `PUBLIC_DEMO_KEY` |
| Close | TextPressure | The wordmark in a variable font that swells toward the cursor |
