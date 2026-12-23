<script setup lang="ts">
import type { Article, Page, UserPublic } from "~/types/api";
import { errorMessage, isApiError } from "~/utils/api-error";
import { formatDate } from "~/utils/format";

const route = useRoute();
const api = useApi();
const auth = useAuth();

const LIMIT = 10;

type ArticleFilter = "all" | "published" | "drafts";

const profile = ref<UserPublic | null>(null);
const loadingProfile = ref(true);
const profileStatus = ref(0);
const profileError = ref("");

const articles = ref<Article[]>([]);
const total = ref(0);
const articlesLoading = ref(false);
const articlesError = ref("");
const filter = ref<ArticleFilter>("all");
const page = ref(1);
const showSettings = ref(false);

const userId = computed(() => {
  const raw = Number(route.params.id);
  return Number.isInteger(raw) && raw > 0 ? raw : 0;
});

const isOwner = computed(
  () => Boolean(profile.value && auth.user.value && profile.value.id === auth.user.value.id),
);

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : (page.value - 1) * LIMIT + 1));
const rangeEnd = computed(() => (page.value - 1) * LIMIT + articles.value.length);

const profileKicker = computed(() => (isOwner.value ? "Your desk" : "Contributor"));

useHead({
  title: computed(() =>
    profile.value ? `${profile.value.username} — Content Hub` : "Profile — Content Hub",
  ),
});

async function loadProfile(options: { silent?: boolean } = {}) {
  const silent = options.silent === true;
  if (!silent) {
    loadingProfile.value = true;
    profileStatus.value = 0;
    profileError.value = "";
    profile.value = null;
  }
  if (!userId.value) {
    profileStatus.value = 404;
    profileError.value = "User not found.";
    loadingProfile.value = false;
    return;
  }
  try {
    profile.value = await api.get<UserPublic>(`/api/v1/users/${userId.value}`, { auth: false });
  } catch (error) {
    if (isApiError(error)) {
      profileStatus.value = error.status;
      profileError.value = error.message;
    } else {
      profileError.value = errorMessage(error);
    }
  } finally {
    loadingProfile.value = false;
  }
}

async function loadArticles(options: { silent?: boolean } = {}) {
  if (!userId.value) return;
  if (!options.silent) articlesLoading.value = true;
  articlesError.value = "";
  try {
    const query: Record<string, string | number | boolean> = {
      limit: LIMIT,
      offset: (page.value - 1) * LIMIT,
    };
    if (isOwner.value) {
      if (filter.value === "published") query.published = true;
      if (filter.value === "drafts") query.published = false;
    } else {
      query.published = true;
    }
    const response = await api.get<Page<Article>>(`/api/v1/articles/user/${userId.value}`, {
      query,
    });
    articles.value = response.items;
    total.value = response.total;
  } catch (error) {
    articles.value = [];
    total.value = 0;
    articlesError.value = errorMessage(error);
  } finally {
    articlesLoading.value = false;
  }
}

async function loadAll() {
  await loadProfile();
  if (profile.value) {
    if (!isOwner.value) filter.value = "published";
    page.value = 1;
    await loadArticles();
  }
}

function setFilter(next: ArticleFilter) {
  filter.value = next;
  page.value = 1;
  loadArticles();
}

function goToPage(nextPage: number) {
  page.value = nextPage;
  loadArticles();
}

async function onSettingsUpdated() {
  // Refresh in place so the settings panel and its success message stay mounted.
  await loadProfile({ silent: true });
  await loadArticles({ silent: true });
}

function closeSettings() {
  showSettings.value = false;
}

const emptyTitle = computed(() => {
  if (isOwner.value) {
    if (filter.value === "drafts") return "No drafts yet";
    if (filter.value === "published") return "No published stories yet";
    return "No stories yet";
  }
  return "No published stories yet";
});

const emptyText = computed(() => {
  if (isOwner.value) {
    if (filter.value === "drafts") return "Private drafts you start will appear here.";
    if (filter.value === "published") return "Publish a draft to see it on your public profile.";
    return "Start a draft or publish your first story.";
  }
  return "This writer hasn't published anything yet.";
});

