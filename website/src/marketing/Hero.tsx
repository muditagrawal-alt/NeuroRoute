import { ArrowRight } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { useEffect, useRef, useState } from "react";
import PathwayGraph from "../components/PathwayGraph";
import Dither from "../components/reactbits/Dither";
import SplitText from "../components/reactbits/SplitText";
import TextType from "../components/reactbits/TextType";
import { Container, cx, LinkButton } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { demoAt, DEMOS } from "./demo";

/** Replays real traces: the prompt is typed, the plan appears, then each step lands in turn. */
function LiveDemo() {
  const reduce = useReducedMotion();
  const [idx, setIdx] = useState(0);
  const [n, setN] = useState(reduce ? 99 : -2); // -2 typing, -1 planning, 0.. steps arrived
  const [auto, setAuto] = useState(!reduce);
  const demo = DEMOS[idx];

  useEffect(() => {
    if (reduce) return;
    const total = demo.final.steps.length;
    const wait = n === -2 ? 600 + demo.prompt.length * 22 : n === -1 ? 500 : n < total ? 520 : 3600;
    const t = setTimeout(() => {
      if (n < total) setN(n + 1);
      else if (auto) { setIdx((i) => (i + 1) % DEMOS.length); setN(-2); }
    }, wait);
    return () => clearTimeout(t);
  }, [n, idx, auto, reduce, demo]);

  const pick = (i: number) => { setAuto(false); setIdx(i); setN(reduce ? 99 : -2); };
  const state = demoAt(demo, n);
  const done = n >= demo.final.steps.length;

  return (
    <div data-tour="site-demo" className="overflow-hidden rounded-lg border border-line-strong bg-surface">
      <div role="tablist" aria-label="Example requests" className="flex overflow-x-auto border-b border-line">
        {DEMOS.map((d, i) => (
          <button key={d.label} role="tab" aria-selected={i === idx} onClick={() => pick(i)}
            className={cx("relative h-11 shrink-0 px-4 text-[13px] transition-colors", i === idx ? "text-fg" : "text-muted hover:text-fg")}>
            {d.label}
            {i === idx && <motion.span layoutId="demo-tab" className="absolute inset-x-0 bottom-0 h-0.5 bg-accent" />}
          </button>
        ))}
      </div>
      <div className="border-b border-line px-5 py-4">
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Request</p>
        <p className="mt-2 min-h-[3.2em] text-[15px] leading-relaxed">
          {reduce ? demo.prompt : <TextType as="span" key={idx} text={demo.prompt} typingSpeed={22} loop={false} showCursor={n === -2} cursorStyle="bar" cursorColor="var(--accent)" />}
        </p>
      </div>
      <div className="overflow-x-auto px-5 py-4"><PathwayGraph state={state} /></div>
      <div className="flex min-h-14 items-center justify-between gap-4 border-t border-line px-5 py-3 text-[13px]">
        <AnimatePresence mode="wait">
          <motion.p key={done ? `${idx}-done` : `${idx}-run`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="text-muted">
            {done ? demo.note : n === -2 ? "Receiving request" : n === -1 ? "Planning the pathway" : "Running"}
          </motion.p>
        </AnimatePresence>
        <p className="shrink-0 font-mono text-xs text-muted">{done ? `${demo.total} total` : ""}</p>
      </div>
    </div>
  );
}

export default function Hero() {
  const { theme } = useTheme();
  const { user } = useAuth();
  const reduce = useReducedMotion();
  const ref = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  // The headline drifts up and thins out while the wave field lags behind: three depths, one scroll.
  const headY = useTransform(scrollYProgress, [0, 1], [0, -140]);
  const headOpacity = useTransform(scrollYProgress, [0, 0.55], [1, 0]);
  const fieldY = useTransform(scrollYProgress, [0, 1], [0, 120]);
  const demoY = useTransform(scrollYProgress, [0, 1], [0, -60]);
  const dark = theme === "dark";
  return (
    <section ref={ref} className="relative overflow-hidden">
      <Container className="relative pb-0 pt-16 lg:pt-20">
        <motion.div style={reduce ? undefined : { y: headY, opacity: headOpacity }}>
          <p className="mb-6 font-mono text-xs uppercase tracking-[0.14em] text-accent-text">Inference gateway</p>
          <h1 className="sr-only">Stop sending every request to your biggest model.</h1>
          <div aria-hidden className="text-[clamp(2.5rem,6.3vw,6rem)] font-semibold leading-[0.98] tracking-[-0.045em]">
            <SplitText text="Stop sending every request to your biggest model." splitType="chars" delay={14} duration={0.9} ease="power4.out"
              from={{ opacity: 0, y: 70, rotateX: -70 }} to={{ opacity: 1, y: 0, rotateX: 0 }} textAlign="left" tag="p" trigger="load" />
          </div>
          <div className="mt-8 grid grid-cols-1 items-end gap-6 md:grid-cols-12">
            <motion.p initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.9, duration: 0.7 }}
              className="max-w-[46ch] text-lg leading-relaxed text-muted md:col-span-6">
              NeuroRoute plans a pathway for each request, checks the answer, and escalates only when it pays off. One line to adopt.
            </motion.p>
            <motion.div initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1.05, duration: 0.7 }} className="flex flex-wrap gap-3 md:col-span-6 md:justify-end">
              <LinkButton to={user ? "/app" : "/signup"} size="lg">{user ? "Open console" : "Start free"} <ArrowRight size={16} weight="bold" /></LinkButton>
              <LinkButton to="/benchmarks" variant="secondary" size="lg">See the benchmarks</LinkButton>
            </motion.div>
          </div>
        </motion.div>
      </Container>
      {/* A field of dithered waves: many possible paths, rendered in two flat colours. The demo sits on it. */}
      <div className="relative mt-14">
        <motion.div aria-hidden className="absolute inset-x-0 -top-10 bottom-[-120px]" style={reduce ? undefined : { y: fieldY }}>
          <Dither waveColor={dark ? "#ff6b3d" : "#e8551f"} backgroundColor={dark ? "#0b0b0a" : "#f7f7f5"} colorNum={4} pixelSize={3}
            palette={dark ? ["#0b0b0a", "#3a1a0e", "#a8431c", "#ff6b3d"] : ["#f7f7f5", "#f6d9cc", "#f0a685", "#e8551f"]}
            waveSpeed={0.035} waveFrequency={2.6} waveAmplitude={0.34} enableMouseInteraction mouseRadius={0.9} disableAnimation={!!reduce} />
        </motion.div>
        <Container className="relative pb-20 pt-14 md:pb-28 md:pt-20">
          <motion.div className="mx-auto max-w-4xl" style={reduce ? undefined : { y: demoY }}
            initial={reduce ? false : { opacity: 0, y: 60, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ delay: 0.5, duration: 1, ease: [0.16, 1, 0.3, 1] }}>
            <LiveDemo />
          </motion.div>
        </Container>
      </div>
    </section>
  );
}
