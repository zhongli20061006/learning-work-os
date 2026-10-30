const UI_PREFERENCES_KEY = "learning-os-ui-preferences-v1";
const LEGACY_DISCUSSION_KEY = "learning-os-work-discussion-open";

export interface UiPreferences {
  version: 1;
  navigationCollapsed: boolean;
  workDiscussionOpen?: boolean;
}

const defaults: UiPreferences = {
  version: 1,
  navigationCollapsed: false,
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
            ...(typeof value.navigationCollapsed === "boolean"
              ? { navigationCollapsed: value.navigationCollapsed }
              : {}),
            ...(typeof value.workDiscussionOpen === "boolean"
              ? { workDiscussionOpen: value.workDiscussionOpen }
              : {}),
          };
        }
      }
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

export function readUiPreferences(): UiPreferences {
  return readStoredPreferences();
}

export function setUiPreference<K extends keyof Omit<UiPreferences, "version">>(
  key: K,
  value: UiPreferences[K],
): void {
  try {
    const current = readStoredPreferences();
    localStorage.setItem(
      UI_PREFERENCES_KEY,
      JSON.stringify({ ...current, [key]: value }),
    );
  } catch {
    // The interface remains usable when browser storage is unavailable.
  }
}
