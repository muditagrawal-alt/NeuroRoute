import { ArrowRight, Play } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router";
import { Button, cx, Panel, Tag, TierTag } from "../components/ui";
import { api, ApiError, type Summary } from "../lib/api";
import { useByok } from "../lib/byok";
import { fmtMs, fmtUsd, STOP_LABEL } from "../lib/format";
import { PageTitle } from "./Layout";
import { Answer, SAMPLES } from "./Playground";

const OPTIONS = [
  { id: "eco", label: "eco", model: "neuroroute/eco", note: "cheapest pathway that clears a lower bar" },
  { id: "auto", label: "auto", model: "neuroroute/auto", note: "the default balance" },
  { id: "quality", label: "quality", model: "neuroroute/quality", note: "verifies more, escalates sooner" },
  { id: "T0", label: "always T0", model: "neuroroute/tier/T0", note: "small model, no routing" },
  { id: "T2", label: "always T2", model: "neuroroute/tier/T2", note: "large model, no routing" },
] as const;
type Id = (typeof OPTIONS)[number]["id"];
interface Result { state: "running" | "done" | "error"; answer?: string; s?: Summary; error?: string }

/** The same prompt through several routing settings at once, side by side. */
export default function Compare() {
  const { hasKeys, freeCalls, openFlash } = useByok();
  const [prompt, setPrompt] = useState(SAMPLES[2]?.[1] ?? SAMPLES[0][1]);
  const [picked, setPicked] = useState<Id[]>(["eco", "auto", "quality"]);
  const [results, setResults] = useState<Partial<Record<Id, Result>>>({});
  const running = Object.values(results).some((r) => r?.state === "running");

  const toggle = (id: Id) => setPicked((p) => (p.includes(id) ? (p.length > 2 ? p.filter((x) => x !== id) : p) : p.length < 4 ? [...p, id] : p));
  const run = () => {
    const content = prompt.trim();
    if (!content || running) return;
    setResults(Object.fromEntries(picked.map((id) => [id, { state: "running" }])));
    for (const id of picked) {
      const opt = OPTIONS.find((o) => o.id === id)!;
      api<{ choices: { message: { content: string } }[]; neuroroute: Summary }>("/v1/chat/completions", { body: { model: opt.model, neuroroute: { cache: false }, messages: [{ role: "user", content }] } })
        .then((r) => setResults((x) => ({ ...x, [id]: { state: "done", answer: r.choices[0]?.message.content ?? "", s: r.neuroroute } })))
        .catch((e) => setResults((x) => ({ ...x, [id]: { state: "error", error: e instanceof ApiError && e.status === 402 ? "Free 5-call limit reached — add your BYOK key to continue." : e instanceof ApiError && e.status === 401 ? "Your BYOK key was rejected. Check Settings or click BYOK." : e instanceof ApiError && e.status === 429 ? "Rate limit reached. Try again in a minute." : (e as Error).message } })));
    }
  };

  const done = picked.map((id) => results[id]).filter((r): r is Result & { s: Summary } => r?.state === "done" && !!r.s);
  const cheapest = done.length > 1 ? Math.min(...done.map((r) => r.s.shadow_cost_usd)) : null;
  const fastest = done.length > 1 ? Math.min(...done.map((r) => r.s.latency_ms)) : null;
  const shown = OPTIONS.filter((o) => picked.includes(o.id));

  return (
    <>
      <PageTitle title="Compare" sub="Send one prompt through several routing settings at once and see what each one costs you. Every column is a real request, with the cache off." />
      <Panel bodyClass="">
        <label htmlFor="cmp-prompt" className="sr-only">Prompt</label>
        <textarea id="cmp-prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} placeholder="Ask anything"
          onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(); }}
          className="block w-full resize-y bg-transparent px-5 py-4 text-[15px] leading-relaxed outline-none placeholder:text-muted" />
        <div data-tour="cmp-bar" className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-3">
          <span className="mr-1 text-sm text-muted">Columns</span>
          {OPTIONS.map((o) => {
            const on = picked.includes(o.id);
            return (
              <motion.button key={o.id} type="button" aria-pressed={on} title={o.note} onClick={() => toggle(o.id)} whileTap={{ scale: 0.92 }}
                className={cx("h-8 rounded-lg border px-3 text-sm transition-colors", on ? "border-fg bg-fg text-bg" : "border-line-strong text-muted hover:text-fg")}>{o.label}</motion.button>
            );
          })}
          <span className="text-xs text-muted">2 to 4{!hasKeys && freeCalls ? ` · ${freeCalls.remaining}/${freeCalls.limit} free left` : ""}</span>
          {!hasKeys && freeCalls && freeCalls.remaining <= 0 && (
            <button type="button" onClick={() => openFlash()} className="text-xs font-medium text-accent-text underline underline-offset-4">Add BYOK key</button>
          )}
          <Button onClick={run} disabled={running || !prompt.trim()} className="ml-auto">{running ? "Running" : "Run all"} <Play size={14} weight="fill" /></Button>
        </div>
      </Panel>

      <div className={cx("stagger mt-5 grid grid-cols-1 gap-5", shown.length === 2 ? "md:grid-cols-2" : shown.length === 3 ? "lg:grid-cols-3" : "md:grid-cols-2 2xl:grid-cols-4")}>
        {shown.map((o) => {
          const r = results[o.id];
          const s = r?.s;
          const rows: [string, React.ReactNode, boolean?][] = s ? [
            ["Answered by", <TierTag tier={s.final_tier} />],
            ["Cost", fmtUsd(s.shadow_cost_usd), cheapest != null && s.shadow_cost_usd === cheapest],
            ["Latency", fmtMs(s.latency_ms), fastest != null && s.latency_ms === fastest],
            ["Confidence", s.confidence?.toFixed(2) ?? "–"],
            ["Model calls", s.llm_calls],
            ["Outcome", STOP_LABEL[s.terminated] ?? s.terminated],
          ] : [];
          return (
            <Panel key={o.id} title={<span className="font-mono">{o.label}</span>} action={r?.state === "running" ? <Tag tone="accent">running</Tag> : s ? <Link to={`/app/traces?id=${s.trace_id}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">Trace <ArrowRight size={13} /></Link> : undefined}>
              {!r ? <p className="text-sm text-muted">{o.note[0].toUpperCase() + o.note.slice(1)}.</p>
                : r.state === "running" ? <div className="grid gap-3">{[0, 1, 2, 3].map((i) => <div key={i} className="pulse h-4 rounded bg-surface-2" style={{ width: `${90 - i * 14}%` }} />)}</div>
                : r.state === "error" ? <p role="alert" className="text-sm text-danger">{r.error}</p>
                : (<>
                  <dl className="grid gap-2 text-sm">
                    {rows.map(([k, v, best]) => <div key={k} className="flex items-center justify-between gap-3 border-b border-line pb-2"><dt className="text-muted">{k}</dt><dd className={cx("font-mono text-[13px]", best && "text-ok")}>{v}{best && <span className="ml-1.5 font-sans text-xs">best</span>}</dd></div>)}
                  </dl>
                  <div className="mt-4 max-h-80 overflow-y-auto text-sm"><Answer text={r.answer ?? ""} /></div>
                </>)}
            </Panel>
          );
        })}
      </div>
    </>
  );
}
