import { lazy, Suspense } from "react";
import Nav from "./components/Nav";
import Hero from "./sections/Hero";

// The story, top to bottom: the idea, the problem, the evidence, how it works, proof, safety, the
// comparison, how to adopt it, and the promise. Only the hero is in the first chunk.
const BelowTheFold = lazy(() => import("./sections/BelowTheFold"));

export default function App() {
  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-ink"
      >
        Skip to content
      </a>
      <Nav />
      <main id="main">
        <Hero />
        <Suspense fallback={<div className="min-h-[100dvh]" />}>
          <BelowTheFold />
        </Suspense>
      </main>
    </>
  );
}
