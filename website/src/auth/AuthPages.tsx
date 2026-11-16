import { ArrowRight, Check } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { Button, Field, Input, Logo } from "../components/ui";
import { ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { headline } from "../lib/bench";
import { fmtPct } from "../lib/format";
import { useTheme } from "../lib/theme";
import Waves from "../components/reactbits/Waves";

/** Lines of the background: the theme's rule colour, with the accent where the pointer bends them. */
function Field2() {
  const { theme } = useTheme();
  const reduce = useReducedMotion();
  const dark = theme === "dark";
  return (
    <div aria-hidden className="fixed inset-0">
      <Waves lineColor={dark ? "#3d3d39" : "#c9c9c3"} accentColor={dark ? "#ff6b3d" : "#e8551f"} backgroundColor="transparent"
        spacing={14} lineWidth={1.1} amplitude={38} rotation={-18} speed={0.6} mouseRadius={220} paused={!!reduce} intro={!reduce} />
    </div>
  );
}

function Shell({ title, sub, children, alt }: { title: string; sub: string; children: React.ReactNode; alt: React.ReactNode }) {
  const h = headline("cloud");
  const points = [`${fmtPct(h.quality.accuracy)} accuracy with the quality preset on our benchmark`, `${h.costCut}% lower cost per correct answer than always retrieving, using the large model and verifying`, "Every decision recorded: pathway, confidence, cost and why it stopped"];
  return (
    <div className="relative min-h-[100dvh] overflow-hidden">
      <Field2 />
      <div className="relative grid min-h-[100dvh] grid-cols-1 lg:grid-cols-[minmax(0,520px)_1fr]">
        <div className="flex flex-col p-4 sm:p-6">
          <motion.div initial={{ opacity: 0, y: 24, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
            className="flex flex-1 flex-col rounded-xl border border-line-strong bg-surface px-6 py-7 shadow-[0_24px_60px_rgb(0_0_0/0.18)] sm:px-10">
            <Link to="/" aria-label="NeuroRoute home" className="group self-start rounded-md"><Logo /></Link>
            <motion.div initial="hidden" animate="show" variants={{ show: { transition: { staggerChildren: 0.07, delayChildren: 0.15 } } }} className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
              <motion.h1 variants={RISE} className="text-3xl font-semibold tracking-[-0.03em]">{title}</motion.h1>
              <motion.p variants={RISE} className="mt-2 text-muted">{sub}</motion.p>
              <motion.div variants={RISE} className="mt-8">{children}</motion.div>
              <motion.p variants={RISE} className="mt-6 text-sm text-muted">{alt}</motion.p>
            </motion.div>
          </motion.div>
        </div>
        <aside className="pointer-events-none hidden flex-col justify-center px-16 lg:flex">
          <motion.p initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, delay: 0.3, ease: [0.16, 1, 0.3, 1] }} className="max-w-[16ch] text-5xl font-semibold leading-[1.05] tracking-[-0.035em]">Plan the pathway. Check the answer. Stop when it&rsquo;s enough.</motion.p>
          <ul className="mt-10 grid max-w-md gap-3">
            {points.map((t, i) => (
              <motion.li key={t} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.6, delay: 0.55 + i * 0.12, ease: [0.16, 1, 0.3, 1] }} className="flex gap-3 rounded-lg border border-line bg-bg p-4 text-sm text-muted"><Check size={17} weight="bold" className="mt-0.5 shrink-0 text-accent-text" />{t}</motion.li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  );
}

const RISE = { hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: [0.16, 1, 0.3, 1] as const } } };

function useAuthForm(run: () => Promise<void>) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const nav = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(""); setBusy(true);
    try { await run(); nav(from ?? "/app", { replace: true }); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Something went wrong. Try again."); }
    finally { setBusy(false); }
  };
  return { error, busy, submit };
}

export function Login() {
  const { user, loading, login } = useAuth();
  const [email, setEmail] = useState(""), [password, setPassword] = useState("");
  const f = useAuthForm(() => login(email, password));
  if (!loading && user) return <Navigate to="/app" replace />;
  return (
    <Shell title="Sign in" sub="Welcome back." alt={<>New here? <Link to="/signup" className="text-fg underline underline-offset-4">Create an account</Link></>}>
      <form onSubmit={f.submit} className="grid gap-5" noValidate>
        <Field label="Email" htmlFor="email"><Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password" htmlFor="password" error={f.error}><Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" size="lg" disabled={f.busy || !email || !password}>{f.busy ? "Signing in" : "Sign in"} <ArrowRight size={16} weight="bold" /></Button>
      </form>
    </Shell>
  );
}

export function Signup() {
  const { user, loading, signup, signupOpen } = useAuth();
  const [name, setName] = useState(""), [email, setEmail] = useState(""), [password, setPassword] = useState("");
  const f = useAuthForm(() => signup(name, email, password));
  if (!loading && user) return <Navigate to="/app" replace />;
  const short = password.length > 0 && password.length < 8;
  if (!loading && !signupOpen) return (
    <Shell title="Sign-ups are closed" sub="This deployment isn't taking new accounts right now. Ask its administrator to add you." alt={<>Already have an account? <Link to="/login" className="text-fg underline underline-offset-4">Sign in</Link></>}>
      <Link to="/" className="text-sm underline underline-offset-4">Back to the website</Link>
    </Shell>
  );
  return (
    <Shell title="Create your account" sub="Free. No card." alt={<>Already have an account? <Link to="/login" className="text-fg underline underline-offset-4">Sign in</Link></>}>
      <form onSubmit={f.submit} className="grid gap-5" noValidate>
        <Field label="Name" htmlFor="name"><Input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Work email" htmlFor="email"><Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password" htmlFor="password" hint="At least 8 characters." error={f.error || (short ? "Use at least 8 characters." : undefined)}>
          <Input id="password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" size="lg" disabled={f.busy || !email || password.length < 8}>{f.busy ? "Creating account" : "Create account"} <ArrowRight size={16} weight="bold" /></Button>
      </form>
    </Shell>
  );
}
