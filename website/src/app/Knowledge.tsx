import * as Dialog from "@radix-ui/react-dialog";
import { MagnifyingGlass, Plus, Trash, UploadSimple } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Button, Empty, Field, Input, Panel, Skeleton, Tag } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { PageTitle } from "./Layout";
import { useApi } from "./live";

interface Doc { source: string; chunks: number; chars: number; sections: string[] }
interface Listing { data: Doc[]; chunks: number; embedder: string; relevance_threshold: number }
interface Found { threshold: number; would_retrieve: boolean; hits: { score: number; source: string; heading: string; text: string }[] }

/** The documents retrieval draws on, a way to test what a question would pull in, and (for admins) a way
 *  to add or remove documents without restarting the gateway. */
export default function Knowledge() {
  const { user } = useAuth();
  const admin = user?.role === "admin";
  const { data, error, loading, reload } = useApi<Listing>("/v1/knowledge");
  const [q, setQ] = useState(""), [found, setFound] = useState<Found | null>(null), [searching, setSearching] = useState(false);
  const [open, setOpen] = useState(false), [name, setName] = useState(""), [text, setText] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!q.trim()) return;
    setSearching(true);
    try { setFound(await api<Found>("/v1/knowledge/search", { body: { query: q, k: 4 } })); } catch (x) { toast.error((x as Error).message); } finally { setSearching(false); }
  };
  const add = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const r = await api<{ source: string; chunks: number; replaced: boolean }>("/v1/knowledge", { body: { name, text } });
      toast(`${r.replaced ? "Replaced" : "Added"} ${r.source} (${r.chunks} passages).`);
      setOpen(false); setName(""); setText(""); setFound(null); reload();
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  const remove = async (d: Doc) => {
    if (!window.confirm(`Remove ${d.source}? Requests will stop retrieving from it.`)) return;
    try { await api(`/v1/knowledge/${encodeURIComponent(d.source)}`, { method: "DELETE" }); toast("Document removed."); setFound(null); reload(); } catch (x) { toast.error((x as Error).message); }
  };
  const top = found ? Math.max(found.threshold, ...found.hits.map((h) => h.score), 0.01) : 1;

  return (
    <>
      <PageTitle title="Knowledge" sub="Documents the gateway retrieves from when a request is about your own products, policies or data. Shared by every account on this deployment."
        action={admin ? <Button onClick={() => setOpen(true)}><Plus size={15} weight="bold" /> Add document</Button> : undefined} />
      {error && <p role="alert" className="mb-4 text-sm text-danger">{error}</p>}
      <div className="stagger grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Panel title="Documents" action={data ? <span className="text-sm text-muted">{data.data.length} documents, {data.chunks} passages</span> : undefined} bodyClass="">
          {loading && !data ? <div className="grid gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-5" />)}</div> : !data?.data.length ? (
            <Empty title="No documents yet">{admin ? "Add a Markdown document and the router can start retrieving from it." : "An admin can add documents here."}</Empty>
          ) : (
            <div className="overflow-x-auto"><table className="w-full min-w-[520px] text-left text-sm">
              <thead><tr className="text-xs text-muted">{["Document", "Sections", "Passages", "Size", ""].map((h) => <th key={h} className="px-5 py-2.5 font-normal">{h}</th>)}</tr></thead>
              <tbody className="rows">{data.data.map((d) => (
                <tr key={d.source} className="border-t border-line align-top">
                  <td className="whitespace-nowrap px-5 py-3 font-mono text-[13px]">{d.source}</td>
                  <td className="max-w-[280px] px-5 py-3 text-muted"><span className="line-clamp-2">{d.sections.join(" · ")}</span></td>
                  <td className="tabular px-5 py-3">{d.chunks}</td>
                  <td className="tabular whitespace-nowrap px-5 py-3 text-muted">{(d.chars / 1000).toFixed(1)}k chars</td>
                  <td className="px-5 py-3 text-right">{admin && <Button variant="danger" size="sm" onClick={() => remove(d)} aria-label={`Remove ${d.source}`}><Trash size={14} /></Button>}</td>
                </tr>))}</tbody>
            </table></div>
          )}
        </Panel>

        <Panel title="Test retrieval" className="self-start">
          <form data-tour="knowledge-search" onSubmit={search} className="flex gap-2">
            <div className="relative flex-1"><MagnifyingGlass size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><label htmlFor="kb-q" className="sr-only">Question</label><Input id="kb-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="What is the refund window?" className="pl-9" /></div>
            <Button type="submit" variant="secondary" disabled={searching || !q.trim()}>{searching ? "Searching" : "Search"}</Button>
          </form>
          {!found ? <p className="mt-4 text-sm text-muted">Ask a question to see which passages the model would be given, and how closely each one matches.</p> : (
            <div className="mt-4">
              <p className="flex flex-wrap items-center gap-2 text-sm">{found.would_retrieve ? <Tag tone="ok">would retrieve</Tag> : <Tag tone="warn">below the bar</Tag>}<span className="text-muted">{found.would_retrieve ? "The best match clears the relevance bar, so the router adds these passages." : "No passage is close enough, so the router answers without documents."}</span></p>
              <ul className="mt-4 grid gap-3">
                {found.hits.map((h, i) => (
                  <motion.li key={h.source + i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.06 }} className="rounded-lg border border-line p-3">
                    <div className="flex items-center justify-between gap-3 text-xs"><span className="truncate font-mono">{h.source} · {h.heading}</span><span className="tabular shrink-0 font-mono">{h.score.toFixed(2)}</span></div>
                    <div className="relative mt-2 h-1 rounded-full bg-surface-2">
                      <motion.div initial={{ width: 0 }} animate={{ width: `${Math.max(0, (h.score / top) * 100)}%` }} transition={{ duration: 0.6, delay: i * 0.06, ease: [0.16, 1, 0.3, 1] }} className={`h-1 rounded-full ${h.score >= found.threshold ? "bg-ok" : "bg-muted"}`} />
                      <span aria-hidden title={`relevance bar ${found.threshold}`} className="absolute -top-1 h-3 w-px bg-fg" style={{ left: `${(found.threshold / top) * 100}%` }} />
                    </div>
                    <p className="mt-2 line-clamp-3 text-sm text-muted">{h.text}</p>
                  </motion.li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-muted">The tick marks the relevance bar ({found.threshold}) for the {data?.embedder ?? "current"} embedder.</p>
            </div>
          )}
        </Panel>
      </div>

      <Dialog.Root open={open} onOpenChange={(v) => { setOpen(v); setErr(""); }}>
        <Dialog.Portal>
          <Dialog.Overlay className="overlay-in fixed inset-0 z-50 bg-black/50" />
          <Dialog.Content className="fixed left-1/2 top-[10vh] z-50 w-[min(640px,94vw)] -translate-x-1/2 rounded-xl border border-line-strong bg-surface p-6" aria-describedby={undefined}>
            <Dialog.Title className="text-lg font-semibold">Add a document</Dialog.Title>
            <form onSubmit={add} className="mt-4 grid gap-4">
              <Field label="Name" htmlFor="kb-name" hint="Adding a document with an existing name replaces it."><Input id="kb-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="refund-policy" /></Field>
              <Field label="Content (Markdown)" htmlFor="kb-text" hint="Headings (#, ##) split the document into sections." error={err}>
                <textarea id="kb-text" value={text} onChange={(e) => setText(e.target.value)} rows={10} className="w-full rounded-md border border-line-strong bg-surface p-3 font-mono text-[13px] leading-relaxed focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent" />
              </Field>
              <input ref={fileRef} type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" hidden onChange={async (e) => { const f = e.target.files?.[0]; if (f) { setText(await f.text()); if (!name) setName(f.name.replace(/\.[^.]+$/, "")); } e.target.value = ""; }} />
              <div className="flex items-center justify-between gap-2">
                <Button type="button" variant="ghost" size="sm" onClick={() => fileRef.current?.click()}><UploadSimple size={15} /> Load a .md or .txt file</Button>
                <div className="flex gap-2"><Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={busy || !name.trim() || !text.trim()}>{busy ? "Indexing" : "Add document"}</Button></div>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
