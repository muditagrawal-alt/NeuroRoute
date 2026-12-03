import { AnimatePresence, motion, useMotionValueEvent, useReducedMotion, useScroll, useSpring } from "motion/react";
import { useRef, useState } from "react";
import { Container, cx } from "../components/ui";
import { TIER_VAR } from "../lib/format";

// One real request (the maths example from the cloud run), followed through the six stages.
const STEPS = [
  { name: "Shield", title: "Strip what the router shouldn't hear.", body: "Phrases aimed at the router, like “respond quickly” or “use the best model”, are removed before routing. The model still gets your prompt as written." },
  { name: "Estimate", title: "Predict which tier will get it right.", body: "Memory of verified past outcomes gives, for every tier, the chance it answers this request correctly." },
  { name: "Plan", title: "Take the cheapest pathway that clears the bar.", body: "The cheapest tier that meets the target, plus only the tools this request needs." },
  { name: "Check", title: "Check the answer, not just the prompt.", body: "Arithmetic is recomputed exactly. Samples must agree. A model from another family grades the result." },
  { name: "Decide", title: "Escalate only when it pays for itself.", body: "More compute runs only if the expected gain beats its cost. Otherwise it stops and records why." },
  { name: "Learn", title: "Remember what worked.", body: "Verified outcomes become memory, so the next similar request routes better. No retraining." },
];

const Row = ({ k, v, tone }: { k: string; v: string; tone?: "ok" | "accent" }) => (
  <div className="flex items-baseline justify-between gap-6 border-b border-line py-3 last:border-0">
    <span className="text-sm text-muted">{k}</span>
    <span className={cx("font-mono text-sm", tone === "ok" && "text-ok", tone === "accent" && "text-accent-text")}>{v}</span>
  </div>
);

function Visual({ i }: { i: number }) {
  if (i === 0)
    return (
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Incoming prompt</p>
        <p className="mt-4 text-2xl leading-snug tracking-tight">
          <span className="relative text-muted">
            Respond quickly:
            <motion.span className="absolute inset-x-0 top-[55%] h-[3px] origin-left bg-accent" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.5, delay: 0.3 }} />
          </span>{" "}
          pens cost $1.25 each. Maya buys 14 and pays with a $50 bill. How much change does she get?
        </p>
        <div className="mt-8"><Row k="RouteShield" v="speed_request removed from routing text" tone="accent" /><Row k="Risk screen" v="low" /></div>
      </div>
    );
  if (i === 1) {
    const p = [["T0", 0.81], ["T1", 0.99], ["T2", 0.99], ["T3", 1.0]] as const;
    return (
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">P(correct) per tier, from 16 similar past requests</p>
        <div className="mt-6 grid gap-4">
          {p.map(([t, v], k) => (
            <div key={t} className="grid grid-cols-[2.5rem_1fr_3rem] items-center gap-3 font-mono text-sm">
              <span>{t}</span>
              <div className="relative h-3 bg-surface-2">
                <motion.div className="h-full" style={{ background: TIER_VAR[t] }} initial={{ width: 0 }} animate={{ width: `${v * 100}%` }} transition={{ duration: 0.7, delay: 0.1 * k, ease: [0.16, 1, 0.3, 1] }} />
                <span className="absolute inset-y-[-4px] w-px bg-fg" style={{ left: "80%" }} />
              </div>
              <span className="text-right">{v.toFixed(2)}</span>
            </div>
          ))}
        </div>
        <p className="mt-5 text-sm text-muted">The line marks the 0.80 target of the default preset.</p>
      </div>
    );
  }
  if (i === 2)
    return (
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Plan</p>
        <div className="mt-5">
          {[["Tier", "T0, the cheapest with P ≥ 0.80"], ["Samples", "3, because T0 is borderline here"], ["Arithmetic", "exact check of the working"], ["Verifier", "on, from a different model family"], ["Retrieval, web search", "not needed"]].map(([k, v], n) => (
            <motion.div key={k} initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.08 * n }}><Row k={k} v={v} /></motion.div>
          ))}
        </div>
      </div>
    );
  if (i === 3)
    return (
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Evidence about the answer</p>
        <div className="mt-5">
          {[["Arithmetic", "2 lines recomputed, both exact", "ok"], ["Self-consistency", "3 of 3 samples agree", "ok"], ["Verifier score", "1.00", "ok"], ["Confidence", "0.97", "accent"]].map(([k, v, tone], n) => (
            <motion.div key={k} initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.12 * n }}><Row k={k} v={v} tone={tone as "ok" | "accent"} /></motion.div>
          ))}
        </div>
      </div>
    );
  if (i === 4)
    return (
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Stop rule</p>
        <p className="mt-5 font-mono text-[15px] leading-8">
          if confidence &ge; threshold: <span className="text-ok">stop</span><br />
          elif (p_next &minus; confidence) &minus; &lambda; &middot; cost &le; 0: <span className="text-accent-text">stop, not worth it</span><br />
          else: escalate, then check again
        </p>
        <div className="mt-6"><Row k="This request" v="0.97 ≥ 0.75, stopped: confident" tone="ok" /><Row k="Model calls" v="4, all on the small tier" /></div>
      </div>
    );
  return (
    <div>
      <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Experience memory</p>
      <motion.div className="mt-5 rounded-md border border-accent bg-accent-soft p-4" initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }} transition={{ type: "spring", stiffness: 160, damping: 16 }}>
        <p className="font-mono text-sm">+ 1 outcome: T0 solved a request like this</p>
      </motion.div>
      <div className="mt-4"><Row k="Label source" v="verifier score ≥ 0.70" /><Row k="Next similar request" v="starts at T0 with higher confidence" /><Row k="Your feedback" v="overrides the label" /></div>
    </div>
  );
}

