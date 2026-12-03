import { useCallback } from "react";
import SpotlightTour, { type SpotlightStep } from "../components/SpotlightTour";
import { useAuth } from "../lib/auth";
import { useScrollTo } from "../lib/smooth";

const SITE_TOUR_KEY = "nr-site-tour-done";

export const siteTourSeen = () => {
  try {
    return localStorage.getItem(SITE_TOUR_KEY) === "1";
  } catch {
    return true;
  }
};

const STEPS: SpotlightStep[] = [
  {
    route: "/",
    badge: "Overview",
    title: "Welcome to NeuroRoute",
    body: "NeuroRoute is an OpenAI-compatible AI gateway that plans a bespoke pathway for every prompt—starting small, verifying the answer, and escalating only when it pays off.",
    hint: "Keyboard: ← / → to move · Esc to exit anytime",
  },
  {
    route: "/",
    target: "site-nav",
    badge: "Navigation",
    title: "Explore Platform, Benchmarks & Docs",
    body: "Inspect the routing architecture in Platform, review measured latency/cost savings in Benchmarks, see RouteShield defenses in Security, and copy 1-line OpenAI SDK code in Developers.",
  },
  {
    route: "/",
    target: "site-demo",
    scroll: true,
    badge: "Pathway Demo",
    title: "Watch Real Routing Pathways Unfold",
    body: "Switch the tabs above (`Easy`, `RAG`, `Math`, `Prompt Injection`) to see NeuroRoute strip hidden routing tricks, estimate P(correct) per tier, verify answers, and minimize token spend.",
  },
  {
    route: "/",
    target: "site-how",
    scroll: true,
    badge: "6-Stage Engine",
    title: "How NeuroRoute Decides Each Step",
    body: "Every request runs through 6 transparent stages: RouteShield screening, P(correct) estimation, Pathway planning, Arithmetic + cross-family verification, Cost-benefit escalation, and Memory.",
  },
  {
    route: "/",
    target: "site-try",
    scroll: true,
    badge: "Live Sandbox",
    title: "Test the Live Gateway — No Sign-Up Required",
    body: "Pick a test prompt (`Easy rewrite`, `Company docs`, `Maths`, or `Reroute attack`) or type your own and press Run. You will see the exact model tier, latency, savings, and rationale.",
    hint: "Press ⌘/Ctrl + Enter inside the prompt box to run",
  },
  {
    route: "/",
    target: "site-byok",
    scroll: true,
    badge: "5 Free Calls + BYOK",
    title: "5 Free Hosted Calls, Then Bring Your Own Key",
    body: "New visitors and accounts get 5 hosted API calls on us. After 5 calls, a flash notification card lets you grab your own free Groq, Google Gemini, or NVIDIA NIM key (`X-BYOK-*`) right inside the site.",
    hint: "BYOK keys stay in your browser localStorage and never consume host credits",
  },
  {
    route: "/",
    target: "site-cat",
    badge: "Docs Assistant",
    title: "Need Help While Exploring?",
    body: "Click Hop in the bottom-right corner anytime to ask questions about model tiers (`T0`–`T3`), routing presets (`eco` / `auto` / `quality`), or API usage.",
  },
  {
    route: "/",
    target: "site-auth",
    badge: "Workspace",
    title: "Step Into the Full Workspace",
    body: "Sign up free (or open the console) to access the interactive Playground, side-by-side Policy Compare, Trace Auditor, Knowledge Base (RAG), Provider Quotas, and API Keys—with an interactive tour waiting inside.",
  },
];

export default function SiteTour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user } = useAuth();
  const scrollTo = useScrollTo();

  const tryNow = useCallback(() => {
    setTimeout(() => scrollTo("#try-title"), 80);
  }, [scrollTo]);

  return (
    <SpotlightTour
      open={open}
      onClose={onClose}
      steps={STEPS}
      storageKey={SITE_TOUR_KEY}
      ariaLabel="Website guided tour"
      startLabel="Take the tour"
      finishLabel={user ? "Open workspace" : "Create free workspace"}
      finishTo={user ? "/app" : "/signup"}
      secondaryFinishLabel="Try live now"
      onSecondaryFinish={tryNow}
    />
  );
}
