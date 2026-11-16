import * as Dialog from "@radix-ui/react-dialog";
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { DotsThree, MagnifyingGlass, Plus } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { Button, cx, Empty, Field, Input, Panel, Skeleton, Tag } from "../components/ui";
import { api } from "../lib/api";
import { timeAgo } from "../lib/format";
import { PageTitle } from "./Layout";
import { useApi } from "./live";

interface Account {
  id: number; email: string; name: string; role: "admin" | "member"; disabled: boolean; created_at: string;
  owner: boolean; you: boolean; keys: number; requests: number; requests_24h: number; last_active: string | null;
}
interface Listing {
  data: Account[];
  overview: { accounts: number; admins: number; suspended: number; active_7d: number; requests_24h: number; signup_open: boolean; limits: { per_minute: number; per_day: number } };
}

const ITEM = "flex cursor-pointer items-center rounded-md px-3 py-2 outline-none data-[highlighted]:bg-surface-2";

function Switch({ on, onChange, label, busy }: { on: boolean; onChange: (v: boolean) => void; label: string; busy?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={busy} onClick={() => onChange(!on)}
      className={cx("flex h-6 w-11 shrink-0 items-center rounded-[7px] border p-0.5 transition-colors disabled:opacity-60", on ? "justify-end border-accent bg-accent" : "justify-start border-line-strong bg-surface-2")}>
      <motion.span layout transition={{ type: "spring", stiffness: 600, damping: 32 }} className={cx("size-[18px] rounded-[5px]", on ? "bg-accent-ink" : "bg-muted")} />
    </button>
  );
}

