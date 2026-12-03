import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type ByokProvider = "groq" | "gemini" | "nvidia";
export type ByokKeys = Partial<Record<ByokProvider, string>>;

export interface FreeCallStatus {
  limit: number;
  used: number;
  remaining: number;
}

const STORAGE_KEY = "nr-byok-keys";
const KEYS_EVENT = "nr-byok-change";
const QUOTA_EVENT = "nr-free-calls";
const FLASH_EVENT = "nr-byok-flash";

export const BYOK_PROVIDERS: {
  id: ByokProvider;
  label: string;
  header: string;
  role: string;
  placeholder: string;
  signupUrl: string;
}[] = [
  {
    id: "groq",
    label: "Groq",
    header: "X-BYOK-Groq",
    role: "Primary fast tiers (T0–T3) · Free tier",
    placeholder: "gsk_...",
    signupUrl: "https://console.groq.com/keys",
  },
  {
    id: "gemini",
    label: "Google Gemini",
    header: "X-BYOK-Gemini",
    role: "Verifier (J) + vision/fallback · Free AI Studio key",
    placeholder: "AIza...",
    signupUrl: "https://aistudio.google.com/apikey",
  },
  {
    id: "nvidia",
    label: "NVIDIA NIM",
    header: "X-BYOK-Nvidia",
    role: "Guard (G), verifier & reasoning fallback · Free credits",
    placeholder: "nvapi-...",
    signupUrl: "https://build.nvidia.com/",
  },
];

function sanitizeKeys(input: ByokKeys): ByokKeys {
  const out: ByokKeys = {};
  for (const p of BYOK_PROVIDERS) {
    // Strip whitespace and ASCII control characters so headers cannot carry CR/LF sequences.
    const val = (input[p.id] ?? "").replace(/[\u0000-\u0020\u007f]/g, "").slice(0, 256);
    if (val) out[p.id] = val;
  }
  return out;
}

export function loadByokKeys(): ByokKeys {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as ByokKeys;
    return sanitizeKeys(parsed || {});
  } catch {
    return {};
  }
}

export function saveByokKeys(next: ByokKeys): ByokKeys {
  const clean = sanitizeKeys(next);
  try {
    if (Object.keys(clean).length === 0) {
      localStorage.removeItem(STORAGE_KEY);
    } else {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(clean));
    }
  } catch {
    /* ignore storage failures in private browsing */
  }
  window.dispatchEvent(new CustomEvent(KEYS_EVENT, { detail: clean }));
  return clean;
}

export function clearByokKeys(): void {
  saveByokKeys({});
}

export function hasByokKeys(keys: ByokKeys = loadByokKeys()): boolean {
  return Object.keys(sanitizeKeys(keys)).length > 0;
}

export function byokHeaders(keys: ByokKeys = loadByokKeys()): Record<string, string> {
  const out: Record<string, string> = {};
  const clean = sanitizeKeys(keys);
  for (const p of BYOK_PROVIDERS) {
    const val = clean[p.id];
    if (val) out[p.header] = val;
  }
  return out;
}

export function publishFreeCalls(free: FreeCallStatus | null): void {
  window.dispatchEvent(new CustomEvent(QUOTA_EVENT, { detail: free }));
}

export function triggerByokFlash(reason?: { message?: string; free?: FreeCallStatus | null }): void {
  window.dispatchEvent(new CustomEvent(FLASH_EVENT, { detail: reason ?? {} }));
}

export function syncFreeHeaders(res: Response): FreeCallStatus | null {
  const limitRaw = res.headers.get("x-neuroroute-free-limit");
  const usedRaw = res.headers.get("x-neuroroute-free-used");
  const remRaw = res.headers.get("x-neuroroute-free-remaining");
  if (!limitRaw || usedRaw === null || remRaw === null) return null;
  const limit = Number(limitRaw);
  const used = Number(usedRaw);
  const remaining = Number(remRaw);
  if (!Number.isFinite(limit) || limit <= 0) return null;
  const free = { limit, used, remaining: Math.max(0, remaining) };
  publishFreeCalls(free);
  return free;
}

interface ByokContextValue {
  keys: ByokKeys;
  hasKeys: boolean;
  freeCalls: FreeCallStatus | null;
  flashOpen: boolean;
  flashMessage: string | null;
  setKeys: (next: ByokKeys) => void;
  clearKeys: () => void;
  setFreeCalls: (free: FreeCallStatus | null) => void;
  openFlash: (message?: string) => void;
  closeFlash: () => void;
}

const ByokContext = createContext<ByokContextValue>({
  keys: {},
  hasKeys: false,
  freeCalls: null,
  flashOpen: false,
  flashMessage: null,
  setKeys: () => {},
  clearKeys: () => {},
  setFreeCalls: () => {},
  openFlash: () => {},
  closeFlash: () => {},
});

export function ByokProvider({ children }: { children: ReactNode }) {
  const [keys, setKeysState] = useState<ByokKeys>(() => loadByokKeys());
  const [freeCalls, setFreeCallsState] = useState<FreeCallStatus | null>(null);
  const [flashOpen, setFlashOpen] = useState(false);
  const [flashMessage, setFlashMessage] = useState<string | null>(null);

  useEffect(() => {
    const onKeys = (e: Event) => {
      const detail = (e as CustomEvent<ByokKeys>).detail;
      setKeysState(detail ?? loadByokKeys());
    };
    const onQuota = (e: Event) => {
      const detail = (e as CustomEvent<FreeCallStatus | null>).detail;
      setFreeCallsState(detail);
    };
    const onFlash = (e: Event) => {
      const detail = (e as CustomEvent<{ message?: string; free?: FreeCallStatus | null }>).detail;
      if (detail?.free) setFreeCallsState(detail.free);
      if (detail?.message) setFlashMessage(detail.message);
      setFlashOpen(true);
    };
    const onStorage = (e: StorageEvent) => {
      if (e.key === STORAGE_KEY) setKeysState(loadByokKeys());
    };
    window.addEventListener(KEYS_EVENT, onKeys);
    window.addEventListener(QUOTA_EVENT, onQuota);
    window.addEventListener(FLASH_EVENT, onFlash);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(KEYS_EVENT, onKeys);
      window.removeEventListener(QUOTA_EVENT, onQuota);
      window.removeEventListener(FLASH_EVENT, onFlash);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const setKeys = useCallback((next: ByokKeys) => {
    const saved = saveByokKeys(next);
    setKeysState(saved);
    if (hasByokKeys(saved)) setFlashMessage(null);
  }, []);

  const clearKeys = useCallback(() => {
    clearByokKeys();
    setKeysState({});
  }, []);

  const setFreeCalls = useCallback((free: FreeCallStatus | null) => {
    setFreeCallsState(free);
  }, []);

  const openFlash = useCallback((message?: string) => {
    if (message) setFlashMessage(message);
    setFlashOpen(true);
  }, []);

  const closeFlash = useCallback(() => {
    setFlashOpen(false);
  }, []);

  return (
    <ByokContext.Provider value={{
      keys,
      hasKeys: hasByokKeys(keys),
      freeCalls,
      flashOpen,
      flashMessage,
      setKeys,
      clearKeys,
      setFreeCalls,
      openFlash,
      closeFlash,
    }}>
      {children}
    </ByokContext.Provider>
  );
}

export const useByok = () => useContext(ByokContext);
