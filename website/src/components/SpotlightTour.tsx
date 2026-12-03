import { ArrowLeft, ArrowRight, Compass, X } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { Button, LogoMark, Tag } from "./ui";

export interface SpotlightStep {
  target?: string;
  route?: string;
  scroll?: boolean;
  badge?: string;
  hint?: string;
  title: string;
  body: string;
}

interface Box {
  top: number;
  left: number;
  width: number;
  height: number;
}

const CARD_W = 388;

interface SpotlightTourProps {
  open: boolean;
  onClose: () => void;
  steps: SpotlightStep[];
  storageKey: string;
  ariaLabel: string;
  startLabel?: string;
  finishLabel: string;
  finishTo?: string;
  secondaryFinishLabel?: string;
  onSecondaryFinish?: () => void;
}

function visibleTarget(name?: string): HTMLElement | null {
  if (!name) return null;
  const matches = [...document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)];
  return (
    matches.find((el) => {
      const r = el.getBoundingClientRect();
      return (el.offsetParent !== null || getComputedStyle(el).position === "fixed") && r.width > 0 && r.height > 0;
    }) ?? null
  );
}

function isFixedPositioned(el: HTMLElement): boolean {
  let cur: HTMLElement | null = el;
  while (cur && cur !== document.body) {
    if (getComputedStyle(cur).position === "fixed") return true;
    cur = cur.parentElement;
  }
  return false;
}

