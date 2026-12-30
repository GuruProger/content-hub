<script setup lang="ts">
import { nextTick } from "vue";
import type { Article, CommentOut, Page, UserPublic } from "~/types/api";
import { errorMessage, isApiError } from "~/utils/api-error";
import { commentPreview } from "~/utils/comments";
import { followersLabel, followingLabel } from "~/utils/follows";
import { formatDate, relativeTime } from "~/utils/format";
import { buildAuthorFeedUrl } from "~/utils/feed";

const route = useRoute();
const api = useApi();
const auth = useAuth();
const config = useRuntimeConfig();

const LIMIT = 10;

type ArticleFilter = "all" | "published" | "drafts";
type ProfileSection = "stories" | "comments";

const profile = ref<UserPublic | null>(null);
const authorFeedUrl = computed(() =>
  profile.value ? buildAuthorFeedUrl(String(config.public.apiBase || ""), profile.value.id) : "",
);
const loadingProfile = ref(true);
const profileStatus = ref(0);
const profileError = ref("");

const section = ref<ProfileSection>("stories");

const articles = ref<Article[]>([]);
const total = ref(0);
const articlesLoading = ref(false);
const articlesError = ref("");
const filter = ref<ArticleFilter>("all");
const page = ref(1);

const comments = ref<CommentOut[]>([]);
const commentsTotal = ref(0);
const commentsPage = ref(1);
const commentsLoading = ref(false);
const commentsError = ref("");
const commentsLoaded = ref(false);

const showSettings = ref(false);

const userId = computed(() => {
  const raw = Number(route.params.id);
  return Number.isInteger(raw) && raw > 0 ? raw : 0;
});

const isOwner = computed(() => Boolean(profile.value && auth.user.value && profile.value.id === auth.user.value.id));

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : (page.value - 1) * LIMIT + 1));
const rangeEnd = computed(() => (page.value - 1) * LIMIT + articles.value.length);

const commentsTotalPages = computed(() => Math.max(1, Math.ceil(commentsTotal.value / LIMIT)));
const commentsRangeStart = computed(() => (commentsTotal.value === 0 ? 0 : (commentsPage.value - 1) * LIMIT + 1));
const commentsRangeEnd = computed(() => (commentsPage.value - 1) * LIMIT + comments.value.length);

const commentsEmptyText = computed(() =>
  isOwner.value
    ? "Comments you leave on stories will appear here."
    : "This writer hasn't commented on any stories yet.",
);

const profileKicker = computed(() => (isOwner.value ? "Your desk" : "Contributor"));

useHead({
  title: computed(() => (profile.value ? `${profile.value.username} — Content Hub` : "Profile — Content Hub")),
});

let profileRequestId = 0;
let articlesRequestId = 0;
let commentsRequestId = 0;
let allRequestId = 0;

async function loadProfile(options: { silent?: boolean } = {}) {
  const requestId = ++profileRequestId;
  const silent = options.silent === true;
  if (!silent) {
    loadingProfile.value = true;
    profileStatus.value = 0;
    profileError.value = "";
    profile.value = null;
  }
  if (!userId.value) {
    if (requestId !== profileRequestId) return;
    profileStatus.value = 404;
    profileError.value = "User not found.";
    loadingProfile.value = false;
    return;
  }
  try {
    const loaded = await api.get<UserPublic>(`/api/v1/users/${userId.value}`);
    if (requestId !== profileRequestId) return;
    profile.value = loaded;
  } catch (error) {
    if (requestId !== profileRequestId) return;
    if (isApiError(error)) {
      profileStatus.value = error.status;
      profileError.value = error.message;
    } else {
      profileError.value = errorMessage(error);
    }
  } finally {
    if (requestId === profileRequestId) {
      loadingProfile.value = false;
    }
  }
}

async function loadArticles(options: { silent?: boolean } = {}) {
  if (!userId.value) return;
  const requestId = ++articlesRequestId;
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
    if (requestId !== articlesRequestId) return;
    articles.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (requestId !== articlesRequestId) return;
    articles.value = [];
    total.value = 0;
    articlesError.value = errorMessage(error);
  } finally {
    if (requestId === articlesRequestId) {
      articlesLoading.value = false;
    }
  }
}

