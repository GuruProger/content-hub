<script setup lang="ts">
import type { Article, UpdateArticlePayload } from "~/types/api";
import type { ArticleFormPayload } from "~/components/ArticleForm.vue";
import { errorMessage, isApiError } from "~/utils/api-error";

definePageMeta({ middleware: "auth" });
useHead({ title: "Edit story — Content Hub" });

const route = useRoute();
const api = useApi();
const auth = useAuth();

const article = ref<Article | null>(null);
const loadingArticle = ref(true);
const loadError = ref("");
const loadStatus = ref(0);
const notOwner = computed(
  () =>
    Boolean(article.value && auth.user.value && article.value.user_id !== auth.user.value.id),
);

const saving = ref(false);
const formError = ref("");
const fieldErrors = ref<Record<string, string>>({});

const initial = computed(() => {
  if (!article.value) return undefined;
  return {
    title: article.value.title,
    content: article.value.content || "",
    tags: article.value.tags.map((tag) => tag.name),
    is_published: article.value.is_published,
  };
});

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
    article.value = await api.get<Article>(`/api/v1/articles/${id}`, { auth: true });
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

function cancel() {
  if (article.value) navigateTo(`/articles/${article.value.id}`);
  else navigateTo("/");
}

onMounted(loadArticle);
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="editor-shell">
      <div v-if="loadingArticle" class="loading-block">Loading story…</div>
      <EmptyState v-else-if="loadError" :title="loadStatus === 404 ? 'Article not found' : 'Could not load this article'" :text="loadError">
        <NuxtLink to="/" class="link-btn">Back to all stories <span class="arr">→</span></NuxtLink>
      </EmptyState>
      <template v-else-if="article && notOwner">
        <EmptyState title="No access" text="You can only edit your own stories.">
          <NuxtLink :to="`/articles/${article.id}`" class="link-btn">Read the story <span class="arr">→</span></NuxtLink>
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
        <ArticleForm
          :initial="initial"
          submit-label="Save changes"
          :loading="saving"
          :form-error="formError"
          :field-errors="fieldErrors"
          @submit="submit"
          @cancel="cancel"
        />
      </template>
    </div>
  </main>
</template>
