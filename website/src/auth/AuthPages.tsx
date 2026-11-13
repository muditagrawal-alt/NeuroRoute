import { ArrowRight, Check } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { Button, Field, Input, Logo } from "../components/ui";
import { ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { headline } from "../lib/bench";
import { fmtPct } from "../lib/format";

function Shell({ title, sub, children, alt }: { title: string; sub: string; children: React.ReactNode; alt: React.ReactNode }) {
  const h = headline("cloud");
  return (
    <div className="grid grid-cols-1 min-h-[100dvh] lg:grid-cols-2">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <Link to="/" aria-label="NeuroRoute home"><Logo /></Link>
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }} className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-3xl font-semibold tracking-[-0.03em]">{title}</h1>
          <p className="mt-2 text-muted">{sub}</p>
          <div className="mt-8">{children}</div>
          <p className="mt-6 text-sm text-muted">{alt}</p>
        </motion.div>
      </div>
      <aside className="hidden border-l border-line bg-surface lg:flex lg:flex-col lg:justify-center lg:px-16">
        <p className="max-w-[18ch] text-4xl font-semibold leading-[1.1] tracking-[-0.03em]">Plan the pathway. Check the answer. Stop when it&rsquo;s enough.</p>
        <ul className="mt-10 grid max-w-md gap-4">
          {[`${fmtPct(h.quality.accuracy)} accuracy with the quality preset on our benchmark`, `${h.costCut}% lower cost per correct answer than always retrieving, using the large model and verifying`, "Every decision recorded: pathway, confidence, cost and why it stopped"].map((t) => (
            <li key={t} className="flex gap-3 border-t border-line pt-4 text-muted"><Check size={18} weight="bold" className="mt-0.5 shrink-0 text-accent-text" />{t}</li>
          ))}
        </ul>
      </aside>
    </div>
  );
}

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
  const { user, loading, signup } = useAuth();
  const [name, setName] = useState(""), [email, setEmail] = useState(""), [password, setPassword] = useState("");
  const f = useAuthForm(() => signup(name, email, password));
  if (!loading && user) return <Navigate to="/app" replace />;
  const short = password.length > 0 && password.length < 8;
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
