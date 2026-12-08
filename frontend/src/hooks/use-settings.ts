import { useCallback, useSyncExternalStore } from "react";
import type { SourceMode } from "@/api/types";

interface Settings {
  model: string;
  topK: number;
  workspaceId: string;
  sourceMode: SourceMode;
  theme: "light" | "dark";
  reducedMotion: boolean;
}

const STORAGE_KEY = "citevault-settings";
const DEFAULTS: Settings = {
  model: "qwen2.5-coder:3b",
  topK: 5,
  workspaceId: "default",
  sourceMode: "all",
  theme: "light",
  reducedMotion: false,
};

// BUG FIX: useSyncExternalStore compares snapshots with Object.is().
// BEFORE: getSnapshot() returned a new object on every call, causing
//         infinite re-renders because Object.is({}, {}) is always false.
// AFTER:  Cache the last parsed value and only create a new object when
//         the raw JSON string actually changes.
let _cachedRaw: string | null = null;
let _cachedSettings: Settings = DEFAULTS;

function getSnapshot(): Settings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw !== _cachedRaw) {
      _cachedRaw = raw;
      _cachedSettings = raw ? { ...DEFAULTS, ...JSON.parse(raw) } : DEFAULTS;
    }
    return _cachedSettings;
  } catch {
    return DEFAULTS;
  }
}

let listeners: Array<() => void> = [];
function subscribe(cb: () => void) {
  listeners.push(cb);
  return () => {
    listeners = listeners.filter((l) => l !== cb);
  };
}
function emitChange() {
  listeners.forEach((l) => l());
}

export function useSettings() {
  const settings = useSyncExternalStore(subscribe, getSnapshot, () => DEFAULTS);

  const update = useCallback((patch: Partial<Settings>) => {
    const next = { ...getSnapshot(), ...patch };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    emitChange();
  }, []);

  return { settings, update };
}

// WHY this lineup (April 2026): OpenAI retired GPT-4 / GPT-3.5 Turbo for new
// work; the current fast tier is the GPT-5 family. Ordered by recommended
// default first (balanced) -> ultra-fast -> premium -> long-context -> other.
//
// PATTERN: label = short canonical name (fits one line in the sidebar pill);
//          hint  = one-word tier descriptor rendered dimmer beside the label.
//          Splitting them keeps menu items from wrapping and keeps the
//          radio-item checkmark aligned to a single row.
export const MODEL_OPTIONS = [
  { label: "qwen2.5-coder:3b", hint: "local default", value: "qwen2.5-coder:3b" },
  { label: "llama3.2:3b", hint: "local", value: "llama3.2:3b" },
  { label: "llama3", hint: "local", value: "llama3" },
  { label: "mistral", hint: "local", value: "mistral" },
  { label: "phi3", hint: "local", value: "phi3" },
] as const;