async function loadComments(options: { silent?: boolean } = {}) {
  if (!userId.value) return;
  const requestId = ++commentsRequestId;
  if (!options.silent) commentsLoading.value = true;
  commentsError.value = "";
  try {
    const response = await api.get<Page<CommentOut>>(`/api/v1/comments/user/${userId.value}`, {
      query: {
        limit: LIMIT,
        offset: (commentsPage.value - 1) * LIMIT,
        order: "desc",
      },
    });
    if (requestId !== commentsRequestId) return;
    comments.value = response.items;
    commentsTotal.value = response.total;
    commentsLoaded.value = true;
  } catch (error) {
    if (requestId !== commentsRequestId) return;
    comments.value = [];
    commentsTotal.value = 0;
    commentsError.value = errorMessage(error);
  } finally {
    if (requestId === commentsRequestId) commentsLoading.value = false;
  }
}

async function loadAll() {
  const requestId = ++allRequestId;
  // Invalidate any in-flight article/comments request from the previous route/profile.
  articlesRequestId += 1;
  commentsRequestId += 1;
  articlesLoading.value = false;
  commentsLoading.value = false;
  section.value = "stories";
  comments.value = [];
  commentsTotal.value = 0;
  commentsPage.value = 1;
  commentsLoaded.value = false;
  commentsError.value = "";
  await loadProfile();
  if (requestId !== allRequestId) return;
  if (profile.value) {
    if (!isOwner.value) filter.value = "published";
    page.value = 1;
    await loadArticles();
  }
}

function selectSection(next: ProfileSection) {
  if (section.value === next) return;
  section.value = next;
  if (next === "comments" && !commentsLoaded.value) {
    loadComments();
  }
}

function goToCommentsPage(nextPage: number) {
  commentsPage.value = nextPage;
  loadComments();
}

const SECTION_ORDER: ProfileSection[] = ["stories", "comments"];
const sectionTabRefs: Record<ProfileSection, HTMLButtonElement | null> = {
  stories: null,
  comments: null,
};

function setSectionTabRef(tab: ProfileSection, el: unknown) {
  sectionTabRefs[tab] = typeof HTMLButtonElement !== "undefined" && el instanceof HTMLButtonElement ? el : null;
}

