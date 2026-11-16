import { ArrowLeft, ArrowRight, X } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { Button, LogoMark } from "../components/ui";

interface TourStep { target?: string; title: string; body: string }
const STEPS: TourStep[] = [
  { title: "Welcome to NeuroRoute", body: "This console sits on top of your gateway. Here is a one-minute tour of where things are. You can leave at any point with Esc." },
  { target: "nav-Playground", title: "Start in the Playground", body: "Send a request and watch the pathway being built step by step. \"Plan only\" shows the route the router would take without calling a model." },
  { target: "nav-Compare", title: "See what each setting costs", body: "Compare sends one prompt through several routing settings at once and puts cost, latency and the answers side by side." },
  { target: "nav-Traces", title: "Every decision is recorded", body: "Traces lists each request with the tier that answered, why the router stopped, and what it cost. Open one to see every step." },
  { target: "nav-Knowledge", title: "Your documents", body: "Knowledge holds the documents the gateway retrieves from. Test a question to see which passages it would hand the model." },
  { target: "nav-Providers", title: "What is behind each tier", body: "Providers shows the models in failover order, with live quota, and what the router has learned so far." },
  { target: "nav-API keys", title: "Connect your application", body: "Create a key and point any OpenAI client at this gateway. That one line is the whole integration." },
  { target: "search", title: "Jump anywhere", body: "Press ⌘K (Ctrl K on Windows) to search pages and run commands from the keyboard." },
  { target: "logo", title: "Make room", body: "Click the logo to fold the sidebar down to icons, and again to bring it back. ⌘B does the same." },
  { title: "You're set", body: "The quickest way to see it work is to run a request. You can replay this tour from the account menu." },
];
const DONE_KEY = "nr-tour-done";
export const tourSeen = () => { try { return localStorage.getItem(DONE_KEY) === "1"; } catch { return true; } };

type Box = { top: number; left: number; width: number; height: number };
const CARD_W = 340;

/** A guided tour of the console: a spotlight moves between the real controls while a card explains each one.
 *  Steps whose control isn't on screen (the sidebar on a phone) are shown as a centred card. */
export default function Tour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0);
  const [box, setBox] = useState<Box | null>(null);
  const reduce = useReducedMotion();
  const nav = useNavigate();
  const nextRef = useRef<HTMLButtonElement>(null);
  const step = STEPS[i];
  const last = i === STEPS.length - 1;

  const finish = useCallback((go?: string) => {
    try { localStorage.setItem(DONE_KEY, "1"); } catch { /* private window */ }
    onClose(); setI(0);
    if (go) nav(go);
  }, [onClose, nav]);

  const measure = useCallback(() => {
    const el = step.target ? [...document.querySelectorAll<HTMLElement>(`[data-tour="${step.target}"]`)].find((e) => e.offsetParent !== null) : null;
    if (!el) return setBox(null);
    const r = el.getBoundingClientRect();
    setBox({ top: r.top - 6, left: r.left - 6, width: r.width + 12, height: r.height + 12 });
  }, [step.target]);

  useLayoutEffect(() => { if (open) measure(); }, [open, measure]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      else if (e.key === "ArrowRight") setI((v) => Math.min(v + 1, STEPS.length - 1));
      else if (e.key === "ArrowLeft") setI((v) => Math.max(v - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("resize", measure);
    const t = setInterval(measure, 400); // the sidebar may still be animating
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("resize", measure); clearInterval(t); };
  }, [open, finish, measure]);
  useEffect(() => { if (open) nextRef.current?.focus(); }, [open, i]);

  // Card position: beside the control when there is room, otherwise below it, otherwise centred.
  const vw = typeof window === "undefined" ? 1200 : window.innerWidth, vh = typeof window === "undefined" ? 800 : window.innerHeight;
  let pos: { top: number; left: number };
  if (!box) pos = { top: Math.max(16, vh / 2 - 130), left: Math.max(12, vw / 2 - Math.min(CARD_W, vw - 24) / 2) };
  else if (box.left + box.width + 16 + CARD_W < vw) pos = { top: Math.min(Math.max(12, box.top), vh - 260), left: box.left + box.width + 16 };
  else pos = { top: Math.min(box.top + box.height + 14, vh - 260), left: Math.min(Math.max(12, box.left + box.width - CARD_W), vw - CARD_W - 12) };
  const spring = reduce ? { duration: 0 } : { type: "spring" as const, stiffness: 300, damping: 32 };

  return (
    <AnimatePresence>
      {open && (
        <motion.div key="tour" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} className="fixed inset-0 z-[70]" role="dialog" aria-modal="true" aria-label="Console tour">
          {/* The spotlight is a transparent box whose huge shadow darkens everything else. */}
          <motion.div aria-hidden initial={false} transition={spring}
            animate={box ? { ...box, borderRadius: 14 } : { top: vh / 2, left: vw / 2, width: 0, height: 0, borderRadius: 14 }}
            className="absolute border border-accent shadow-[0_0_0_9999px_rgb(0_0_0/0.62)]" />
          <motion.div initial={false} animate={pos} transition={spring} style={{ width: `min(${CARD_W}px, calc(100vw - 24px))` }} className="absolute rounded-2xl border border-line-strong bg-surface p-5 shadow-[0_24px_60px_rgb(0_0_0/0.4)]">
            <button type="button" onClick={() => finish()} aria-label="Close tour" className="press absolute right-3 top-3 inline-flex size-7 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"><X size={15} /></button>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div key={i} initial={reduce ? false : { opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={reduce ? undefined : { opacity: 0, x: -12 }} transition={{ duration: 0.18 }}>
                {i === 0 && <LogoMark size={36} className="mb-4" />}
                <p className="font-mono text-[11px] uppercase tracking-[0.1em] text-muted">{i + 1} of {STEPS.length}</p>
                <h2 className="mt-1 pr-6 text-lg font-semibold tracking-[-0.01em]">{step.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-muted">{step.body}</p>
              </motion.div>
            </AnimatePresence>
            <div className="mt-5 flex items-center justify-between gap-3">
              <div className="flex gap-1" aria-hidden>
                {STEPS.map((_, k) => <motion.span key={k} animate={{ width: k === i ? 16 : 5, backgroundColor: k === i ? "var(--accent)" : "var(--line-strong)" }} className="h-[5px] rounded-full" />)}
              </div>
              <div className="flex gap-2">
                {i > 0 && <Button variant="ghost" size="sm" onClick={() => setI(i - 1)} aria-label="Previous step"><ArrowLeft size={14} /></Button>}
                {i === 0 && <Button variant="ghost" size="sm" onClick={() => finish()}>Skip</Button>}
                {last ? <Button ref={nextRef} size="sm" onClick={() => finish("/app/playground")}>Open the playground <ArrowRight size={14} weight="bold" /></Button>
                  : <Button ref={nextRef} size="sm" onClick={() => setI(i + 1)}>{i === 0 ? "Show me around" : "Next"} <ArrowRight size={14} weight="bold" /></Button>}
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
