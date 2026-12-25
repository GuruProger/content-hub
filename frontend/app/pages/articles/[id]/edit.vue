<script setup lang="ts">
import { computed, onMounted } from "vue";
import type { Article, UpdateArticlePayload } from "~/types/api";
import type { ArticleFormInitial, ArticleFormPayload } from "~/components/ArticleForm.vue";
import { useArticleDraft } from "~/composables/useArticleDraft";
import { useUnsavedChanges } from "~/composables/useUnsavedChanges";
import { errorMessage, isApiError } from "~/utils/api-error";
import { formatDraftTime } from "~/utils/editor";

definePageMeta({ middleware: "auth" });
useHead({ title: "Edit story — Content Hub" });

const route = useRoute();
const api = useApi();
const auth = useAuth();

const article = ref<Article | null>(null);
const loadingArticle = ref(true);
const loadError = ref("");
const loadStatus = ref(0);
const notOwner = computed(() =>
  Boolean(article.value && auth.user.value && article.value.user_id !== auth.user.value.id),
);

const saving = ref(false);
const formError = ref("");
const fieldErrors = ref<Record<string, string>>({});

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
  articleId: () => article.value?.id ?? null,
});

const { armLeave, confirmLeave } = useUnsavedChanges(dirty, {
  onDiscard: () => discardLocalDraft(),
});

function articleFields(target: Article): ArticleFormInitial {
  return {
    title: target.title,
    content: target.content || "",
    tags: target.tags.map((tag) => tag.name),
    is_published: target.is_published,
  };
}

const restoredLabel = computed(() => (restored.value ? formatDraftTime(restored.value.savedAt) : ""));

async function loadArticle() {
  loadingArticle.value = true;
  loadError.value = "";
  loadStatus.value = 0;
  const id = Number(route.params.id);
  if (!Number.isInteger(id) || id <= 0) {
    loadStatus.value = 404;
    loadError.value = "Article not found.";
    loadingArticle.value = false;
    return;
  }
  try {
    const loaded = await api.get<Article>(`/api/v1/articles/${id}`, { auth: true });
    article.value = loaded;
    if (auth.user.value && loaded.user_id === auth.user.value.id) {
      prime(articleFields(loaded));
    }
  } catch (error) {
    if (isApiError(error)) {
      loadStatus.value = error.status;
      loadError.value = error.message;
    } else {
      loadError.value = errorMessage(error);
    }
  } finally {
    loadingArticle.value = false;
  }
}

async function submit(payload: ArticleFormPayload) {
  if (!article.value) return;
  saving.value = true;
  formError.value = "";
  fieldErrors.value = {};
  try {
    const original = article.value;
    const changes: UpdateArticlePayload = {};
    if (payload.title !== original.title) changes.title = payload.title;
    if (payload.content !== (original.content || "")) changes.content = payload.content;
    if (payload.is_published !== original.is_published) changes.is_published = payload.is_published;
    const originalTags = original.tags.map((tag) => tag.name);
    if (payload.tags.join(",") !== originalTags.join(",")) changes.tags = payload.tags;
    if (Object.keys(changes).length > 0) {
      await api.patch<Article>(`/api/v1/articles/${original.id}`, changes);
    }
    commitSuccess();
    armLeave();
    await navigateTo(`/articles/${original.id}`);
  } catch (error) {
    if (isApiError(error)) {
      fieldErrors.value = error.fields || {};
      formError.value = error.message;
    } else {
      formError.value = errorMessage(error);
    }
  } finally {
    saving.value = false;
  }
}

function discardRestoredDraft() {
  discardLocalDraft();
}

function cancel() {
  if (article.value) {
    if (!confirmLeave("Discard your unsaved changes?")) return;
    if (!dirty.value) removeStored();
    armLeave();
    navigateTo(`/articles/${article.value.id}`);
  } else {
    navigateTo("/");
  }
}

onMounted(loadArticle);
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="editor-shell">
      <div v-if="loadingArticle" class="loading-block">Loading story…</div>
      <EmptyState
        v-else-if="loadError"
        :title="loadStatus === 404 ? 'Article not found' : 'Could not load this article'"
        :text="loadError"
      >
        <NuxtLink to="/" class="link-btn">Back to all stories <span class="arr">→</span></NuxtLink>
      </EmptyState>
      <template v-else-if="article && notOwner">
        <EmptyState title="No access" text="You can only edit your own stories.">
          <NuxtLink :to="`/articles/${article.id}`" class="link-btn"
            >Read the story <span class="arr">→</span></NuxtLink
          >
        </EmptyState>
      </template>
      <template v-else-if="article">
        <div class="page-head">
          <p class="kicker">Newsroom · Edit</p>
          <h1>Edit story</h1>
          <p>
            {{ article.is_published ? "This story is published." : "This story is a private draft." }}
            Update the text, tags or publishing state.
          </p>
        </div>
        <div v-if="!draftReady" class="loading-block">Loading editor…</div>
        <template v-else>
          <div v-if="restored" class="editor-restore" role="status">
            <span>
              Local draft restored from {{ restoredLabel }}. Save the story to keep it, or discard the draft to return
              to the saved version.
            </span>
            <button type="button" class="editor-restore-discard" @click="discardRestoredDraft">
              Discard local draft
            </button>
          </div>
          <ArticleForm
            :key="formVersion"
            :initial="renderedInitial"
            submit-label="Save changes"
            :loading="saving"
            :form-error="formError"
            :field-errors="fieldErrors"
            :status-text="statusText"
            @submit="submit"
            @cancel="cancel"
            @change="onChange"
          />
        </template>
      </template>
    </div>
  </main>
</template>