function onSectionKeydown(event: KeyboardEvent, current: ProfileSection) {
  const index = SECTION_ORDER.indexOf(current);
  let next: ProfileSection | null = null;
  if (event.key === "ArrowRight") {
    next = SECTION_ORDER[(index + 1) % SECTION_ORDER.length] ?? null;
  } else if (event.key === "ArrowLeft") {
    next = SECTION_ORDER[(index - 1 + SECTION_ORDER.length) % SECTION_ORDER.length] ?? null;
  } else if (event.key === "Home") {
    next = SECTION_ORDER[0] ?? null;
  } else if (event.key === "End") {
    next = SECTION_ORDER[SECTION_ORDER.length - 1] ?? null;
  }
  if (!next) return;
  event.preventDefault();
  const target = next;
  selectSection(target);
  void nextTick(() => {
    sectionTabRefs[target]?.focus();
  });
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

const TAB_ORDER: ArticleFilter[] = ["all", "published", "drafts"];
const tabRefs: Record<ArticleFilter, HTMLButtonElement | null> = {
  all: null,
  published: null,
  drafts: null,
};

function setTabRef(tab: ArticleFilter, el: unknown) {
  tabRefs[tab] = typeof HTMLButtonElement !== "undefined" && el instanceof HTMLButtonElement ? el : null;
}

function onTabKeydown(event: KeyboardEvent, current: ArticleFilter) {
  const index = TAB_ORDER.indexOf(current);
  let next: ArticleFilter | null = null;
  if (event.key === "ArrowRight") {
    next = TAB_ORDER[(index + 1) % TAB_ORDER.length] ?? null;
  } else if (event.key === "ArrowLeft") {
    next = TAB_ORDER[(index - 1 + TAB_ORDER.length) % TAB_ORDER.length] ?? null;
  } else if (event.key === "Home") {
    next = TAB_ORDER[0] ?? null;
  } else if (event.key === "End") {
    next = TAB_ORDER[TAB_ORDER.length - 1] ?? null;
  }
  if (!next) return;
  event.preventDefault();
  const target = next;
  setFilter(target);
  void nextTick(() => {
    tabRefs[target]?.focus();
  });
}

function onFollowUpdated(payload: { isFollowing: boolean; followersCount: number }) {
  if (!profile.value) return;
  profile.value = {
    ...profile.value,
    is_following: payload.isFollowing,
    followers_count: payload.followersCount,
  };
}

async function onSettingsUpdated() {
  // Refresh in place so the settings panel and its success message stay mounted.
  await loadProfile({ silent: true });
  await loadArticles({ silent: true });
  if (commentsLoaded.value) await loadComments({ silent: true });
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
  <main id="main-content" tabindex="-1" class="wrap">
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
              Rating {{ profile.rating }}<br />
              <span class="profile-follow-counts">
                {{ followersLabel(profile.followers_count ?? 0) }} ·
                {{ followingLabel(profile.following_count ?? 0) }}
              </span>
            </div>
          </div>
        </div>
        <div class="profile-bio">
          <p v-if="profile.bio">{{ profile.bio }}</p>
          <p v-else class="field-hint">
            {{ isOwner ? "Your bio is empty." : "This writer has not added a bio yet." }}
          </p>
        </div>
        <div class="profile-actions">
          <FollowButton
            v-if="!isOwner"
            :user-id="profile.id"
            :username="profile.username"
            :is-following="profile.is_following ?? false"
            :followers-count="profile.followers_count ?? 0"
            @updated="onFollowUpdated"
          />
          <a
            :href="authorFeedUrl"
            class="section-link profile-rss"
            type="application/rss+xml"
            :aria-label="`RSS feed for stories by ${profile.username}`"
          >
            RSS feed
          </a>
          <PrimeButton
            v-if="isOwner"
            :label="showSettings ? 'Close settings' : 'Edit profile'"
            :class="showSettings ? 'btn-ghost' : ''"
            @click="showSettings = !showSettings"
          />
        </div>
      </header>

      <ProfileSettings v-if="isOwner && showSettings" :profile="profile" @updated="onSettingsUpdated" />
      <div v-if="isOwner && showSettings" class="form-actions" style="margin-top: -28px">
        <NuxtLink to="/articles/new" class="link-btn">Write a new story <span class="arr">→</span></NuxtLink>
        <PrimeButton label="Close settings" class="btn-ghost" @click="closeSettings" />
      </div>

      <div class="profile-section-tabs">
        <div class="tab-group" role="tablist" aria-label="Profile sections">
          <button
            id="profile-section-tab-stories"
            :ref="(el) => setSectionTabRef('stories', el)"
            type="button"
            role="tab"
            class="tab-btn"
            :class="{ 'is-active': section === 'stories' }"
            :aria-selected="section === 'stories'"
            aria-controls="profile-section-panel"
            :tabindex="section === 'stories' ? 0 : -1"
            @click="selectSection('stories')"
            @keydown="onSectionKeydown($event, 'stories')"
          >
            Stories
          </button>
          <button
            id="profile-section-tab-comments"
            :ref="(el) => setSectionTabRef('comments', el)"
            type="button"
            role="tab"
            class="tab-btn"
            :class="{ 'is-active': section === 'comments' }"
            :aria-selected="section === 'comments'"
            aria-controls="profile-section-panel"
            :tabindex="section === 'comments' ? 0 : -1"
            @click="selectSection('comments')"
            @keydown="onSectionKeydown($event, 'comments')"
          >
            Comments
          </button>
        </div>
      </div>

      <div id="profile-section-panel" role="tabpanel" :aria-labelledby="`profile-section-tab-${section}`">
        <section v-if="section === 'stories'" aria-labelledby="profile-stories-title">
          <div class="profile-tabs">
            <h2 id="profile-stories-title" class="sr-only">Stories</h2>
            <div v-if="isOwner" class="tab-group" role="tablist" aria-label="Filter stories">
              <button
                id="profile-tab-all"
                :ref="(el) => setTabRef('all', el)"
                type="button"
                role="tab"
                class="tab-btn"
                :class="{ 'is-active': filter === 'all' }"
                :aria-selected="filter === 'all'"
                aria-controls="profile-stories-panel"
                :tabindex="filter === 'all' ? 0 : -1"
                @click="setFilter('all')"
                @keydown="onTabKeydown($event, 'all')"
              >
                All
              </button>
              <button
                id="profile-tab-published"
                :ref="(el) => setTabRef('published', el)"
                type="button"
                role="tab"
                class="tab-btn"
                :class="{ 'is-active': filter === 'published' }"
                :aria-selected="filter === 'published'"
                aria-controls="profile-stories-panel"
                :tabindex="filter === 'published' ? 0 : -1"
                @click="setFilter('published')"
                @keydown="onTabKeydown($event, 'published')"
              >
                Published
              </button>
              <button
                id="profile-tab-drafts"
                :ref="(el) => setTabRef('drafts', el)"
                type="button"
                role="tab"
                class="tab-btn"
                :class="{ 'is-active': filter === 'drafts' }"
                :aria-selected="filter === 'drafts'"
                aria-controls="profile-stories-panel"
                :tabindex="filter === 'drafts' ? 0 : -1"
                @click="setFilter('drafts')"
                @keydown="onTabKeydown($event, 'drafts')"
              >
                Drafts
              </button>
            </div>
            <span v-else class="tab-btn is-active">Published stories</span>
            <span class="pager-info"> {{ total }} {{ total === 1 ? "story" : "stories" }} </span>
          </div>

          <div
            :id="isOwner ? 'profile-stories-panel' : undefined"
            :role="isOwner ? 'tabpanel' : undefined"
            :aria-labelledby="isOwner ? `profile-tab-${filter}` : undefined"
          >
            <div v-if="articlesLoading" class="loading-block">Loading stories…</div>
            <div v-else-if="articlesError" class="alert alert-error" role="alert">
              {{ articlesError }}
              <PrimeButton label="Retry" class="btn-ghost btn-sm" @click="loadArticles()" />
            </div>
            <EmptyState v-else-if="articles.length === 0" :title="emptyTitle" :text="emptyText">
              <PrimeButton v-if="isOwner" label="Write a story" @click="navigateTo('/articles/new')" />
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
          </div>
        </section>

        <section v-else aria-labelledby="profile-comments-title">
          <div class="profile-tabs">
            <h2 id="profile-comments-title" class="sr-only">Comments</h2>
            <span class="tab-btn is-active">Recent comments</span>
            <span class="pager-info"> {{ commentsTotal }} {{ commentsTotal === 1 ? "comment" : "comments" }} </span>
          </div>

          <div v-if="commentsLoading" class="loading-block">Loading comments…</div>
          <div v-else-if="commentsError" class="alert alert-error" role="alert">
            {{ commentsError }}
            <PrimeButton label="Retry" class="btn-ghost btn-sm" @click="loadComments()" />
          </div>
          <EmptyState v-else-if="comments.length === 0" title="No comments yet" :text="commentsEmptyText">
            <PrimeButton v-if="isOwner" label="Explore stories" class="btn-ghost" @click="navigateTo('/')" />
          </EmptyState>
          <template v-else>
            <ol class="profile-comments">
              <li v-for="comment in comments" :key="comment.id" class="profile-comment">
                <div class="profile-comment-head">
                  <NuxtLink :to="`/articles/${comment.article_id}#comments`" class="profile-comment-article">
                    {{ comment.article_title || "Untitled story" }}
                  </NuxtLink>
                  <span class="comment-time">{{ relativeTime(comment.created_at) }}</span>
                </div>
                <p class="comment-text">{{ commentPreview(comment.content) }}</p>
                <div class="profile-comment-meta">
                  <span v-if="comment.like_count > 0">
                    ♥ {{ comment.like_count }}
                    {{ comment.like_count === 1 ? "like" : "likes" }}
                  </span>
                  <NuxtLink :to="`/articles/${comment.article_id}#comments`" class="comment-action">
                    View discussion →
                  </NuxtLink>
                </div>
              </li>
            </ol>
            <div class="pager">
              <span class="pager-info">
                Showing {{ commentsRangeStart }}–{{ commentsRangeEnd }} of {{ commentsTotal }}
                <template v-if="commentsTotalPages > 1">
                  · Page {{ commentsPage }} of {{ commentsTotalPages }}
                </template>
              </span>
              <div class="pager-actions">
                <PrimeButton
                  label="← Prev"
                  class="btn-ghost btn-sm"
                  :disabled="commentsPage <= 1"
                  @click="goToCommentsPage(commentsPage - 1)"
                />
                <PrimeButton
                  label="Next →"
                  class="btn-ghost btn-sm"
                  :disabled="commentsPage >= commentsTotalPages"
                  @click="goToCommentsPage(commentsPage + 1)"
                />
              </div>
            </div>
          </template>
        </section>
      </div>
    </template>
  </main>
</template>