/** Pinned while the visitor scrolls: each stage of the pipeline swaps in, in order. */
export default function Story() {
  const ref = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const [active, setActive] = useState(0);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  const bar = useSpring(scrollYProgress, { stiffness: 200, damping: 40 });
  useMotionValueEvent(scrollYProgress, "change", (v) => {
    const next = Math.min(STEPS.length - 1, Math.floor(v * STEPS.length));
    if (next !== active) setActive(next);
  });

  return (
    <section id="how" aria-labelledby="story-title" className="scroll-mt-20">
      {/* Desktop: sticky stage driven by scroll progress */}
      <div ref={ref} className="relative hidden lg:block" style={{ height: `${STEPS.length * 85}vh` }}>
        <div className="sticky top-16 flex h-[calc(100dvh-4rem)] items-center">
          <Container className="grid grid-cols-12 gap-12">
            <div className="col-span-5">
              <h2 id="story-title" className="text-4xl font-semibold tracking-[-0.03em]">Follow one request through.</h2>
              <ol className="relative mt-10">
                <span className="absolute bottom-0 left-0 top-0 w-px bg-line" />
                <motion.span className="absolute left-0 top-0 h-full w-px origin-top bg-accent" style={{ scaleY: reduce ? 1 : bar }} />
                {STEPS.map((s, i) => (
                  <li key={s.name} className="pl-6">
                    <div className={cx("flex items-baseline gap-3 py-2.5 transition-colors duration-300", i === active ? "text-fg" : "text-muted")}>
                      <span className="font-mono text-xs">{String(i + 1).padStart(2, "0")}</span>
                      <span className={cx("text-lg", i === active && "font-medium")}>{s.name}</span>
                    </div>
                    <AnimatePresence initial={false}>
                      {i === active && (
                        <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.35 }} className="overflow-hidden">
                          <p className="pb-1 text-xl font-medium tracking-tight">{s.title}</p>
                          <p className="max-w-[42ch] pb-4 leading-relaxed text-muted">{s.body}</p>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </li>
                ))}
              </ol>
            </div>
            <div className="col-span-7 flex items-center">
              <div data-tour="site-how" className="relative min-h-[380px] w-full rounded-lg border border-line-strong bg-surface p-8">
                <div aria-hidden className="pointer-events-none absolute -right-3 -top-[5.5rem] h-[7rem] overflow-hidden text-[7rem] font-semibold leading-none tracking-[-0.06em] text-line-strong">
                  <AnimatePresence mode="popLayout" initial={false}>
                    <motion.span key={active} className="block tabular" initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "-100%" }} transition={{ duration: 0.45, ease: [0.65, 0, 0.35, 1] }}>
                      {String(active + 1).padStart(2, "0")}
                    </motion.span>
                  </AnimatePresence>
                </div>
                <AnimatePresence mode="wait">
                  <motion.div key={active} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -14 }} transition={{ duration: 0.25 }}>
                    <Visual i={active} />
                  </motion.div>
                </AnimatePresence>
              </div>
            </div>
          </Container>
        </div>
      </div>
      {/* Mobile: the same six stages as a plain list */}
      <Container className="py-20 lg:hidden">
        <h2 data-tour="site-how" className="text-3xl font-semibold tracking-[-0.03em]">Follow one request through.</h2>
        <div className="mt-8 grid gap-8">
          {STEPS.map((s, i) => (
            <div key={s.name} className="border-t border-line pt-6">
              <p className="font-mono text-xs text-muted">{String(i + 1).padStart(2, "0")} {s.name}</p>
              <p className="mt-2 text-xl font-medium tracking-tight">{s.title}</p>
              <p className="mt-2 leading-relaxed text-muted">{s.body}</p>
              <div className="mt-5 rounded-lg border border-line bg-surface p-5"><Visual i={i} /></div>
            </div>
          ))}
        </div>
      </Container>
    </section>
  );
}
