<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { Page, WriterSummary } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import { followersLabel } from "~/utils/follows";
import { formatDate } from "~/utils/format";
import {
  buildWritersApiQuery,
  buildWritersRouteQuery,
  normalizeWriterSearch,
  publishedStoriesLabel,
  writersCountLabel,
} from "~/utils/writers";

useHead({ title: "Writers — Content Hub" });

const route = useRoute();
const router = useRouter();
const api = useApi();

const LIMIT = 12;

const writers = ref<WriterSummary[]>([]);
const total = ref(0);
const loading = ref(true);
const errorText = ref("");
const searchInput = ref(normalizeWriterSearch(route.query.q));

const activeQuery = computed(() => normalizeWriterSearch(route.query.q));
const page = computed(() => {
  const raw = Number(route.query.page);
  return Number.isInteger(raw) && raw > 0 ? raw : 1;
});
const offset = computed(() => (page.value - 1) * LIMIT);
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : offset.value + 1));
const rangeEnd = computed(() => offset.value + writers.value.length);

let requestId = 0;

async function loadWriters() {
  const currentRequest = ++requestId;
  loading.value = true;
  errorText.value = "";
  try {
    const response = await api.get<Page<WriterSummary>>("/api/v1/users/", {
      query: buildWritersApiQuery({
        limit: LIMIT,
        page: page.value,
        q: activeQuery.value,
      }),
    });
    if (currentRequest !== requestId) return;
    writers.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (currentRequest !== requestId) return;
    writers.value = [];
    total.value = 0;
    errorText.value = errorMessage(error);
  } finally {
    if (currentRequest === requestId) loading.value = false;
  }
}

function goToPage(nextPage: number) {
  const query: Record<string, string> = { ...buildWritersRouteQuery(activeQuery.value) };
  if (nextPage > 1) query.page = String(nextPage);
  router.push({ path: "/writers", query });
}

async function submitSearch() {
  const query = normalizeWriterSearch(searchInput.value);
  searchInput.value = query;
  if (query === activeQuery.value) {
    if (page.value !== 1) {
      await router.push({ path: "/writers", query: buildWritersRouteQuery(query) });
    } else {
      loadWriters();
    }
    return;
  }
  await router.push({ path: "/writers", query: buildWritersRouteQuery(query) });
}

async function clearSearch() {
  searchInput.value = "";
  await router.push({ path: "/writers", query: {} });
}

function retry() {
  loadWriters();
}

onMounted(loadWriters);
watch([page, activeQuery], loadWriters);
watch(activeQuery, (value) => {
  searchInput.value = value;
});
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="saved-head writers-head">
      <p class="kicker">Directory</p>
      <h1>Writers</h1>
      <p class="saved-lead">
        The people publishing on Content Hub — essays, field notes and interface studies. Search by name or bio and open
        a profile to read their stories.
      </p>
    </div>

    <section class="feed-tools" aria-label="Search writers">
      <form class="search-form" role="search" @submit.prevent="submitSearch">
        <label class="sr-only" for="writers-search">Search writers</label>
        <input
          id="writers-search"
          v-model="searchInput"
          class="search-input"
          type="search"
          name="q"
          maxlength="200"
          placeholder="Search writers by name or bio…"
        />
        <button type="submit" class="search-submit">Search</button>
        <button v-if="activeQuery" type="button" class="search-clear" @click="clearSearch">Clear</button>
      </form>
    </section>

    <div v-if="loading" class="loading-block">Loading writers…</div>

    <template v-else-if="errorText">
      <section class="page-shell">
        <EmptyState title="Could not load writers" :text="errorText">
          <PrimeButton label="Try again" @click="retry" />
        </EmptyState>
      </section>
    </template>

    <template v-else-if="total > 0 && writers.length === 0">
      <section class="page-shell">
        <EmptyState
          title="Page out of range"
          :text="`Page ${page} does not exist — this directory has ${totalPages} ${totalPages === 1 ? 'page' : 'pages'} of writers.`"
        >
          <div class="form-actions">
            <PrimeButton label="First page" class="btn-ghost" @click="goToPage(1)" />
            <PrimeButton label="Last page" @click="goToPage(totalPages)" />
          </div>
        </EmptyState>
      </section>
    </template>

    <template v-else-if="writers.length === 0">
      <section class="page-shell">
        <EmptyState
          :title="activeQuery ? `No writers matching “${activeQuery}”` : 'No writers yet'"
          :text="
            activeQuery
              ? 'Try a different name or keyword, or clear the search to see every writer.'
              : 'No active writers to show yet. New contributors appear here once they join.'
          "
        >
          <div class="form-actions">
            <PrimeButton v-if="activeQuery" label="Clear search" class="btn-ghost" @click="clearSearch" />
            <NuxtLink to="/" class="link-btn">Read the latest <span class="arr" aria-hidden="true">→</span></NuxtLink>
          </div>
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <section class="writers-directory" aria-labelledby="writers-list-title">
        <div class="section-head">
          <h2 id="writers-list-title">Contributors</h2>
          <p class="section-note">
            {{ writersCountLabel(total) }}
            <template v-if="activeQuery"> · Search: “{{ activeQuery }}”</template>
          </p>
          <NuxtLink v-if="activeQuery" to="/writers" class="section-link" @click.prevent="clearSearch">
            Clear search ×
          </NuxtLink>
        </div>
        <ol class="writers-list">
          <li v-for="(writer, index) in writers" :key="writer.id" class="writer-row">
            <span class="writer-rank" aria-hidden="true">{{ String(offset + index + 1).padStart(2, "0") }}</span>
            <AvatarBadge :username="writer.username" :size="52" />
            <div class="writer-body">
              <h3 class="writer-name">
                <NuxtLink :to="`/users/${writer.id}`">{{ writer.username }}</NuxtLink>
              </h3>
              <p v-if="writer.bio" class="writer-bio">{{ writer.bio }}</p>
              <p v-else class="writer-bio writer-bio-empty">No bio yet.</p>
              <p class="writer-meta">
                <span>{{ publishedStoriesLabel(writer.published_article_count) }}</span>
                <span>{{ followersLabel(writer.followers_count ?? 0) }}</span>
                <span>Joined {{ formatDate(writer.created_at) }}</span>
              </p>
            </div>
            <div class="writer-actions">
              <FollowButton
                :user-id="writer.id"
                :username="writer.username"
                :is-following="writer.is_following ?? false"
                :followers-count="writer.followers_count ?? 0"
                compact
              />
              <NuxtLink :to="`/users/${writer.id}`" class="writer-link">
                Profile <span aria-hidden="true">→</span>
              </NuxtLink>
            </div>
          </li>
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
      </section>
    </template>
  </main>
</template>
