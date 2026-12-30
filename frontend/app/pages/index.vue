<script setup lang="ts">
import type { Article, BookmarkOut, Page, TagSummary } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import { reconcileSaveError } from "~/utils/bookmarks";
import { buildFeedApiQuery, buildFeedRouteQuery, parseFeedSort, type FeedSort } from "~/utils/discovery";
import { coverDataUri } from "~/utils/covers";
import { buildExcerpt, formatDate, readingTime } from "~/utils/format";
import { buildTagFeedUrl } from "~/utils/feed";

useHead({ title: "Content Hub — Independent journal of software craft" });

const route = useRoute();
const router = useRouter();
const api = useApi();
const auth = useAuth();
const config = useRuntimeConfig();

const apiBase = computed(() => String(config.public.apiBase || ""));
const activeTagFeedUrl = computed(() => buildTagFeedUrl(apiBase.value, activeTag.value));

function topicFeedUrl(name: string): string {
  return buildTagFeedUrl(apiBase.value, name);
}

const LIMIT = 10;
const articles = ref<Article[]>([]);
const total = ref(0);
const loading = ref(true);
const errorText = ref("");

const page = computed(() => {
  const raw = Number(route.query.page);
  return Number.isInteger(raw) && raw > 0 ? raw : 1;
});

const activeTag = computed(() => {
  const raw = route.query.tag;
  return typeof raw === "string" ? raw.trim().toLowerCase() : "";
});

const activeSearch = computed(() => {
  const raw = route.query.q;
  return typeof raw === "string" ? raw.trim() : "";
});

const activeSort = computed(() => parseFeedSort(route.query.sort));

const searchInput = ref(activeSearch.value);
const sortInput = ref<FeedSort>(activeSort.value);

const offset = computed(() => (page.value - 1) * LIMIT);

const featured = computed(() => (page.value === 1 ? articles.value[0] || null : null));
const rest = computed(() => (featured.value ? articles.value.slice(1) : articles.value));

const featuredExcerpt = computed(() => (featured.value ? buildExcerpt(featured.value.content || "", 220) : ""));
const featuredCover = computed(() => coverDataUri(featured.value?.cover));

const featuredCategory = computed(() => {
  const tag = featured.value?.tags?.[0]?.name;
  return tag ? `Editorial · ${tag}` : "Editorial";
});

const issueNumber = computed(() => String(Math.min(99, total.value)).padStart(2, "0"));

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : offset.value + 1));
const rangeEnd = computed(() => offset.value + articles.value.length);