/** Guided spotlight tour supporting multi-route workspace navigation, viewport scrolling, and keyboard navigation. */
export default function SpotlightTour({
  open,
  onClose,
  steps,
  storageKey,
  ariaLabel,
  startLabel = "Start tour",
  finishLabel,
  finishTo,
  secondaryFinishLabel,
  onSecondaryFinish,
}: SpotlightTourProps) {
  const [i, setI] = useState(0);
  const [box, setBox] = useState<Box | null>(null);
  const [cardHeight, setCardHeight] = useState(290);
  const reduce = useReducedMotion();
  const nav = useNavigate();
  const { pathname } = useLocation();
  const nextRef = useRef<HTMLButtonElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const scrolledStepRef = useRef<string | null>(null);

  const safeIdx = Math.min(i, Math.max(0, steps.length - 1));
  const step = steps[safeIdx];
  const last = safeIdx === steps.length - 1;

  const markDone = useCallback(() => {
    try {
      localStorage.setItem(storageKey, "1");
    } catch {
      /* private mode */
    }
  }, [storageKey]);

  const finish = useCallback((go?: string) => {
    markDone();
    scrolledStepRef.current = null;
    onClose();
    setI(0);
    if (go) nav(go);
  }, [markDone, onClose, nav]);

  // Navigate automatically when a step teaches a specific workspace route.
  useEffect(() => {
    if (!open || !step?.route || pathname === step.route) return;
    scrolledStepRef.current = null;
    nav(step.route);
  }, [open, step?.route, pathname, nav]);

  const measure = useCallback((allowScroll = false) => {
    if (!open || !step) return;
    if (step.route && pathname !== step.route) {
      setBox(null);
      return;
    }
    const el = visibleTarget(step.target);
    if (!el) {
      setBox(null);
      return;
    }
    const stepKey = `${safeIdx}:${step.target}`;
    const r = el.getBoundingClientRect();
    const fixed = isFixedPositioned(el);
    const outOfView = !fixed && (r.top < 88 || r.bottom > window.innerHeight - 60);
    if (allowScroll && !fixed && (step.scroll || outOfView) && scrolledStepRef.current !== stepKey) {
      scrolledStepRef.current = stepKey;
      el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
    }
    const r2 = el.getBoundingClientRect();
    const pad = 6;
    const clampedTop = Math.max(8, r2.top - pad);
    const maxH = Math.max(36, Math.min(r2.height + pad * 2, window.innerHeight - 16));
    setBox({
      top: clampedTop,
      left: Math.max(8, r2.left - pad),
      width: Math.min(r2.width + pad * 2, window.innerWidth - 16),
      height: maxH,
    });
  }, [open, step, safeIdx, pathname, reduce]);

  useLayoutEffect(() => {
    if (!open) return;
    scrolledStepRef.current = null;
    measure(true);
    if (cardRef.current) setCardHeight(cardRef.current.offsetHeight);
  }, [open, safeIdx, pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      else if (e.key === "ArrowRight") setI((v) => Math.min(v + 1, steps.length - 1));
      else if (e.key === "ArrowLeft") setI((v) => Math.max(v - 1, 0));
    };
    const onMove = () => measure(false);
    window.addEventListener("keydown", onKey);
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    const t = setInterval(() => {
      measure(scrolledStepRef.current !== `${safeIdx}:${step?.target}`);
      if (cardRef.current) setCardHeight(cardRef.current.offsetHeight);
    }, 180);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
      clearInterval(t);
    };
  }, [open, finish, measure, safeIdx, step?.target, steps.length]);

  useEffect(() => {
    if (open) {
      const id = setTimeout(() => nextRef.current?.focus({ preventScroll: true }), 40);
      return () => clearTimeout(id);
    }
  }, [open, safeIdx]);

  const vw = typeof window === "undefined" ? 1200 : window.innerWidth;
  const vh = typeof window === "undefined" ? 800 : window.innerHeight;
  const cardW = Math.min(CARD_W, vw - 24);
  const cardH = Math.min(cardHeight || 290, vh - 24);

  let pos: { top: number; left: number };
  if (!box) {
    pos = { top: Math.max(12, vh / 2 - cardH / 2), left: Math.max(12, vw / 2 - cardW / 2) };
  } else if (box.left + box.width + 16 + cardW <= vw - 12) {
    pos = { top: Math.min(Math.max(12, box.top), vh - cardH - 12), left: box.left + box.width + 16 };
  } else if (box.left - 16 - cardW >= 12) {
    pos = { top: Math.min(Math.max(12, box.top), vh - cardH - 12), left: box.left - 16 - cardW };
  } else if (box.top + box.height + 14 + cardH <= vh - 12) {
    pos = { top: box.top + box.height + 14, left: Math.min(Math.max(12, box.left), vw - cardW - 12) };
  } else if (box.top - 14 - cardH >= 12) {
    pos = { top: box.top - 14 - cardH, left: Math.min(Math.max(12, box.left), vw - cardW - 12) };
  } else {
    pos = { top: Math.max(12, vh - cardH - 16), left: Math.max(12, vw / 2 - cardW / 2) };
  }

  const spring = reduce ? { duration: 0 } : { type: "spring" as const, stiffness: 320, damping: 34 };

  return (
    <AnimatePresence>
      {open && step && (
        <motion.div
          key="spotlight-tour"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-0 z-[70]"
          role="dialog"
          aria-modal="true"
          aria-label={ariaLabel}
        >
          <motion.div
            aria-hidden
            initial={false}
            transition={spring}
            animate={box ? { ...box, borderRadius: 12 } : { top: vh / 2, left: vw / 2, width: 0, height: 0, borderRadius: 12 }}
            className="pointer-events-none absolute border-2 border-accent shadow-[0_0_0_9999px_rgb(0_0_0/0.64)]"
          />
          <motion.div
            ref={cardRef}
            initial={false}
            animate={pos}
            transition={spring}
            style={{ width: cardW }}
            className="absolute rounded-xl border border-line-strong bg-surface p-5 shadow-[0_24px_60px_rgb(0_0_0/0.42)]"
          >
            <button
              type="button"
              onClick={() => finish()}
              aria-label="Close tour"
              className="press absolute right-3 top-3 inline-flex size-7 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg"
            >
              <X size={15} />
            </button>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={safeIdx}
                initial={reduce ? false : { opacity: 0, x: 10 }}
                animate={{ opacity: 1, x: 0 }}
                exit={reduce ? undefined : { opacity: 0, x: -10 }}
                transition={{ duration: 0.16 }}
              >
                {safeIdx === 0 && <LogoMark size={34} className="mb-3" />}
                <div className="flex flex-wrap items-center gap-2 pr-7">
                  <span className="inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-[0.06em] text-muted">
                    <Compass size={12} className="text-accent-text" />
                    Step {safeIdx + 1} of {steps.length}
                  </span>
                  {step.badge && <Tag tone="accent">{step.badge}</Tag>}
                </div>
                <h2 className="mt-1.5 pr-6 text-lg font-semibold tracking-[-0.01em]">{step.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-muted">{step.body}</p>
                {step.hint && (
                  <p className="mt-2.5 rounded-md border border-line bg-bg px-2.5 py-1.5 font-mono text-[11px] text-muted">
                    {step.hint}
                  </p>
                )}
              </motion.div>
            </AnimatePresence>
            <div className="mt-4 flex gap-1" aria-hidden>
              {steps.map((_, k) => (
                <motion.span
                  key={k}
                  animate={{ flexGrow: k === safeIdx ? 3 : 1, backgroundColor: k <= safeIdx ? "var(--accent)" : "var(--line-strong)" }}
                  className="h-[3px] basis-0 rounded-full"
                />
              ))}
            </div>
            <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
              <Button variant="ghost" size="sm" onClick={() => finish()}>
                {last ? "Done" : "Skip"}
              </Button>
              <div className="flex flex-wrap items-center justify-end gap-2">
                {safeIdx > 0 && (
                  <Button variant="secondary" size="sm" onClick={() => setI(safeIdx - 1)} aria-label="Previous step">
                    <ArrowLeft size={14} /> Back
                  </Button>
                )}
                {last && secondaryFinishLabel && onSecondaryFinish && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      markDone();
                      scrolledStepRef.current = null;
                      onClose();
                      setI(0);
                      onSecondaryFinish();
                    }}
                  >
                    {secondaryFinishLabel}
                  </Button>
                )}
                {last ? (
                  <Button ref={nextRef} size="sm" onClick={() => finish(finishTo)}>
                    {finishLabel} <ArrowRight size={14} weight="bold" />
                  </Button>
                ) : (
                  <Button ref={nextRef} size="sm" onClick={() => setI(safeIdx + 1)}>
                    {safeIdx === 0 ? startLabel : "Next"} <ArrowRight size={14} weight="bold" />
                  </Button>
                )}
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
