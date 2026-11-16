import { motion, useReducedMotion, type HTMLMotionProps } from "motion/react";
import { forwardRef, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router";
import { TIER_VAR } from "../lib/format";

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

export const LOGO = { chosen: "M9.5 16C17 16 14.5 8.5 22.5 8.5", other: "M9.5 16C17 16 14.5 23.5 22.5 23.5" };

/** The mark: a request entering on the left and being routed to one of two destinations. It never sits
 *  still: a packet keeps travelling the chosen lane and the destination node answers each arrival. Hovering
 *  the mark (or any parent with the `group` class) tips the tile. */
export function LogoMark({ size = 24, className = "" }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} fill="none" aria-hidden className={cx("logo-mark shrink-0", className)}>
      <rect width="32" height="32" rx="9" fill="var(--accent)" />
      <path d={LOGO.other} pathLength={1} className="logo-lane" stroke="var(--accent-ink)" strokeOpacity="0.36" strokeWidth="2.6" strokeLinecap="round" />
      <path d={LOGO.chosen} pathLength={1} className="logo-lane" stroke="var(--accent-ink)" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="22.5" cy="23.5" r="2.5" fill="var(--accent)" stroke="var(--accent-ink)" strokeOpacity="0.36" strokeWidth="1.8" />
      <circle cx="9.5" cy="16" r="3.1" fill="var(--accent-ink)" />
      <circle cx="22.5" cy="8.5" r="3.3" className="logo-node" fill="var(--accent-ink)" />
      <circle r="1.7" fill="#fff" opacity="0" className="logo-packet">
        <animateMotion dur="2.6s" repeatCount="indefinite" path={LOGO.chosen} keyPoints="0;1;1" keyTimes="0;0.42;1" calcMode="spline" keySplines="0.6 0 0.4 1;0 0 1 1" />
        <animate attributeName="opacity" dur="2.6s" repeatCount="indefinite" values="0;1;1;0;0" keyTimes="0;0.06;0.36;0.44;1" />
      </circle>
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
    <section className={cx("rounded-xl border border-line bg-surface", className)}>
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

const SNAP = { type: "spring", stiffness: 650, damping: 30 } as const;

/** On/off switch. The knob springs across and squashes while pressed. */
export function Switch({ on, onChange, label, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <motion.button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={() => onChange(!on)} whileTap="press"
      className={cx("flex h-6 w-11 shrink-0 items-center rounded-full border p-0.5 transition-colors disabled:opacity-60", on ? "justify-end border-accent bg-accent" : "justify-start border-line-strong bg-surface-2")}>
      <motion.span layout transition={SNAP} variants={{ press: { width: 24 } }} className={cx("h-[18px] w-[18px] rounded-full", on ? "bg-accent-ink" : "bg-muted")} />
    </motion.button>
  );
}

/** One-of-many choice with a thumb that slides to the selection. */
export function Segmented<T extends string>({ value, onChange, items, label }: { value: T; onChange: (v: T) => void; items: readonly (T | { id: T; label: string })[]; label: string }) {
  const opts = items.map((i) => (typeof i === "string" ? { id: i, label: i } : i));
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-[10px] border border-line-strong bg-bg p-0.5">
      {opts.map((o) => (
        <motion.button key={o.id} type="button" role="radio" aria-checked={value === o.id} onClick={() => onChange(o.id)} whileTap={{ scale: 0.94 }}
          className={cx("relative h-7 whitespace-nowrap rounded-lg px-3 text-sm transition-colors", value === o.id ? "text-bg" : "text-muted hover:text-fg")}>
          {value === o.id && <motion.span layoutId={`seg-${label}`} transition={SNAP} className="absolute inset-0 rounded-lg bg-fg" />}
          <span className="relative">{o.label}</span>
        </motion.button>
      ))}
    </div>
  );
}

/** The account's profile picture: the Gravatar registered for its email (the gateway sends only a hash of
 *  the address), or its initial when there is none. */
export function Avatar({ user, size = 28, className = "" }: { user: { name: string; email: string; avatar?: string | null }; size?: number; className?: string }) {
  const [failed, setFailed] = useState(false);
  const box = { width: size, height: size };
  if (user.avatar && !failed) {
    return <img src={`https://www.gravatar.com/avatar/${user.avatar}?s=${size * 3}&d=404`} alt="" referrerPolicy="no-referrer" onError={() => setFailed(true)} style={box} className={cx("shrink-0 rounded-lg object-cover", className)} />;
  }
  return <span style={{ ...box, fontSize: Math.round(size * 0.43) }} className={cx("inline-flex shrink-0 items-center justify-center rounded-lg bg-fg font-mono font-medium uppercase text-bg", className)}>{(user.name || user.email)[0]}</span>;
}
