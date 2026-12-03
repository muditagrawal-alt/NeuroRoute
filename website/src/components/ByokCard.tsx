import * as Dialog from "@radix-ui/react-dialog";
import { ArrowUpRight, CheckCircle, Eye, EyeSlash, Key, Lightning, ShieldCheck, Trash, Warning, X, XCircle } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Button, cx, Input, Tag } from "./ui";
import { BYOK_PROVIDERS, hasByokKeys, useByok, type ByokKeys, type ByokProvider } from "../lib/byok";

interface VerifyState {
  ok: boolean;
  error?: string;
  note?: string;
  models?: number;
}

interface ByokCardProps {
  /** Bearer token for public demo verification on the landing page; omit when signed in to the console. */
  authToken?: string | null;
  /** Visual emphasis: `flash` highlights exhausted credits with an attention entrance; `settings` is compact. */
  variant?: "flash" | "settings";
  /** Optional headline override when triggered by a 402 flash notification. */
  notice?: string | null;
  onClose?: () => void;
  onSaved?: (keys: ByokKeys) => void;
  className?: string;
}

export function ByokCard({ authToken, variant = "flash", notice, onClose, onSaved, className = "" }: ByokCardProps) {
  const { keys, hasKeys, freeCalls, setKeys, clearKeys } = useByok();
  const reduce = useReducedMotion();
  const [draft, setDraft] = useState<ByokKeys>(keys);
  const [shown, setShown] = useState<Partial<Record<ByokProvider, boolean>>>({});
  const [verifying, setVerifying] = useState(false);
  const [status, setStatus] = useState<Partial<Record<ByokProvider, VerifyState>>>({});
  const [formErr, setFormErr] = useState("");
  const [showSdk, setShowSdk] = useState(false);

  useEffect(() => {
    setDraft(keys);
  }, [keys]);

  const exhausted = !hasKeys && freeCalls != null && freeCalls.limit > 0 && freeCalls.remaining <= 0;
  const isFlash = variant === "flash";

  const verifyAndSave = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned: ByokKeys = {};
    for (const p of BYOK_PROVIDERS) {
      const val = (draft[p.id] ?? "").trim();
      if (val) cleaned[p.id] = val;
    }
    if (!hasByokKeys(cleaned)) {
      setFormErr("Paste at least one provider API key (Groq, Google Gemini, or NVIDIA NIM) to verify and save.");
      return;
    }
    setVerifying(true);
    setFormErr("");
    setStatus({});
    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (authToken) headers.Authorization = `Bearer ${authToken}`;
      const res = await fetch("/v1/byok/verify", {
        method: "POST",
        credentials: authToken ? "omit" : "same-origin",
        headers,
        body: JSON.stringify(cleaned),
      });
      const payload = await res.json().catch(() => null);
      if (!res.ok) {
        const msg = typeof payload?.detail === "string"
          ? payload.detail
          : payload?.detail?.message ?? `Verification failed (HTTP ${res.status}).`;
        setFormErr(msg);
        return;
      }
      const providers = (payload?.providers ?? {}) as Partial<Record<ByokProvider, VerifyState>>;
      setStatus(providers);
      if (!payload?.ok) {
        const failed = BYOK_PROVIDERS.filter((p) => providers[p.id] && !providers[p.id]!.ok).map((p) => p.label);
        setFormErr(`Check your key${failed.length > 1 ? "s" : ""} for ${failed.join(", ")} before saving.`);
        return;
      }
      setKeys(cleaned);
      toast.success("Your API keys are verified and active — requests now run on your own quota.");
      onSaved?.(cleaned);
    } catch {
      setFormErr("Could not reach the gateway to verify your keys. Check your connection and try again.");
    } finally {
      setVerifying(false);
    }
  };

  const handleClear = () => {
    clearKeys();
    setDraft({});
    setStatus({});
    setFormErr("");
    toast("Saved BYOK keys cleared from this browser.");
  };

  const activeLabels = BYOK_PROVIDERS.filter((p) => !!keys[p.id]).map((p) => p.label);

  return (
    <motion.section
      role={isFlash ? "alert" : undefined}
      initial={reduce ? false : isFlash ? { opacity: 0, y: 12, scale: 0.99 } : false}
      animate={isFlash ? { opacity: 1, y: 0, scale: 1 } : undefined}
      transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
      className={cx(
        "rounded-xl border bg-surface p-5",
        isFlash && exhausted ? "border-accent" : "border-line-strong",
        className,
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className={cx(
            "mt-0.5 inline-flex size-9 shrink-0 items-center justify-center rounded-md border",
            hasKeys ? "border-ok/40 bg-surface-2 text-ok" : "border-accent/50 bg-[var(--accent-soft)] text-accent-text",
          )}>
            {hasKeys ? <ShieldCheck size={18} weight="fill" /> : isFlash ? <Lightning size={18} weight="fill" /> : <Key size={18} />}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-semibold tracking-[-0.01em]">
                {hasKeys ? "Bring Your Own Key (BYOK) active"
                  : exhausted ? "5/5 free hosted calls used — Bring Your Own Key (BYOK)"
                  : "Bring Your Own Key (BYOK)"}
              </h3>
              {hasKeys ? (
                <Tag tone="ok">{activeLabels.join(" · ")}</Tag>
              ) : freeCalls ? (
                <Tag tone={exhausted ? "danger" : freeCalls.remaining <= 1 ? "warn" : "neutral"}>
                  {freeCalls.used}/{freeCalls.limit} free calls used
                </Tag>
              ) : null}
            </div>
            <p className="mt-1 max-w-[66ch] text-sm leading-relaxed text-muted">
              {notice && !hasKeys
                ? notice
                : hasKeys
                  ? "Requests include your own provider keys via X-BYOK-* headers and never consume host credits or trip host limits."
                  : exhausted
                    ? "To avoid depleting host credits, hosted API calls are capped at 5 per visitor/user. Add at least one free provider key below to keep routing immediately — keys stay in your browser localStorage and never touch host credentials."
                    : "Optional: save your own provider API keys in this browser so requests bill to your own quota instead of the 5 hosted trial calls."}
            </p>
          </div>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close BYOK panel"
            className="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg"
          >
            <X size={16} />
          </button>
        )}
      </div>

      <form onSubmit={verifyAndSave} className="mt-5 grid gap-3">
        {BYOK_PROVIDERS.map((p) => {
          const st = status[p.id];
          const val = draft[p.id] ?? "";
          const visible = !!shown[p.id];
          return (
            <div key={p.id} className="rounded-lg border border-line bg-bg p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <label htmlFor={`byok-${p.id}`} className="text-sm font-medium text-fg">{p.label}</label>
                  <p className="text-xs text-muted">{p.role}</p>
                </div>
                <a
                  href={p.signupUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 rounded-md border border-line-strong bg-surface px-2.5 py-1 text-xs font-medium text-fg hover:border-accent hover:text-accent-text"
                >
                  Get free API key <ArrowUpRight size={13} />
                </a>
              </div>
              <div className="mt-2.5 flex items-center gap-2">
                <Input
                  id={`byok-${p.id}`}
                  type={visible ? "text" : "password"}
                  autoComplete="off"
                  spellCheck={false}
                  value={val}
                  placeholder={p.placeholder}
                  onChange={(e) => {
                    const nextVal = e.target.value;
                    setDraft((prev) => ({ ...prev, [p.id]: nextVal }));
                    setStatus((prev) => ({ ...prev, [p.id]: undefined }));
                  }}
                  className="font-mono text-xs"
                />
                <button
                  type="button"
                  onClick={() => setShown((prev) => ({ ...prev, [p.id]: !visible }))}
                  aria-label={visible ? `Hide ${p.label} key` : `Show ${p.label} key`}
                  className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-line-strong bg-surface text-muted hover:bg-surface-2 hover:text-fg"
                >
                  {visible ? <EyeSlash size={16} /> : <Eye size={16} />}
                </button>
              </div>
              {st && (
                <p className={cx("mt-2 inline-flex items-center gap-1.5 text-xs", st.ok ? "text-ok" : "text-danger")}>
                  {st.ok ? <CheckCircle size={14} weight="fill" /> : <XCircle size={14} weight="fill" />}
                  {st.ok
                    ? `${p.label} key verified${st.models ? ` (${st.models} models listed)` : ""}${st.note ? ` · ${st.note}` : ""}`
                    : `${p.label}: ${st.error ?? "key rejected"}`}
                </p>
              )}
            </div>
          );
        })}

        {formErr && (
          <p role="alert" className="flex items-center gap-2 rounded-md border border-danger/40 bg-surface-2 px-3 py-2 text-xs text-danger">
            <Warning size={15} className="shrink-0" />
            <span>{formErr}</span>
          </p>
        )}

        <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setShowSdk((v) => !v)}
            className="text-xs text-muted underline underline-offset-4 hover:text-fg"
          >
            {showSdk ? "Hide SDK header usage" : "Use via Python / JS SDK headers"}
          </button>
          <div className="flex flex-wrap items-center gap-2">
            {hasKeys && (
              <Button type="button" variant="danger" size="sm" onClick={handleClear}>
                <Trash size={14} /> Clear keys
              </Button>
            )}
            <Button type="submit" disabled={verifying}>
              {verifying ? "Verifying keys…" : hasKeys ? "Verify & update keys" : "Verify & activate BYOK"}
            </Button>
          </div>
        </div>

        <AnimatePresence initial={false}>
          {showSdk && (
            <motion.pre
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-x-auto rounded-md border border-line bg-bg p-3 font-mono text-xs text-muted"
            >{`OpenAI(
  base_url=f"{GATEWAY_URL}/v1",
  api_key="nr_live_...",
  default_headers={"X-BYOK-Groq": "gsk_...", "X-BYOK-Gemini": "AIza..."},
)`}</motion.pre>
          )}
        </AnimatePresence>
      </form>
    </motion.section>
  );
}

/** Flash notification dialog displayed automatically when 402 byok_required occurs or triggered from TopBar. */
export function ByokFlashDialog() {
  const { flashOpen, flashMessage, closeFlash } = useByok();
  return (
    <Dialog.Root open={flashOpen} onOpenChange={(o) => (!o ? closeFlash() : undefined)}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-in fixed inset-0 z-50 bg-black/55" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed left-1/2 top-[10vh] z-50 max-h-[84vh] w-[min(680px,94vw)] -translate-x-1/2 overflow-y-auto rounded-xl border border-accent bg-surface p-1 shadow-[0_24px_60px_rgb(0_0_0/0.4)] focus:outline-none"
        >
          <Dialog.Title className="sr-only">Bring Your Own Key (BYOK)</Dialog.Title>
          <ByokCard
            variant="flash"
            notice={flashMessage}
            onClose={closeFlash}
            onSaved={() => closeFlash()}
            className="border-0"
          />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
