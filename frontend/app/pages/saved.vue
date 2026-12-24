<script setup lang="ts">
import type { Article, Page } from "~/types/api";
import { errorMessage, isApiError } from "~/utils/api-error";
import { pageAfterRemoval } from "~/utils/bookmarks";

definePageMeta({ middleware: "auth" });

useHead({ title: "Saved stories — Content Hub" });

const api = useApi();

const LIMIT = 10;

const articles = ref<Article[]>([]);
const total = ref(0);
const page = ref(1);
const loading = ref(true);
const errorText = ref("");
const actionError = ref("");
const removingId = ref<number | null>(null);

let savedRequestId = 0;

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : (page.value - 1) * LIMIT + 1));
const rangeEnd = computed(() => (page.value - 1) * LIMIT + articles.value.length);

async function loadSaved() {
  const requestId = ++savedRequestId;
  loading.value = true;
  errorText.value = "";
  try {
    const response = await api.get<Page<Article>>("/api/v1/bookmarks/", {
      query: {
        limit: LIMIT,
        offset: (page.value - 1) * LIMIT,
      },
    });
    if (requestId !== savedRequestId) return;
    articles.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (requestId !== savedRequestId) return;
    articles.value = [];
    total.value = 0;
    errorText.value = errorMessage(error);
  } finally {
    if (requestId === savedRequestId) loading.value = false;
  }
}

function goToPage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || loading.value) return;
  page.value = nextPage;
  void loadSaved();
}

async function removeSaved(article: Article) {
  if (removingId.value !== null) return;
  removingId.value = article.id;
  actionError.value = "";
  let removed = false;
  try {
    await api.del(`/api/v1/bookmarks/${article.id}`);
    removed = true;
  } catch (error) {
    if (isApiError(error) && error.status === 404) {
      removed = true;
    } else {
      actionError.value = errorMessage(error);
    }
  } finally {
    removingId.value = null;
  }
  if (!removed) return;
  articles.value = articles.value.filter((item) => item.id !== article.id);
  total.value = Math.max(0, total.value - 1);
  const nextPage = pageAfterRemoval({
    page: page.value,
    limit: LIMIT,
    remainingOnPage: articles.value.length,
    totalAfter: total.value,
  });
  if (nextPage !== null) {
    page.value = nextPage;
    await loadSaved();
  }
}

onMounted(loadSaved);
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="article-topbar">
      <NuxtLink to="/">← All stories</NuxtLink>
      <span>Reading list</span>
      <span>Private to you</span>
    </div>

    <header class="saved-head">
      <p class="kicker">Your reading list</p>
      <h1>Saved stories</h1>
      <p class="saved-lead">
        Stories you bookmarked for later. Only you can see this list.
      </p>
    </header>

    <p v-if="actionError" class="alert alert-error" role="alert">{{ actionError }}</p>

    <div v-if="loading" class="loading-block">Loading saved stories…</div>

    <template v-else-if="errorText">
      <section class="page-shell">
        <EmptyState title="Could not load saved stories" :text="errorText">
          <PrimeButton label="Try again" @click="loadSaved" />
        </EmptyState>
      </section>
    </template>

    <template v-else-if="articles.length === 0">
      <section class="page-shell">
        <EmptyState
          title="No saved stories yet"
          text="Tap Save on any story to keep it here for later."
        >
          <PrimeButton label="Explore stories" @click="navigateTo('/')" />
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <div class="profile-tabs">
        <span class="tab-btn is-active">Saved</span>
        <span class="pager-info">
          {{ total }} {{ total === 1 ? "story" : "stories" }}
          <template v-if="totalPages > 1"> · Page {{ page }} of {{ totalPages }}</template>
        </span>
      </div>

      <ol class="stories">
        <StoryRow
          v-for="(article, index) in articles"
          :key="article.id"
          :article="article"
          :index="(page - 1) * LIMIT + index"
          :on-toggle-save="removeSaved"
        />
      </ol>

      <div class="pager">
        <span class="pager-info">
          Showing {{ rangeStart }}–{{ rangeEnd }} of {{ total }}
          <template v-if="totalPages > 1"> · Page {{ page }} of {{ totalPages }}</template>
        </span>
        <div class="pager-actions">
          <PrimeButton
            label="← Prev"
            class="btn-ghost btn-sm"
            :disabled="page <= 1"
            @click="goToPage(page - 1)"
          />
          <PrimeButton
            label="Next →"
            class="btn-ghost btn-sm"
            :disabled="page >= totalPages"
            @click="goToPage(page + 1)"
          />
        </div>
      </div>
    </template>
  </main>
</template>
