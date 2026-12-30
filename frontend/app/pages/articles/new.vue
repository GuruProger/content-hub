<script setup lang="ts">
import { computed, onMounted } from "vue";
import type { Article } from "~/types/api";
import type { ArticleFormInitial, ArticleFormPayload } from "~/components/ArticleForm.vue";
import { useArticleDraft } from "~/composables/useArticleDraft";
import { useUnsavedChanges } from "~/composables/useUnsavedChanges";
import { errorMessage, isApiError } from "~/utils/api-error";
import { coverFormData, type CoverChange } from "~/utils/covers";
import { formatDraftTime } from "~/utils/editor";

definePageMeta({ middleware: "auth" });
useHead({ title: "Write a story — Content Hub" });

const EMPTY_ARTICLE: ArticleFormInitial = {
  title: "",
  content: "",
  tags: [],
  is_published: false,
};

const api = useApi();
const auth = useAuth();

const loading = ref(false);
const formError = ref("");
const fieldErrors = ref<Record<string, string>>({});
const pendingCover = ref<CoverChange>({ file: null, remove: false });

function onCoverChange(change: CoverChange) {
  pendingCover.value = change;
}

const {
  renderedInitial,
  ready: draftReady,
  restored,
  formVersion,
  dirty,
  statusText,
  prime,
  onChange,
  discardLocalDraft,
  commitSuccess,
  removeStored,
} = useArticleDraft({
  userId: () => auth.user.value?.id ?? null,
  articleId: () => null,
});

const { armLeave, confirmLeave } = useUnsavedChanges(dirty, {
  onDiscard: () => discardLocalDraft(),
});

onMounted(() => {
  prime(EMPTY_ARTICLE);
});

const restoredLabel = computed(() => (restored.value ? formatDraftTime(restored.value.savedAt) : ""));

function discardRestoredDraft() {
  discardLocalDraft();
}

async function submit(payload: ArticleFormPayload) {
  if (!auth.user.value) return;
  loading.value = true;
  formError.value = "";
  fieldErrors.value = {};
  try {
    const created = await api.post<Article>("/api/v1/articles/", {
      title: payload.title,
      content: payload.content,
      user_id: auth.user.value.id,
      is_published: payload.is_published,
      tags: payload.tags,
    });
    if (pendingCover.value.file) {
      try {
        await api.put<Article>(`/api/v1/articles/${created.id}/cover`, coverFormData(pendingCover.value.file));
      } catch (coverError) {
        commitSuccess();
        armLeave();
        await navigateTo({
          path: `/articles/${created.id}/edit`,
          query: { coverError: errorMessage(coverError) },
        });
        return;
      }
    }
    commitSuccess();
    armLeave();
    await navigateTo(`/articles/${created.id}`);
  } catch (error) {
    if (isApiError(error)) {
      fieldErrors.value = error.fields || {};
      formError.value = error.message;
    } else {
      formError.value = errorMessage(error);
    }
  } finally {
    loading.value = false;
  }
}

function cancel() {
  if (!confirmLeave("Discard your unsaved changes?")) return;
  if (!dirty.value) removeStored();
  armLeave();
  navigateTo("/");
}
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="editor-shell">
      <div class="page-head">
        <p class="kicker">Newsroom</p>
        <h1>Write a story</h1>
        <p>File a new essay or note. You can keep it private as a draft and publish later.</p>
      </div>
      <div v-if="!draftReady" class="loading-block">Loading editor…</div>
      <template v-else>
        <div v-if="restored" class="editor-restore" role="status">
          <span>
            Local draft restored from {{ restoredLabel }}. Save the story to keep it, or discard the draft to return to
            a blank page.
          </span>
          <button type="button" class="editor-restore-discard" @click="discardRestoredDraft">
            Discard local draft
          </button>
        </div>
        <ArticleForm
          :key="formVersion"
          :initial="renderedInitial"
          submit-label="Save article"
          :loading="loading"
          :form-error="formError"
          :field-errors="fieldErrors"
          :status-text="statusText"
          @cover-change="onCoverChange"
          @submit="submit"
          @cancel="cancel"
          @change="onChange"
        />
      </template>
    </div>
  </main>
</template>
