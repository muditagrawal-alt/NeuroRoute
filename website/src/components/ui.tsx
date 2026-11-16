import { motion, useReducedMotion, type HTMLMotionProps } from "motion/react";
import { forwardRef, type InputHTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router";
import { TIER_VAR } from "../lib/format";

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

const ROUTE = "M9 23V9l14 14V9";

/** The mark: an N drawn as one route between two nodes. It draws itself in once; hovering the mark (or any
 *  parent with the `group` class) sends a pulse along the route to the destination node. */
export function LogoMark({ size = 24, className = "" }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} fill="none" aria-hidden className={cx("logo-mark shrink-0", className)}>
      <path d={ROUTE} pathLength={1} className="logo-route" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d={ROUTE} pathLength={1} className="logo-pulse" stroke="var(--accent)" strokeWidth="3.4" strokeLinejoin="round" />
      <circle cx="23" cy="9" r="4.2" className="logo-node" fill="var(--accent)" stroke="var(--bg)" strokeWidth="1.6" />
    </svg>
  );
}

export function Logo({ className = "", size = 24 }: { className?: string; size?: number }) {
  return (
    <span className={cx("group inline-flex items-center gap-2 text-[15px] font-semibold tracking-tight", className)}>
      <LogoMark size={size} />
      NeuroRoute
    </span>
  );
}

const BTN = "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors duration-150 disabled:pointer-events-none disabled:opacity-50";
const SIZES = { sm: "h-8 px-3", md: "h-10 px-4", lg: "h-12 px-6 text-[15px]" };
const LOOKS = {
  primary: "bg-accent text-accent-ink hover:bg-accent-hover",
  secondary: "border border-line-strong bg-surface text-fg hover:bg-surface-2",
  ghost: "text-muted hover:bg-surface-2 hover:text-fg",
  danger: "border border-line-strong text-danger hover:bg-surface-2",
};
type Look = keyof typeof LOOKS;
type Size = keyof typeof SIZES;

const PRESS = { type: "spring", stiffness: 700, damping: 28 } as const;

/** Buttons give under the pointer: a spring press on click, a slight lift on hover. */
export const Button = forwardRef<HTMLButtonElement, Omit<HTMLMotionProps<"button">, "children"> & { variant?: Look; size?: Size; className?: string; children?: ReactNode }>(
  function Button({ variant = "primary", size = "md", className, ...rest }, ref) {
    return <motion.button ref={ref} whileTap={{ scale: 0.95 }} whileHover={{ y: -1 }} transition={PRESS} className={cx(BTN, SIZES[size], LOOKS[variant], className)} {...rest} />;
  },
);

export function LinkButton({ to, children, variant = "primary", size = "md", className }: {
  to: string; children: ReactNode; variant?: Look; size?: Size; className?: string;
}) {
  const cls = cx(BTN, "press", SIZES[size], LOOKS[variant], className);
  return to.startsWith("http") || to === "/docs" ? <a href={to} className={cls}>{children}</a> : <Link to={to} className={cls}>{children}</Link>;
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...rest }, ref) {
  return (
    <input
      ref={ref}
      className={cx("h-10 w-full rounded-md border border-line-strong bg-surface px-3 text-sm text-fg placeholder:text-muted/70 focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent", className)}
      {...rest}
    />
  );
});

export function Field({ label, htmlFor, hint, error, children }: { label: string; htmlFor: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <div className="grid gap-2">
      <label htmlFor={htmlFor} className="text-sm font-medium">{label}</label>
      {children}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : hint ? <p className="text-sm text-muted">{hint}</p> : null}
    </div>
  );
}

export function TierTag({ tier }: { tier?: string | null }) {
  if (!tier) return <span className="text-muted">–</span>;
  return (
    <span className="inline-flex items-center gap-1.5 font-mono text-xs font-medium">
      <span className="size-2 rounded-[2px]" style={{ background: TIER_VAR[tier] ?? "var(--series-muted)" }} />
      {tier}
    </span>
  );
}

export function Tag({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "ok" | "warn" | "danger" | "accent" }) {
  const tones = { neutral: "border-line text-muted", ok: "border-ok/40 text-ok", warn: "border-warn/40 text-warn", danger: "border-danger/40 text-danger", accent: "border-accent/50 text-accent-text" };
  return <span className={cx("inline-flex items-center gap-1 rounded-[4px] border px-1.5 py-0.5 text-xs", tones[tone])}>{children}</span>;
}

export function Panel({ title, action, children, className = "", bodyClass = "p-5" }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={cx("rounded-lg border border-line bg-surface", className)}>
      {(title || action) && (
        <header className="flex min-h-12 items-center justify-between gap-3 border-b border-line px-5">
          <h2 className="text-sm font-medium">{title}</h2>
          {action}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={cx("pulse rounded bg-surface-2", className)} />;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-12 text-center">
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-[46ch] text-sm text-muted">{children}</div>}
    </div>
  );
}

/** Underlined tabs (docked to their rule, never floating). */
export function Tabs<T extends string>({ value, onChange, items, label }: { value: T; onChange: (v: T) => void; items: { id: T; label: string }[]; label: string }) {
  return (
    <div role="tablist" aria-label={label} className="flex gap-6 border-b border-line">
      {items.map((it) => (
        <button
          key={it.id}
          role="tab"
          aria-selected={value === it.id}
          onClick={() => onChange(it.id)}
          className={cx("relative -mb-px h-10 whitespace-nowrap text-sm transition-colors", value === it.id ? "text-fg" : "text-muted hover:text-fg")}
        >
          {it.label}
          {value === it.id && <motion.span layoutId={`tab-${label}`} className="absolute inset-x-0 bottom-0 h-0.5 bg-accent" transition={{ type: "spring", stiffness: 500, damping: 40 }} />}
        </button>
      ))}
    </div>
  );
}

export function Reveal({ children, delay = 0, className = "", y = 20 }: { children: ReactNode; delay?: number; className?: string; y?: number }) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.2 }}
      transition={{ duration: 0.6, delay, ease: [0.16, 1, 0.3, 1] }}
    >
      {children}
    </motion.div>
  );
}

export function Container({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={cx("mx-auto w-full max-w-[1240px] px-5 sm:px-8", className)}>{children}</div>;
}