const pageTopics = computed(() => {
  const counts = new Map<string, number>();
  for (const article of articles.value) {
    for (const tag of article.tags || []) {
      counts.set(tag.name, (counts.get(tag.name) || 0) + 1);
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([name, count]) => ({ name, count }));
});

const tagDirectory = ref<TagSummary[]>([]);
const topicsLoading = ref(true);
const topicsLoaded = ref(false);
const topicsError = ref("");
let topicsRequestId = 0;

const topics = computed(() =>
  topicsLoaded.value
    ? tagDirectory.value.map((tag) => ({ name: tag.name, count: tag.article_count }))
    : pageTopics.value,
);

async function loadTopics() {
  const requestId = ++topicsRequestId;
  topicsLoading.value = true;
  topicsError.value = "";
  try {
    const response = await api.get<Page<TagSummary>>("/api/v1/tags/", {
      query: { limit: 12 },
      auth: false,
    });
    if (requestId !== topicsRequestId) return;
    tagDirectory.value = response.items;
    topicsLoaded.value = true;
  } catch (error) {
    if (requestId !== topicsRequestId) return;
    topicsLoaded.value = false;
    topicsError.value = errorMessage(error);
  } finally {
    if (requestId === topicsRequestId) {
      topicsLoading.value = false;
    }
  }
}

// The auth route middleware redirects anonymous visitors to /login?redirect=…
const writeTarget = "/articles/new";

let feedRequestId = 0;

function currentRouteState() {
  return {
    page: page.value,
    tag: activeTag.value,
    q: activeSearch.value,
    sort: activeSort.value,
  };
}

async function loadFeed() {
  const requestId = ++feedRequestId;
  loading.value = true;
  errorText.value = "";
  try {
    const query = buildFeedApiQuery({
      limit: LIMIT,
      page: page.value,
      tag: activeTag.value,
      q: activeSearch.value,
      sort: activeSort.value,
    });
    const response = await api.get<Page<Article>>("/api/v1/articles/suggested/", { query });
    if (requestId !== feedRequestId) return;
    articles.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (requestId !== feedRequestId) return;
    articles.value = [];
    total.value = 0;
    errorText.value = errorMessage(error);
  } finally {
    if (requestId === feedRequestId) {
      loading.value = false;
    }
  }
}

function goToPage(nextPage: number) {
  const query = buildFeedRouteQuery({ ...currentRouteState(), page: nextPage });
  router.push({ path: "/", query });
}

function submitSearch() {
  searchInput.value = searchInput.value.trim();
  const query = buildFeedRouteQuery({
    ...currentRouteState(),
    q: searchInput.value,
    page: 1,
  });
  router.push({ path: "/", query });
}

function clearSearch() {
  searchInput.value = "";
  const query = buildFeedRouteQuery({
    ...currentRouteState(),
    q: "",
    page: 1,
  });
  router.push({ path: "/", query });
}

function clearFilters() {
  searchInput.value = "";
  const query = buildFeedRouteQuery({
    ...currentRouteState(),
    q: "",
    tag: "",
    page: 1,
  });
  router.push({ path: "/", query });
}

function onSortChange(event: Event) {
  const value = (event.target as HTMLSelectElement).value;
  sortInput.value = parseFeedSort(value);
  const query = buildFeedRouteQuery({
    ...currentRouteState(),
    sort: sortInput.value,
    page: 1,
  });
  router.push({ path: "/", query });
}

function topicLink(name: string) {
  return {
    path: "/",
    query: buildFeedRouteQuery({
      ...currentRouteState(),
      tag: name,
      page: 1,
    }),
  };
}

function retry() {
  loadFeed();
}

const saveError = ref("");
const heroSaving = ref(false);

async function toggleArticleSave(article: Article) {
  if (!auth.isAuthenticated.value || !auth.user.value) {
    await navigateTo({ path: "/login", query: { redirect: route.fullPath } });
    return;
  }
  const uid = auth.user.value.id;
  const wantSaved = !article.is_saved;
  saveError.value = "";
  try {
    if (wantSaved) {
      await api.post<BookmarkOut>("/api/v1/bookmarks/", {
        article_id: article.id,
        user_id: uid,
      });
      article.is_saved = true;
    } else {
      await api.del(`/api/v1/bookmarks/${article.id}`);
      article.is_saved = false;
    }
  } catch (error) {
    const reconciled = reconcileSaveError(wantSaved, error);
    if (reconciled !== null) {
      article.is_saved = reconciled;
    } else {
      saveError.value = errorMessage(error);
    }
  }
}

async function toggleFeaturedSave() {
  if (!featured.value || heroSaving.value) return;
  heroSaving.value = true;
  try {
    await toggleArticleSave(featured.value);
  } finally {
    heroSaving.value = false;
  }
}

onMounted(() => {
  loadFeed();
  loadTopics();
});
watch([page, activeTag, activeSearch, activeSort], loadFeed);
watch(activeSearch, (value) => {
  searchInput.value = value;
});
watch(activeSort, (value) => {
  sortInput.value = value;
});
watch(
  () => auth.user.value?.id,
  () => {
    saveError.value = "";
    loadFeed();
  },
);

const emptyTitle = computed(() => {
  if (activeSearch.value && activeTag.value) {
    return `No stories matching “${activeSearch.value}” tagged “${activeTag.value}”`;
  }
  if (activeSearch.value) return `No stories matching “${activeSearch.value}”`;
  if (activeTag.value) return `No stories tagged “${activeTag.value}”`;
  return "No stories yet";
});

const emptyText = computed(() => {
  if (activeSearch.value) {
    return "Try a different phrase or clear the search to see all published stories.";
  }
  if (activeTag.value) {
    return "Try another topic or clear the filter to see every published story.";
  }
  return "Nothing has been published yet. Be the first to write a story.";
});

const meta = computed(() => {
  const parts: string[] = [];
  if (featured.value?.created_at) parts.push(formatDate(featured.value.created_at));
  if (featured.value?.content) parts.push(readingTime(featured.value.content));
  if (featured.value) {
    parts.push(`${featured.value.like_count} ${featured.value.like_count === 1 ? "like" : "likes"}`);
  }
  return parts.join(" · ");
});
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap main">
    <div class="guides" aria-hidden="true"></div>

    <section class="feed-tools" aria-label="Search and sort stories">
      <form class="search-form" role="search" @submit.prevent="submitSearch">
        <label class="sr-only" for="stories-search">Search stories</label>
        <input
          id="stories-search"
          v-model="searchInput"
          class="search-input"
          type="search"
          name="q"
          maxlength="200"
          placeholder="Search stories by title or text…"
        />
        <button type="submit" class="search-submit">Search</button>
        <button v-if="activeSearch" type="button" class="search-clear" @click="clearSearch">Clear</button>
      </form>
      <div class="feed-sort">
        <label for="stories-sort" class="sort-label">Sort</label>
        <select id="stories-sort" class="sort-select" :value="activeSort" @change="onSortChange">
          <option value="new">Newest</option>
          <option value="top">Most liked</option>
          <option value="updated">Recently updated</option>
        </select>
      </div>
    </section>

    <p v-if="saveError" class="alert alert-error" role="alert">{{ saveError }}</p>

    <div v-if="loading" class="loading-block">Loading stories…</div>

    <template v-else-if="errorText">
      <section class="page-shell">
        <EmptyState title="Could not load the stories" :text="errorText">
          <PrimeButton label="Try again" @click="retry" />
        </EmptyState>
      </section>
    </template>

    <template v-else-if="total > 0 && articles.length === 0">
      <section class="page-shell">
        <EmptyState
          title="Page out of range"
          :text="`Page ${page} does not exist — this listing has ${totalPages} ${totalPages === 1 ? 'page' : 'pages'} of stories.`"
        >
          <div class="form-actions">
            <PrimeButton label="First page" class="btn-ghost" @click="goToPage(1)" />
            <PrimeButton label="Last page" @click="goToPage(totalPages)" />
          </div>
        </EmptyState>
      </section>
    </template>

    <template v-else-if="articles.length === 0">
      <section class="page-shell">
        <EmptyState :title="emptyTitle" :text="emptyText">
          <div class="form-actions">
            <PrimeButton
              v-if="activeSearch || activeTag"
              label="Clear filters"
              class="btn-ghost"
              @click="clearFilters"
            />
            <PrimeButton label="Start writing" @click="navigateTo(writeTarget)" />
          </div>
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <section v-if="featured" class="hero" aria-labelledby="hero-title">
        <div class="hero-main">
          <p class="kicker">{{ featuredCategory }}</p>
          <h1 id="hero-title">
            <NuxtLink :to="`/articles/${featured.id}`">{{ featured.title }}</NuxtLink>
          </h1>
          <p v-if="featuredExcerpt" class="standfirst">{{ featuredExcerpt }}</p>
          <div class="hero-meta">
            <div class="hero-byline">
              <span class="author">
                <NuxtLink :to="`/users/${featured.user_id}`">
                  {{ featured.author?.username || "Unknown" }}
                </NuxtLink>
                <span v-if="!featured.is_published"> — Draft</span>
              </span>
              <span class="meta">
                {{ meta }}
                <template v-if="featured.rating > 0">
                  · Rating <b>{{ featured.rating.toFixed(1) }}</b>
                </template>
              </span>
            </div>
            <div class="hero-actions">
              <NuxtLink :to="`/articles/${featured.id}`" class="link-btn">
                Read the story <span class="arr" aria-hidden="true">→</span>
              </NuxtLink>
              <button
                type="button"
                class="save-btn"
                :class="{ 'is-saved': featured.is_saved }"
                :disabled="heroSaving"
                :aria-pressed="featured.is_saved"
                :aria-label="
                  featured.is_saved ? `Remove ${featured.title} from saved stories` : `Save ${featured.title} for later`
                "
                @click="toggleFeaturedSave"
              >
                <span aria-hidden="true">{{ heroSaving ? "…" : featured.is_saved ? "✓" : "+" }}</span>
                {{ featured.is_saved ? "Saved" : "Save" }}
              </button>
            </div>
          </div>
        </div>
        <figure class="poster">
          <div class="poster-art">
            <img
              v-if="featuredCover"
              class="poster-cover"
              :src="featuredCover"
              :alt="`Cover image for ${featured.title}`"
            />
            <svg
              v-else
              viewBox="0 0 400 520"
              role="img"
              aria-label="Flat red Swiss-style poster with paper circles, black bars and the issue number"
            >
              <rect width="400" height="520" fill="#C6281E" />
              <circle cx="302" cy="116" r="112" fill="#FAF9F6" />
              <circle cx="302" cy="116" r="44" fill="#111111" />
              <rect x="24" y="24" width="14" height="14" fill="#111111" />
              <circle cx="86" cy="150" r="56" fill="none" stroke="#FAF9F6" stroke-width="10" />
              <circle cx="86" cy="150" r="16" fill="#111111" />
              <rect x="0" y="244" width="400" height="28" fill="#111111" />
              <text
                x="24"
                y="262"
                font-family="'JetBrains Mono','DejaVu Sans Mono',monospace"
                font-size="9.5"
                letter-spacing="1.6"
                fill="#FAF9F6"
              >
                WORDS &amp; SYSTEMS — ISSUE {{ issueNumber }}
              </text>
              <text
                x="376"
                y="262"
                text-anchor="end"
                font-family="'JetBrains Mono','DejaVu Sans Mono',monospace"
                font-size="9.5"
                letter-spacing="1.6"
                fill="#FAF9F6"
              >
                2026
              </text>
              <text
                x="16"
                y="500"
                font-family="'Liberation Sans','DejaVu Sans',Arial,sans-serif"
                font-weight="700"
                font-size="198"
                letter-spacing="-11"
                fill="#FAF9F6"
              >
                {{ issueNumber }}
              </text>
              <path d="M 400 392 A 84 84 0 0 1 316 476" fill="none" stroke="#111111" stroke-width="10" />
              <text
                x="262"
                y="418"
                font-family="'Liberation Sans','DejaVu Sans',Arial,sans-serif"
                font-weight="700"
                font-size="15"
                letter-spacing=".4"
                fill="#FAF9F6"
              >
                ZERO
              </text>
              <text
                x="262"
                y="436"
                font-family="'Liberation Sans','DejaVu Sans',Arial,sans-serif"
                font-weight="700"
                font-size="15"
                letter-spacing=".4"
                fill="#FAF9F6"
              >
                DOWNTIME
              </text>
              <rect x="262" y="456" width="30" height="4" fill="#111111" />
            </svg>
          </div>
          <figcaption>
            <span
              ><b>{{ featuredCover ? "Cover" : "Fig. A" }}</b> — Issue {{ issueNumber }}</span
            >
            <span>Words &amp; systems</span>
          </figcaption>
        </figure>
      </section>

      <section class="latest" aria-labelledby="latest-title">
        <div class="section-head">
          <h2 id="latest-title">Latest</h2>
          <p class="section-note">
            {{ total }} published {{ total === 1 ? "story" : "stories" }}
            <template v-if="activeTag"> · Tag: {{ activeTag }}</template>
            <template v-if="activeSearch"> · Search: “{{ activeSearch }}”</template>
          </p>
          <a
            v-if="activeTag"
            :href="activeTagFeedUrl"
            class="section-link"
            type="application/rss+xml"
            :aria-label="`RSS feed for ${activeTag}`"
          >
            RSS for {{ activeTag }}
          </a>
          <NuxtLink v-if="activeTag || activeSearch" to="/" class="section-link" @click.prevent="clearFilters">
            Clear filters ×
          </NuxtLink>
          <NuxtLink v-else to="/" class="section-link">All stories <span aria-hidden="true">→</span></NuxtLink>
        </div>
        <ol class="stories">
          <StoryRow
            v-for="(article, index) in rest"
            :key="article.id"
            :article="article"
            :index="index + (featured ? 1 : 0)"
            :on-toggle-save="toggleArticleSave"
          />
        </ol>
        <div class="pager">
          <span class="pager-info">
            Showing {{ rangeStart }}–{{ rangeEnd }} of {{ total }}
            <template v-if="totalPages > 1"> · Page {{ page }} of {{ totalPages }}</template>
          </span>
          <div class="pager-actions">
            <PrimeButton label="← Prev" class="btn-ghost btn-sm" :disabled="page <= 1" @click="goToPage(page - 1)" />
            <PrimeButton
              label="Next →"
              class="btn-ghost btn-sm"
              :disabled="page >= totalPages"
              @click="goToPage(page + 1)"
            />
          </div>
        </div>
      </section>

      <section id="topics" class="band" aria-label="Topics and writing">
        <div class="band-grid">
          <div class="topics">
            <div class="band-head">
              <h2>Topics</h2>
              <span>
                {{ topicsLoaded ? "Published topics" : "Tags on this page" }} —
                {{ topics.length ? String(topics.length).padStart(2, "0") : "00" }}
                {{ topics.length === 1 ? "topic" : "topics" }}
              </span>
            </div>
            <p v-if="topicsError" class="field-hint">
              Could not load all topics.
              <button type="button" class="comment-action" @click="loadTopics">Retry</button>
            </p>
            <ol v-if="topics.length" class="topics-list" :aria-busy="topicsLoading">
              <li v-for="(topic, index) in topics" :key="topic.name" class="topic">
                <div class="topic-row">
                  <NuxtLink :to="topicLink(topic.name)" class="topic-main">
                    <span class="topic-rank" aria-hidden="true">{{ String(index + 1).padStart(2, "0") }}</span>
                    <span class="topic-name">{{ topic.name }}</span>
                    <span class="topic-count">
                      {{ topic.count }}<em>{{ topic.count === 1 ? "story" : "stories" }}</em>
                    </span>
                  </NuxtLink>
                  <a
                    :href="topicFeedUrl(topic.name)"
                    class="topic-rss"
                    type="application/rss+xml"
                    :aria-label="`RSS feed for ${topic.name}`"
                  >
                    RSS
                  </a>
                </div>
              </li>
            </ol>
            <p v-else-if="!topicsLoading" class="field-hint">No tags yet. Tags appear as authors file their stories.</p>
          </div>
          <aside class="red-panel">
            <div class="nl-top">
              <span>Write for Content Hub</span>
              <span>Open desk</span>
            </div>
            <h2>Have something worth writing down?</h2>
            <p class="nl-copy">Publish your own essays and notes. Drafts stay private until you decide to ship them.</p>
            <div class="nl-actions">
              <PrimeButton label="Start writing" @click="navigateTo(writeTarget)" />
            </div>
          </aside>
        </div>
      </section>
    </template>
  </main>
</template>
