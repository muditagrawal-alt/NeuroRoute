import SpotlightTour, { type SpotlightStep } from "../components/SpotlightTour";

const DONE_KEY = "nr-tour-done";
export const tourSeen = () => {
  try {
    return localStorage.getItem(DONE_KEY) === "1";
  } catch {
    return true;
  }
};

const STEPS: SpotlightStep[] = [
  {
    route: "/app",
    badge: "Workspace",
    title: "Welcome to Your NeuroRoute Workspace",
    body: "Let's take a quick interactive walkthrough of every tool in your console—from running your first smart route to inspecting traces, RAG knowledge, live provider quotas, API keys, and BYOK.",
    hint: "Keyboard: ← / → to move · Esc to skip anytime",
  },
  {
    route: "/app",
    target: "overview-kpis",
    badge: "Overview",
    title: "Live Traffic, Savings & Confidence",
    body: "These four metrics update live as requests stream through your gateway: request volume, dollar savings vs. always calling a large model, median/p95 latency, and escalation rate.",
  },
  {
    route: "/app/playground",
    target: "pg-prompt",
    badge: "Playground",
    title: "Start With Any Prompt or Built-In Sample",
    body: "Pick a one-click sample (`Easy rewrite`, `Company docs`, `Maths`, `High-stakes`, `Reroute attack`) or type your own prompt to see how NeuroRoute classifies and routes it.",
    hint: "Press ⌘/Ctrl + Enter inside the prompt box to run",
  },
  {
    route: "/app/playground",
    target: "pg-controls",
    badge: "Routing Policy",
    title: "Tune Presets, Quality Floors, Latency & Images",
    body: "Switch presets (`eco`, `auto`, `quality`), drag the Quality floor bar, cap Latency SLA, toggle the verified-answer cache, attach images (`V` vision tier), or open More controls to force a tier or verifier.",
  },
  {
    route: "/app/playground",
    target: "pg-actions",
    badge: "Plan vs Execute",
    title: "Dry-Run With Plan Only, or Run Live",
    body: "Click Plan only to preview the router's exact decision tree for $0 with zero model calls. Click Run to execute against live models and watch every node animate.",
  },
  {
    route: "/app/playground",
    target: "pg-results",
    scroll: true,
    badge: "Pathway & Feedback",
    title: "Watch the Pathway Build & Teach the Router",
    body: "Follow every step—RouteShield, RAG lookup, generation tier, verifier checks, and escalation—right here, then rate the answer (👍 / 👎) to reinforce future routing.",
  },
  {
    route: "/app/compare",
    target: "cmp-bar",
    badge: "Compare",
    title: "Compare Routing Policies Side by Side",
    body: "Select 2 to 4 columns (`eco`, `auto`, `quality`, `always T0`, `always T2`) and click Run all to measure cost, latency, confidence, and answer quality on the exact same prompt.",
  },
  {
    route: "/app/traces",
    target: "traces-bar",
    badge: "Traces",
    title: "Audit Every Request Step by Step",
    body: "Search prompts and filter by Tier, Risk, or Outcome. Click any row to inspect provider attempts, verifier scores, latency, and cost—or export matching traces to CSV.",
  },
  {
    route: "/app/knowledge",
    target: "knowledge-search",
    badge: "Knowledge RAG",
    title: "Test Retrieval Against Your Documents",
    body: "Documents here are indexed into passages. Run a test query to inspect cosine similarity scores against the relevance threshold before models see any prompt.",
  },
  {
    route: "/app/providers",
    target: "providers-ladder",
    badge: "Providers",
    title: "Inspect Failover Ladders & Live Quotas",
    body: "See every model behind tiers `T0`–`T3`, `V`, `J`, and `G` in failover order along with live RPM/daily quotas, circuit-breaker states, and experience-memory stats.",
  },
  {
    route: "/app/keys",
    target: "nav-API keys",
    badge: "OpenAI SDK",
    title: "Drop-In API Keys for Your Apps",
    body: "Create an `nr_live_` bearer key and point any OpenAI Python or JS SDK (`base_url=<gateway>/v1`) at NeuroRoute. All SDK traffic automatically appears in this console.",
  },
  {
    route: "/app/settings",
    target: "settings-byok",
    scroll: true,
    badge: "5 Free Calls + BYOK",
    title: "Free Hosted Trial & Bring Your Own Key (BYOK)",
    body: "Accounts get 5 free hosted API calls. After 5 calls (or anytime proactively), click the TopBar counter or configure your own Groq, Gemini, or NVIDIA NIM keys here (`X-BYOK-*`) so requests use your own credits.",
  },
  {
    target: "search",
    badge: "Shortcuts",
    title: "Jump Anywhere With ⌘K & Replay Anytime",
    body: "Press ⌘K (Ctrl+K) to jump between tools, press ⌘B (or click the logo) to fold the sidebar, and click the Tour button in the TopBar whenever you want a refresher.",
  },
];

/** Multi-page guided walkthrough of the NeuroRoute workspace and every tool inside it. */
export default function Tour({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <SpotlightTour
      open={open}
      onClose={onClose}
      steps={STEPS}
      storageKey={DONE_KEY}
      ariaLabel="Workspace tour"
      startLabel="Start walkthrough"
      finishLabel="Start in Playground"
      finishTo="/app/playground"
    />
  );
}
