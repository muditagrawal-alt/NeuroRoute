import { ArrowRight, ArrowUp, X } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import Cat from "./Cat";
import { ask, STARTERS, type Reply } from "./engine";

interface Msg { from: "you" | "hop"; text: string; reply?: Reply }
const HELLO: Msg = { from: "hop", text: "Hi, I'm Hop. Ask me anything about NeuroRoute, in your own words.", reply: { text: "", related: STARTERS } };

/** Reveals an answer a few characters at a time, so it reads as being said rather than pasted. */
function Typed({ text, onDone }: { text: string; onDone: () => void }) {
  const [n, setN] = useState(() => (window.matchMedia("(prefers-reduced-motion: reduce)").matches ? text.length : 0));
  useEffect(() => {
    if (n >= text.length) { onDone(); return; }
    const t = setTimeout(() => setN((v) => Math.min(text.length, v + 3)), 12);
    return () => clearTimeout(t);
  }, [n, text]); // eslint-disable-line react-hooks/exhaustive-deps
  return <>{text.slice(0, n)}</>;
}

export default function CatChat({ onClose }: { onClose: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([HELLO]);
  const [draft, setDraft] = useState("");
  const [thinking, setThinking] = useState(false);
  const [settled, setSettled] = useState(0); // messages whose typing has finished
  const topic = useRef<string | undefined>(undefined);
  const list = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => { input.current?.focus(); }, []);
  useEffect(() => { const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); }; window.addEventListener("keydown", onKey); return () => window.removeEventListener("keydown", onKey); }, [onClose]);
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }); }, [msgs, thinking, settled]);

  const send = (text: string) => {
    const q = text.trim();
    if (!q || thinking) return;
    setDraft(""); setMsgs((m) => [...m, { from: "you", text: q }]); setThinking(true);
    // The search itself takes well under a millisecond; the pause is only so the reply doesn't feel abrupt.
    setTimeout(() => {
      const reply = ask(q, topic.current);
      if (reply.topic) topic.current = reply.topic;
      setMsgs((m) => [...m, { from: "hop", text: reply.text, reply }]); setThinking(false);
    }, 380);
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(draft); };

  return (
    <motion.div role="dialog" aria-label="Ask Hop about NeuroRoute" data-lenis-prevent
      initial={{ opacity: 0, y: 24, scale: 0.94 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 16, scale: 0.96 }} transition={{ type: "spring", stiffness: 380, damping: 30 }}
      style={{ transformOrigin: "100% 100%" }}
      className="fixed inset-x-3 bottom-3 z-50 flex h-[min(560px,calc(100dvh-24px))] flex-col overflow-hidden rounded-2xl border border-line-strong bg-surface shadow-[0_24px_60px_rgb(0_0_0/0.35)] sm:inset-x-auto sm:bottom-5 sm:right-5 sm:w-[380px]">
      <header className="flex items-center gap-3 border-b border-line px-4 py-3">
        <Cat size={38} thinking={thinking} />
        <div className="min-w-0 flex-1"><p className="font-semibold leading-tight">Hop</p><p className="truncate text-xs text-muted">Knows NeuroRoute. Runs in your browser.</p></div>
        <button type="button" onClick={onClose} aria-label="Close chat" className="press inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"><X size={16} /></button>
      </header>
      <div ref={list} className="flex-1 overflow-y-auto overscroll-contain px-4 py-4" aria-live="polite">
        <div className="grid gap-3">
          {msgs.map((m, i) => m.from === "you" ? (
            <motion.p key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="ml-10 justify-self-end rounded-2xl rounded-br-md bg-fg px-3.5 py-2 text-sm text-bg">{m.text}</motion.p>
          ) : (
            <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mr-6">
              <p className="whitespace-pre-wrap rounded-2xl rounded-bl-md border border-line px-3.5 py-2.5 text-sm leading-relaxed">
                {i === msgs.length - 1 && i > 0 ? <Typed text={m.text} onDone={() => setSettled(i)} /> : m.text}
              </p>
              {(i < msgs.length - 1 || settled >= i || i === 0) && m.reply && (
                <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-2 flex flex-wrap gap-1.5">
                  {m.reply.link && <Link to={m.reply.link[1]} onClick={onClose} className="press inline-flex items-center gap-1 rounded-lg bg-accent px-2.5 py-1 text-xs font-medium text-accent-ink">{m.reply.link[0]} <ArrowRight size={12} weight="bold" /></Link>}
                  {i === msgs.length - 1 && m.reply.related.map((r) => <button key={r} type="button" onClick={() => send(r)} className="press rounded-lg border border-line-strong px-2.5 py-1 text-xs text-muted hover:text-fg">{r}</button>)}
                </motion.div>
              )}
            </motion.div>
          ))}
          {thinking && <div className="flex w-14 items-center justify-center gap-1 rounded-2xl rounded-bl-md border border-line py-3" aria-label="Hop is thinking">{[0, 1, 2].map((d) => <motion.span key={d} animate={{ y: [0, -4, 0] }} transition={{ duration: 0.6, repeat: Infinity, delay: d * 0.12 }} className="size-1.5 rounded-full bg-muted" />)}</div>}
        </div>
      </div>
      <form onSubmit={submit} className="flex items-center gap-2 border-t border-line p-3">
        <label htmlFor="hop-input" className="sr-only">Your question</label>
        <input id="hop-input" ref={input} value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={300} autoComplete="off" placeholder="Ask about pricing, security, benchmarks…"
          className="h-10 min-w-0 flex-1 rounded-xl border border-line-strong bg-bg px-3 text-sm outline-none placeholder:text-muted focus:border-accent" />
        <motion.button type="submit" disabled={!draft.trim() || thinking} aria-label="Send" whileTap={{ scale: 0.9 }} className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-ink disabled:opacity-40"><ArrowUp size={17} weight="bold" /></motion.button>
      </form>
    </motion.div>
  );
}