export default function Admin() {
  const { data, error, loading, reload } = useApi<Listing>("/v1/admin/users");
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "member" as "admin" | "member" });
  const [formErr, setFormErr] = useState("");

  const act = async (run: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try { await run(); toast(done); reload(); } catch (x) { toast.error((x as Error).message); } finally { setBusy(false); }
  };
  const patch = (u: Account, body: object, done: string) => act(() => api(`/v1/admin/users/${u.id}`, { method: "PATCH", body }), done);
  const remove = (u: Account) => {
    if (!window.confirm(`Delete ${u.email}? Their sessions end and their API keys stop working. Past traces are kept.`)) return;
    act(() => api(`/v1/admin/users/${u.id}`, { method: "DELETE" }), "Account deleted.");
  };
  const create = async (e: FormEvent) => {
    e.preventDefault(); setFormErr(""); setBusy(true);
    try { await api("/v1/admin/users", { body: form }); toast(`Added ${form.email}.`); setOpen(false); setForm({ name: "", email: "", password: "", role: "member" }); reload(); }
    catch (x) { setFormErr((x as Error).message); } finally { setBusy(false); }
  };

  const o = data?.overview;
  const needle = q.trim().toLowerCase();
  const rows = (data?.data ?? []).filter((u) => !needle || u.email.includes(needle) || u.name.toLowerCase().includes(needle));
  const stats: [string, string | number][] = o ? [["Accounts", o.accounts], ["Active in the last 7 days", o.active_7d], ["Requests in the last 24 h", o.requests_24h.toLocaleString("en-US")], ["Suspended", o.suspended]] : [];

  return (
    <>
      <PageTitle title="Admin" sub="Accounts on this deployment. Admins see everyone's traffic; members see their own." action={<Button onClick={() => setOpen(true)}><Plus size={15} weight="bold" /> Add account</Button>} />
      {error ? <Panel><p role="alert" className="text-sm text-danger">{error}</p></Panel> : (
        <div className="stagger grid gap-5">
          <div className="grid grid-cols-2 gap-5 lg:grid-cols-4">
            {(o ? stats : [["", ""], ["", ""], ["", ""], ["", ""]]).map(([label, value], i) => (
              <div key={i} className="rounded-lg border border-line bg-surface p-5">
                {o ? (<><p className="text-sm text-muted">{label}</p><p className="tabular mt-2 text-3xl font-semibold tracking-[-0.02em]">{value}</p></>) : <Skeleton className="h-16" />}
              </div>
            ))}
          </div>

          <Panel title="Sign-ups">
            <div className="flex items-center justify-between gap-6">
              <div className="text-sm">
                <p>{o?.signup_open ? "Anyone with the link can create an account." : "Closed. Only an admin can add accounts."}</p>
                {o && <p className="mt-1 text-muted">Each member is limited to {o.limits.per_minute || "unlimited"} requests a minute and {o.limits.per_day ? o.limits.per_day.toLocaleString("en-US") : "unlimited"} a day. Admins aren&rsquo;t limited.</p>}
              </div>
              {o && <Switch on={o.signup_open} busy={busy} label="Allow new sign-ups" onChange={(v) => act(() => api("/v1/admin/signup", { method: "PUT", body: { open: v } }), v ? "Sign-ups opened." : "Sign-ups closed.")} />}
            </div>
          </Panel>

          <Panel bodyClass="">
            <div className="flex items-center gap-3 border-b border-line p-4">
              <div className="relative max-w-sm flex-1"><MagnifyingGlass size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><label htmlFor="acct-q" className="sr-only">Search accounts</label><Input id="acct-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or email" className="h-9 pl-9" /></div>
              {data && <span className="ml-auto text-sm text-muted">{rows.length} of {data.data.length}</span>}
            </div>
            {loading && !data ? <div className="grid gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-6" />)}</div> : !rows.length ? <Empty title="No accounts match" /> : (
              <div className="overflow-x-auto"><table className="w-full min-w-[860px] text-left text-sm">
                <thead><tr className="text-xs text-muted">{["Account", "Role", "Status", "Keys", "Requests", "Last active", "Joined", ""].map((h) => <th key={h} className="px-5 py-2.5 font-normal">{h}</th>)}</tr></thead>
                <tbody className="rows">{rows.map((u) => {
                  const locked = u.you || u.owner;
                  return (
                    <tr key={u.id} className="border-t border-line">
                      <td className="px-5 py-3"><p className="font-medium">{u.name}{u.you && <span className="ml-2 text-xs font-normal text-muted">you</span>}</p><p className="text-muted">{u.email}</p></td>
                      <td className="px-5 py-3">{u.owner ? <Tag tone="accent">Owner</Tag> : u.role === "admin" ? <Tag tone="accent">Admin</Tag> : <Tag>Member</Tag>}</td>
                      <td className="px-5 py-3">{u.disabled ? <Tag tone="danger">Suspended</Tag> : <Tag tone="ok">Active</Tag>}</td>
                      <td className="tabular px-5 py-3">{u.keys}</td>
                      <td className="tabular px-5 py-3">{u.requests.toLocaleString("en-US")}{u.requests_24h > 0 && <span className="ml-2 text-xs text-muted">{u.requests_24h} today</span>}</td>
                      <td className="px-5 py-3 text-muted">{u.last_active ? timeAgo(u.last_active) : "never"}</td>
                      <td className="px-5 py-3 text-muted">{timeAgo(u.created_at)}</td>
                      <td className="px-5 py-3 text-right">
                        <Dropdown.Root>
                          <Dropdown.Trigger aria-label={`Actions for ${u.email}`} className="press inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg"><DotsThree size={20} weight="bold" /></Dropdown.Trigger>
                          <Dropdown.Portal>
                            <Dropdown.Content align="end" sideOffset={4} className="z-50 w-56 rounded-lg border border-line-strong bg-surface p-1 text-sm shadow-[0_16px_40px_rgb(0_0_0/0.25)]">
                              <Dropdown.Item className={ITEM} onSelect={() => nav(`/app/traces?user=${u.id}&who=${encodeURIComponent(u.email)}`)}>View their traces</Dropdown.Item>
                              {locked ? <p className="px-3 py-2 text-xs text-muted">{u.owner ? "The owner account is set in the deployment's environment." : "You can't change your own account here."}</p> : (<>
                                <Dropdown.Item className={ITEM} onSelect={() => patch(u, { role: u.role === "admin" ? "member" : "admin" }, u.role === "admin" ? "Changed to member." : "Promoted to admin.")}>{u.role === "admin" ? "Change to member" : "Make admin"}</Dropdown.Item>
                                <Dropdown.Item className={ITEM} onSelect={() => patch(u, { disabled: !u.disabled }, u.disabled ? "Account restored." : "Account suspended.")}>{u.disabled ? "Restore access" : "Suspend"}</Dropdown.Item>
                                <Dropdown.Separator className="my-1 h-px bg-line" />
                                <Dropdown.Item className={cx(ITEM, "text-danger")} onSelect={() => remove(u)}>Delete account</Dropdown.Item>
                              </>)}
                            </Dropdown.Content>
                          </Dropdown.Portal>
                        </Dropdown.Root>
                      </td>
                    </tr>
                  );
                })}</tbody>
              </table></div>
            )}
          </Panel>
        </div>
      )}

      <Dialog.Root open={open} onOpenChange={(v) => { setOpen(v); setFormErr(""); }}>
        <Dialog.Portal>
          <Dialog.Overlay className="overlay-in fixed inset-0 z-50 bg-black/50" />
          <Dialog.Content className="fixed left-1/2 top-[14vh] z-50 w-[min(480px,92vw)] -translate-x-1/2 rounded-lg border border-line-strong bg-surface p-6" aria-describedby={undefined}>
            <Dialog.Title className="text-lg font-semibold">Add an account</Dialog.Title>
            <form onSubmit={create} className="mt-4 grid gap-4">
              <Field label="Name" htmlFor="new-name"><Input id="new-name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={80} /></Field>
              <Field label="Email" htmlFor="new-email"><Input id="new-email" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
              <Field label="Temporary password" htmlFor="new-pass" hint="At least 8 characters. Share it with them yourself; it isn't emailed." error={formErr}><Input id="new-pass" type="text" autoComplete="off" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="font-mono" /></Field>
              <label className="flex items-center justify-between gap-4 text-sm"><span>Admin<span className="block text-muted">Sees all traffic and manages accounts.</span></span><Switch on={form.role === "admin"} label="Admin role" onChange={(v) => setForm({ ...form, role: v ? "admin" : "member" })} /></label>
              <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={busy || !form.email || form.password.length < 8}>{busy ? "Adding" : "Add account"}</Button></div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
