import * as Dialog from "@radix-ui/react-dialog";
import { MagnifyingGlass, X } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import PathwayGraph from "../components/PathwayGraph";
import { Button, Empty, Input, Panel, Skeleton, Tag, TierTag } from "../components/ui";
import { toast } from "sonner";
import { api, type TraceRow } from "../lib/api";
import { fmtMs, fmtUsd, STOP_LABEL, timeAgo } from "../lib/format";
import { PageTitle } from "./Layout";
import { useApi } from "./live";
import { DecisionPanel, Kpis, riskTone, StepsTable, traceToDecision, traceToPathway } from "./TraceViews";

const PAGE = 25;
const Select = ({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][] }) => (
  <label className="inline-flex items-center gap-2 text-sm text-muted">{label}
    <select value={value} onChange={(e) => onChange(e.target.value)} className="h-9 rounded-md border border-line-strong bg-surface px-2 text-fg">{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
  </label>
);

function Detail({ id, onClose }: { id: string; onClose: () => void }) {
  const { data: t, error, loading } = useApi<TraceRow>(`/v1/traces/${id}`);
  return (
    <Dialog.Root open onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-in fixed inset-0 z-50 bg-black/50" />
        <Dialog.Content className="fixed inset-y-0 right-0 z-50 w-[min(920px,100vw)] overflow-y-auto border-l border-line-strong bg-bg" aria-describedby={undefined}>
          <div className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-line bg-bg px-6">
            <Dialog.Title className="font-mono text-sm">{id}</Dialog.Title>
            <Dialog.Close className="inline-flex size-9 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg" aria-label="Close"><X size={18} /></Dialog.Close>
          </div>
          <div className="grid gap-5 p-6">
            {loading ? <><Skeleton className="h-6 w-2/3" /><Skeleton className="h-40" /></> : error || !t ? <p role="alert" className="text-sm text-danger">{error ?? "Trace not found."}</p> : (<>
              <div><p className="text-lg leading-snug">{t.prompt_preview}</p><p className="mt-1 text-sm text-muted">{new Date(t.created_at).toLocaleString()} · preset {t.preset}</p></div>
              <Kpis s={t} />
              <Panel title="Pathway"><div className="overflow-x-auto"><PathwayGraph state={traceToPathway(t)} /></div></Panel>
              <Panel title="Decision"><DecisionPanel d={traceToDecision(t)} preset={t.preset} /></Panel>
              <Panel title="Steps" bodyClass=""><StepsTable steps={t.steps ?? []} /></Panel>
            </>)}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export default function Traces() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(""), [query, setQuery] = useState("");
  const [tier, setTier] = useState(""), [risk, setRisk] = useState(""), [outcome, setOutcome] = useState("");
  const [page, setPage] = useState(0);
  const account = params.get("user") ?? "";
  useEffect(() => { const t = setTimeout(() => { setQuery(q); setPage(0); }, 300); return () => clearTimeout(t); }, [q]);
  const qs = new URLSearchParams({ limit: String(PAGE), offset: String(page * PAGE), ...(tier && { tier }), ...(risk && { risk }), ...(outcome && { terminated: outcome }), ...(query && { q: query }), ...(account && { user_id: account }) });
  const { data, error, loading, reload } = useApi<{ data: TraceRow[]; total: number }>(`/v1/traces?${qs}`);
  const open = params.get("id");
  /** Up to 200 traces matching the current filters, as a CSV download. */
  const exportCsv = async () => {
    try {
      const all = new URLSearchParams(qs); all.set("limit", "200"); all.set("offset", "0");
      const r = await api<{ data: TraceRow[] }>(`/v1/traces?${all}`);
      const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
      const head = ["id", "created_at", "preset", "prompt", "initial_tier", "final_tier", "outcome", "confidence", "latency_ms", "model_calls", "cost_usd", "baseline_cost_usd", "risk"];
      const lines = r.data.map((t) => [t.id, t.created_at, t.preset, t.prompt_preview, t.initial_tier, t.final_tier, t.terminated, t.confidence, t.latency_ms, t.llm_calls, t.shadow_cost_usd, t.baseline_cost_usd, t.risk_level].map(cell).join(","));
      const url = URL.createObjectURL(new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" }));
      Object.assign(document.createElement("a"), { href: url, download: "neuroroute-traces.csv" }).click();
      URL.revokeObjectURL(url);
    } catch (x) { toast.error((x as Error).message); }
  };
  const filtered = !!(tier || risk || outcome || query);
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE)) : 1;

  return (
    <>
      <PageTitle title="Traces" sub="Every request, with the pathway it took and why." action={<div className="flex gap-2"><Button variant="secondary" size="sm" onClick={exportCsv}>Export CSV</Button><Button variant="secondary" size="sm" onClick={reload}>Refresh</Button></div>} />
      <Panel bodyClass="">
        <div data-tour="traces-bar" className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <div className="relative min-w-[220px] flex-1"><MagnifyingGlass size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><label htmlFor="q" className="sr-only">Search prompts</label><Input id="q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search prompts" className="h-9 pl-9" /></div>
          <Select label="Tier" value={tier} onChange={(v) => { setTier(v); setPage(0); }} options={[["", "any"], ["T0", "T0"], ["T1", "T1"], ["T2", "T2"], ["T3", "T3"], ["V", "V"]]} />
          <Select label="Risk" value={risk} onChange={(v) => { setRisk(v); setPage(0); }} options={[["", "any"], ["low", "low"], ["elevated", "elevated"], ["high", "high"], ["blocked", "blocked"]]} />
          {account && <button type="button" onClick={() => { params.delete("user"); params.delete("who"); setParams(params, { replace: true }); setPage(0); }} className="press inline-flex h-9 items-center gap-2 rounded-md border border-accent/50 px-3 text-sm text-accent-text">Account: {params.get("who") ?? `#${account}`} <span aria-hidden>×</span><span className="sr-only">Clear account filter</span></button>}
          <Select label="Outcome" value={outcome} onChange={(v) => { setOutcome(v); setPage(0); }} options={[["", "any"], ...Object.entries(STOP_LABEL).map(([k, v]) => [k, v.replace("Stopped: ", "")] as [string, string])]} />
        </div>
        {error ? <p role="alert" className="p-5 text-sm text-danger">{error}</p> : loading && !data ? <div className="grid gap-3 p-5">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-5" />)}</div> : !data?.data.length ? (
          <Empty title={filtered ? "No traces match these filters" : "No traces yet"}>{filtered ? "Clear a filter to see more." : "Requests appear here as soon as you send one."}</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead><tr className="text-xs text-muted">{["When", "Prompt", "Tier", "Risk", "Outcome", "Latency", "Cost"].map((h, i) => <th key={h} className={`px-5 py-2.5 font-normal ${i >= 5 ? "text-right" : ""}`}>{h}</th>)}</tr></thead>
              <tbody className="rows">
                {data.data.map((t) => (
                  <tr key={t.id} tabIndex={0} onClick={() => setParams((p) => { p.set("id", t.id); return p; })} onKeyDown={(e) => e.key === "Enter" && setParams((p) => { p.set("id", t.id); return p; })} className="cursor-pointer border-t border-line hover:bg-surface-2 focus-visible:bg-surface-2">
                    <td className="whitespace-nowrap px-5 py-3 text-xs text-muted">{timeAgo(t.created_at)}</td>
                    <td className="max-w-[360px] truncate px-5 py-3">{t.prompt_preview}</td>
                    <td className="px-5 py-3"><TierTag tier={t.final_tier} />{t.escalations?.some((e) => !e.repair) && <span className="ml-2 font-mono text-xs text-muted">from {t.initial_tier}</span>}</td>
                    <td className="px-5 py-3"><Tag tone={riskTone(t.risk_level)}>{t.risk_level}</Tag></td>
                    <td className="px-5 py-3 text-muted">{STOP_LABEL[t.terminated] ?? t.terminated}</td>
                    <td className="px-5 py-3 text-right font-mono text-xs">{fmtMs(t.latency_ms)}</td>
                    <td className="px-5 py-3 text-right font-mono text-xs">{fmtUsd(t.shadow_cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.total > PAGE && (
          <div className="flex items-center justify-between border-t border-line px-5 py-3 text-sm text-muted">
            <span>{data.total.toLocaleString()} traces</span>
            <span className="flex items-center gap-3"><Button variant="secondary" size="sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><span className="font-mono text-xs">{page + 1} / {pages}</span><Button variant="secondary" size="sm" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button></span>
          </div>
        )}
      </Panel>
      {open && <Detail id={open} onClose={() => setParams((p) => { p.delete("id"); return p; })} />}
    </>
  );
}
