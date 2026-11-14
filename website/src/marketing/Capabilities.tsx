import { Calculator, Database, Eye, FileMagnifyingGlass, Globe, SealCheck, ShieldWarning, Stack, type Icon } from "@phosphor-icons/react";
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { useEffect, useRef, useState } from "react";
import PixelCard from "../components/reactbits/PixelCard";
import { Container } from "../components/ui";
import { useTheme } from "../lib/theme";
import { Heading } from "./HomeSections";

const CARDS: { icon: Icon; name: string; when: string; rule: string }[] = [
  { icon: FileMagnifyingGlass, name: "Retrieval", when: "The request resembles your private documents.", rule: "doc similarity ≥ threshold → retrieve" },
  { icon: Globe, name: "Web search", when: "The answer depends on something recent.", rule: "freshness cues → web_search" },
  { icon: Eye, name: "Vision", when: "The request carries an image.", rule: "image input → tier V, verifier sees the image" },
  { icon: Calculator, name: "Arithmetic audit", when: "The answer shows its working.", rule: "every a + b = c recomputed exactly, one repair" },
  { icon: Stack, name: "Self-consistency", when: "A cheap tier is borderline.", rule: "3 samples at T0 must agree" },
  { icon: SealCheck, name: "Cross-family verifier", when: "The prior is uncertain, or the stakes are high.", rule: "another model family returns score + issues" },
  { icon: ShieldWarning, name: "Guard model", when: "The risk screen flags the prompt.", rule: "Llama Guard second opinion, refusal if severe" },
  { icon: Database, name: "Verified cache", when: "The same question was already answered and checked.", rule: "only confident answers, numbers and names must match" },
];

/** Vertical scroll pans the row sideways while the section stays pinned. */
export default function Capabilities() {
  const wrap = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const { theme } = useTheme();
  const dark = theme === "dark";
  const [distance, setDistance] = useState(0);
  useEffect(() => {
    const measure = () => { if (track.current) setDistance(Math.max(0, track.current.scrollWidth - window.innerWidth)); };
    measure();
    const ro = new ResizeObserver(measure);
    if (track.current) ro.observe(track.current);
    window.addEventListener("resize", measure);
    return () => { ro.disconnect(); window.removeEventListener("resize", measure); };
  }, []);
  const { scrollYProgress } = useScroll({ target: wrap, offset: ["start start", "end end"] });
  const x = useTransform(scrollYProgress, [0, 1], [0, -distance]);
  const pinned = !reduce;

  return (
    <section aria-labelledby="cap-title" className="border-b border-line">
      <div ref={wrap} className={pinned ? "lg:h-[320vh]" : ""}>
        <div className={pinned ? "lg:sticky lg:top-16 lg:flex lg:h-[calc(100dvh-4rem)] lg:flex-col lg:justify-center lg:overflow-hidden" : ""}>
          <Container className="pt-20 lg:pt-0">
            <Heading id="cap-title">A pathway is more than a model choice.</Heading>
            <p className="mt-4 max-w-[58ch] text-lg leading-relaxed text-muted">Eight things the planner can add to a request, and the rule that adds each one.</p>
          </Container>
          <motion.div ref={track} style={pinned ? { x } : undefined}
            className="mt-10 flex gap-4 overflow-x-auto px-5 pb-20 sm:px-8 lg:w-max lg:overflow-visible lg:pb-0 lg:pl-[max(2rem,calc((100vw-1240px)/2+2rem))] lg:pr-[20vw]">
            {CARDS.map((c) => (
              <PixelCard key={c.name} colors={dark ? ["#3d3d39", "#ff6b3d", "#a0a099"] : ["#dededa", "#e8551f", "#bdbdb7"]} gap={7} speed={45} pixelSize={3} glow={0} spotlight={0}
                theme={theme} radius={8} noFocus className="!h-[320px] !w-[300px] shrink-0 !border-line-strong !bg-surface">
              <article className="relative z-[1] flex h-full w-full flex-col justify-between p-6">
                <div>
                  <div className="flex items-center justify-between">
                    <c.icon size={22} className="text-accent-text" />
                    
                  </div>
                  <h3 className="mt-8 text-xl font-medium tracking-tight">{c.name}</h3>
                  <p className="mt-2 leading-relaxed text-muted">{c.when}</p>
                </div>
                <p className="border-t border-line pt-4 font-mono text-xs leading-relaxed text-muted">{c.rule}</p>
              </article>
              </PixelCard>
            ))}
          </motion.div>
        </div>
      </div>
    </section>
  );
}