watch(
  () => route.params.id,
  () => {
    loadAll();
  },
  { immediate: true },
);

watch(
  () => auth.user.value?.id,
  () => {
    if (!loadingProfile.value && profile.value) {
      loadAll();
    }
  },
);
</script>

<template>
  <main class="wrap">
    <div v-if="loadingProfile" class="loading-block">Loading profile…</div>

    <template v-else-if="profileError || !profile">
      <section class="page-shell">
        <EmptyState
          :title="profileStatus === 404 ? 'User not found' : 'Could not load this profile'"
          :text="profileError"
        >
          <NuxtLink to="/" class="link-btn">All stories <span class="arr">→</span></NuxtLink>
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <header class="profile-head">
        <div class="profile-identity">
          <AvatarBadge :username="profile.username" :avatar="profile.avatar" :size="84" />
          <div>
            <p class="kicker">{{ profileKicker }}</p>
            <h1>{{ profile.username }}</h1>
            <div class="profile-meta">
              Joined {{ formatDate(profile.created_at) }}<br />
              Rating {{ profile.rating }}
            </div>
          </div>
        </div>
        <div class="profile-bio">
          <p v-if="profile.bio">{{ profile.bio }}</p>
          <p v-else class="field-hint">
            {{ isOwner ? "Your bio is empty." : "This writer has not added a bio yet." }}
          </p>
        </div>
        <div v-if="isOwner" class="profile-actions">
          <PrimeButton
            :label="showSettings ? 'Close settings' : 'Edit profile'"
            :class="showSettings ? 'btn-ghost' : ''"
            @click="showSettings = !showSettings"
          />
        </div>
      </header>

      <ProfileSettings
        v-if="isOwner && showSettings"
        :profile="profile"
        @updated="onSettingsUpdated"
      />
      <div v-if="isOwner && showSettings" class="form-actions" style="margin-top: -28px">
        <NuxtLink to="/articles/new" class="link-btn">Write a new story <span class="arr">→</span></NuxtLink>
        <PrimeButton label="Close settings" class="btn-ghost" @click="closeSettings" />
      </div>

      <section aria-labelledby="profile-stories-title">
        <div class="profile-tabs">
          <h2 id="profile-stories-title" class="sr-only">Stories</h2>
          <div v-if="isOwner" class="tab-group" role="tablist" aria-label="Filter stories">
            <button
              type="button"
              role="tab"
              class="tab-btn"
              :class="{ 'is-active': filter === 'all' }"
              :aria-selected="filter === 'all'"
              @click="setFilter('all')"
            >
              All
            </button>
            <button
              type="button"
              role="tab"
              class="tab-btn"
              :class="{ 'is-active': filter === 'published' }"
              :aria-selected="filter === 'published'"
              @click="setFilter('published')"
            >
              Published
            </button>
            <button
              type="button"
              role="tab"
              class="tab-btn"
              :class="{ 'is-active': filter === 'drafts' }"
              :aria-selected="filter === 'drafts'"
              @click="setFilter('drafts')"
            >
              Drafts
            </button>
          </div>
          <span v-else class="tab-btn is-active">Published stories</span>
          <span class="pager-info">
            {{ total }} {{ total === 1 ? "story" : "stories" }}
          </span>
        </div>

        <div v-if="articlesLoading" class="loading-block">Loading stories…</div>
        <div v-else-if="articlesError" class="alert alert-error" role="alert">
          {{ articlesError }}
          <PrimeButton label="Retry" class="btn-ghost btn-sm" @click="loadArticles()" />
        </div>
        <EmptyState v-else-if="articles.length === 0" :title="emptyTitle" :text="emptyText">
          <PrimeButton
            v-if="isOwner"
            label="Write a story"
            @click="navigateTo('/articles/new')"
          />
        </EmptyState>
        <template v-else>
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
      </section>
    </template>
  </main>
</template>
