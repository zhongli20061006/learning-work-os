import {useSyncExternalStore} from "react";

export const themes = ["paper", "tech-light", "tech-dark"] as const;
export type Theme = typeof themes[number];
const isTheme = (value: unknown): value is Theme => themes.some(theme => value === theme);

const UI_PREFERENCES_KEY = "learning-os-ui-preferences-v1";
const LEGACY_DISCUSSION_KEY = "learning-os-work-discussion-open";

export interface UiPreferences {
  version: 1;
  navigationCollapsed: boolean;
  theme: Theme;
  pdfTone: "soft" | "original";
  workDiscussionOpen?: boolean;
}

const defaults: UiPreferences = {
  version: 1,
  navigationCollapsed: false,
  theme: "paper",
  pdfTone: "soft",
};

function readStoredPreferences(): UiPreferences {
  try {
    const raw = localStorage.getItem(UI_PREFERENCES_KEY);
    if (raw) {
      const parsed: unknown = JSON.parse(raw);
      if (parsed && typeof parsed === "object") {
        const value = parsed as Partial<UiPreferences>;
        if (value.version === 1) {
          return {
            ...defaults,
            theme: isTheme(value.theme) ? value.theme : defaults.theme,
            pdfTone: value.pdfTone === "original" ? "original" : defaults.pdfTone,
            ...(typeof value.navigationCollapsed === "boolean"
              ? { navigationCollapsed: value.navigationCollapsed }
              : {}),
            ...(typeof value.workDiscussionOpen === "boolean"
              ? { workDiscussionOpen: value.workDiscussionOpen }
              : {}),
          };
        }
      }
      return defaults;
    }

    const legacyDiscussion = localStorage.getItem(LEGACY_DISCUSSION_KEY);
    const migrated: UiPreferences = {
      ...defaults,
      ...(legacyDiscussion === null
        ? {}
        : { workDiscussionOpen: legacyDiscussion !== "false" }),
    };
    if (legacyDiscussion !== null) {
      // Keep the prior key intact. It is only read during this one-time migration.
      localStorage.setItem(UI_PREFERENCES_KEY, JSON.stringify(migrated));
    }
    return migrated;
  } catch {
    return defaults;
  }
}

let current = readStoredPreferences();
const initialTheme = document.documentElement.dataset.theme;
if (isTheme(initialTheme)) current = {...current, theme: initialTheme};
const listeners = new Set<() => void>();
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {listeners.delete(listener);};
}

export function usePdfTone() {
  return useSyncExternalStore(subscribe, () => current.pdfTone);
}

export function useTheme() {
  return useSyncExternalStore(subscribe, () => current.theme);
}

export function applyTheme(theme: Theme) {
  if (!isTheme(theme)) return;
  const root = document.documentElement;
  root.dataset.theme = theme;
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (meta) meta.content = getComputedStyle(root).getPropertyValue("--canvas").trim();
  setUiPreference("theme", theme);
}

export function readUiPreferences(): UiPreferences {
  return current;
}

export function setUiPreference<K extends keyof Omit<UiPreferences, "version">>(
  key: K,
  value: UiPreferences[K],
): void {
  current = {...current, [key]: value};
  listeners.forEach(notify => notify());
  try {
    localStorage.setItem(UI_PREFERENCES_KEY, JSON.stringify(current));
  } catch {
    // The interface remains usable when browser storage is unavailable.
  }
}
