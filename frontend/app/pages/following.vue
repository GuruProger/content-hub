<script setup lang="ts">
import type { Article, Page } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import { followingFeedQuery } from "~/utils/follows";

definePageMeta({ middleware: "auth" });

useHead({ title: "Following — Content Hub" });

const api = useApi();

const LIMIT = 10;

const articles = ref<Article[]>([]);
const total = ref(0);
const page = ref(1);
const loading = ref(true);
const errorText = ref("");

let requestId = 0;

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : (page.value - 1) * LIMIT + 1));
const rangeEnd = computed(() => (page.value - 1) * LIMIT + articles.value.length);

async function loadFollowing() {
  const current = ++requestId;
  loading.value = true;
  errorText.value = "";
  try {
    const response = await api.get<Page<Article>>("/api/v1/articles/following/", {
      query: followingFeedQuery(page.value, LIMIT),
    });
    if (current !== requestId) return;
    articles.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (current !== requestId) return;
    articles.value = [];
    total.value = 0;
    errorText.value = errorMessage(error);
  } finally {
    if (current === requestId) loading.value = false;
  }
}

function goToPage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || loading.value) return;
  page.value = nextPage;
  void loadFollowing();
}

onMounted(loadFollowing);
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="article-topbar">
      <NuxtLink to="/">← All stories</NuxtLink>
      <span>Following</span>
      <span>From writers you follow</span>
    </div>

    <header class="saved-head">
      <p class="kicker">Your feed</p>
      <h1>Following</h1>
      <p class="saved-lead">The latest published stories from the writers you follow, newest first.</p>
    </header>

    <div v-if="loading" class="loading-block">Loading following feed…</div>

    <template v-else-if="errorText">
      <section class="page-shell">
        <EmptyState title="Could not load your feed" :text="errorText">
          <PrimeButton label="Try again" @click="loadFollowing" />
        </EmptyState>
      </section>
    </template>

    <template v-else-if="articles.length === 0">
      <section class="page-shell">
        <EmptyState
          title="No stories from writers you follow yet"
          text="Follow writers from the directory or any profile to see their new stories here."
        >
          <NuxtLink to="/writers" class="link-btn"
            >Browse writers <span class="arr" aria-hidden="true">→</span></NuxtLink
          >
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <div class="profile-tabs">
        <span class="tab-btn is-active">Following</span>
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
            :disabled="page <= 1 || loading"
            @click="goToPage(page - 1)"
          />
          <PrimeButton
            label="Next →"
            class="btn-ghost btn-sm"
            :disabled="page >= totalPages || loading"
            @click="goToPage(page + 1)"
          />
        </div>
      </div>
    </template>
  </main>
</template>
