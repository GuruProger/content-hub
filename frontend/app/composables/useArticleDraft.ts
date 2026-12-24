import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import type { ArticleFormPayload } from "~/components/ArticleForm.vue";
import {
  DRAFT_AUTOSAVE_DELAY,
  draftFields,
  draftStatusText,
  draftStorageKey,
  isArticleDirty,
  parseStoredDraft,
  restorableDraft,
  serializeDraft,
  type EditorFields,
  type StoredDraft,
} from "~/utils/editor";

function cloneFields(fields: EditorFields): EditorFields {
  return {
    title: fields.title,
    content: fields.content,
    tags: [...fields.tags],
    is_published: fields.is_published,
  };
}

export function useArticleDraft(options: {
  userId: () => number | null;
  articleId: () => number | null;
}) {
  const baseline = ref<EditorFields>({
    title: "",
    content: "",
    tags: [],
    is_published: false,
  });
  const renderedInitial = ref<EditorFields>(cloneFields(baseline.value));
  const latest = ref<EditorFields>(cloneFields(baseline.value));
  const ready = ref(false);
  const restored = ref<StoredDraft | null>(null);
  const draftSavedAt = ref<number | null>(null);
  const autosaveUnavailable = ref(false);
  const formVersion = ref(0);

  let timer: ReturnType<typeof setTimeout> | null = null;
  let primedKey: string | null = null;

  const dirty = computed(
    () => ready.value && isArticleDirty(baseline.value, latest.value),
  );

  const statusText = computed(() =>
    draftStatusText({
      dirty: dirty.value,
      draftSavedAt: draftSavedAt.value,
      restoredAt: restored.value?.savedAt ?? null,
      unavailable: autosaveUnavailable.value,
    }),
  );

  function storageKey(): string | null {
    // Once primed, keep using the user/article key captured at that moment so
    // discarding or cleaning up a draft still works after logout clears auth.user.
    if (primedKey) return primedKey;
    const userId = options.userId();
    if (!userId) return null;
    return draftStorageKey(userId, options.articleId());
  }

  function removeStored(): void {
    if (!import.meta.client) return;
    const key = storageKey();
    if (!key) return;
    try {
      window.localStorage.removeItem(key);
    } catch {
      // Storage can be blocked by browser privacy settings; keep editing in memory.
    }
  }

  function readStored(): string | null {
    if (!import.meta.client) return null;
    const key = storageKey();
    if (!key) return null;
    try {
      return window.localStorage.getItem(key);
    } catch {
      autosaveUnavailable.value = true;
      return null;
    }
  }

  function clearTimer(): void {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  }

  function persistNow(): void {
    if (!import.meta.client || !ready.value || !dirty.value) return;
    const key = storageKey();
    if (!key) return;
    const savedAt = Date.now();
    try {
      window.localStorage.setItem(key, serializeDraft(latest.value, savedAt));
      draftSavedAt.value = savedAt;
      autosaveUnavailable.value = false;
    } catch {
      autosaveUnavailable.value = true;
    }
  }

  function schedulePersist(): void {
    clearTimer();
    if (!dirty.value) {
      removeStored();
      draftSavedAt.value = null;
      restored.value = null;
      return;
    }
    timer = setTimeout(() => {
      timer = null;
      persistNow();
    }, DRAFT_AUTOSAVE_DELAY);
  }

  /**
   * Set the server baseline and restore any differing local draft.
   * Call once after auth user (and, for edits, the article) is available.
   */
  function prime(base: EditorFields): StoredDraft | null {
    const userId = options.userId();
    primedKey = userId ? draftStorageKey(userId, options.articleId()) : null;
    const serverFields = cloneFields(base);
    baseline.value = serverFields;
    renderedInitial.value = cloneFields(serverFields);
    latest.value = cloneFields(serverFields);
    restored.value = null;
    draftSavedAt.value = null;
    autosaveUnavailable.value = false;
    ready.value = true;

    const raw = readStored();
    const parsed = parseStoredDraft(raw);
    const draft = restorableDraft(serverFields, parsed);
    if (!draft) {
      if (raw) removeStored();
      formVersion.value += 1;
      return null;
    }
    restored.value = draft;
    draftSavedAt.value = draft.savedAt;
    const fields = draftFields(draft);
    renderedInitial.value = cloneFields(fields);
    latest.value = cloneFields(fields);
    formVersion.value += 1;
    return draft;
  }

  function onChange(payload: ArticleFormPayload): void {
    latest.value = cloneFields(payload);
    schedulePersist();
  }

  function discardLocalDraft(): void {
    clearTimer();
    removeStored();
    restored.value = null;
    draftSavedAt.value = null;
    autosaveUnavailable.value = false;
    renderedInitial.value = cloneFields(baseline.value);
    latest.value = cloneFields(baseline.value);
    formVersion.value += 1;
  }

  function commitSuccess(): void {
    clearTimer();
    removeStored();
    baseline.value = cloneFields(latest.value);
    renderedInitial.value = cloneFields(latest.value);
    restored.value = null;
    draftSavedAt.value = null;
  }

  function flush(): void {
    clearTimer();
    if (dirty.value) persistNow();
  }

  function onPageHide(): void {
    flush();
  }

  onMounted(() => {
    if (import.meta.client) window.addEventListener("pagehide", onPageHide);
  });

  onBeforeUnmount(() => {
    clearTimer();
    if (import.meta.client) window.removeEventListener("pagehide", onPageHide);
  });

  return {
    baseline,
    renderedInitial,
    latest,
    ready,
    restored,
    draftSavedAt,
    autosaveUnavailable,
    formVersion,
    dirty,
    statusText,
    prime,
    onChange,
    flush,
    discardLocalDraft,
    commitSuccess,
    removeStored,
  };
}

export type UseArticleDraftReturn = ReturnType<typeof useArticleDraft>;
