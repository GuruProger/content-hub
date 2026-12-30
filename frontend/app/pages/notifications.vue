<script setup lang="ts">
import type { NotificationOut, Page } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import { formatDate, relativeTime } from "~/utils/format";
import {
  notificationLink,
  notificationTargetLabel,
  notificationVerb,
  notificationsCountLabel,
} from "~/utils/notifications";

definePageMeta({ middleware: "auth" });

useHead({ title: "Notifications — Content Hub" });

const api = useApi();
const notifications = useNotifications();

const LIMIT = 15;

const items = ref<NotificationOut[]>([]);
const total = ref(0);
const page = ref(1);
const scope = ref<"all" | "unread">("all");
const loading = ref(true);
const errorText = ref("");
const actionError = ref("");
const busyId = ref<number | null>(null);
const markingAll = ref(false);

let requestId = 0;

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : (page.value - 1) * LIMIT + 1));
const rangeEnd = computed(() => (page.value - 1) * LIMIT + items.value.length);

async function loadNotifications() {
  const current = ++requestId;
  loading.value = true;
  errorText.value = "";
  try {
    const response = await api.get<Page<NotificationOut>>("/api/v1/notifications/", {
      query: {
        limit: LIMIT,
        offset: (page.value - 1) * LIMIT,
        unread: scope.value === "unread" ? true : undefined,
      },
    });
    if (current !== requestId) return;
    items.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (current !== requestId) return;
    items.value = [];
    total.value = 0;
    errorText.value = errorMessage(error);
  } finally {
    if (current === requestId) loading.value = false;
  }
}

async function reload() {
  await loadNotifications();
  await notifications.refreshUnread();
}

function goToPage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || loading.value) return;
  page.value = nextPage;
  void loadNotifications();
}

function changeScope(next: "all" | "unread") {
  if (scope.value === next) return;
  scope.value = next;
  page.value = 1;
  void loadNotifications();
}

async function markRead(item: NotificationOut) {
  if (item.read_at || busyId.value !== null) return;
  busyId.value = item.id;
  actionError.value = "";
  try {
    const updated = await api.patch<NotificationOut>(`/api/v1/notifications/${item.id}/read`);
    items.value = items.value.map((entry) => (entry.id === updated.id ? updated : entry));
    notifications.decrementUnread();
    if (scope.value === "unread") {
      items.value = items.value.filter((entry) => entry.id !== updated.id);
      total.value = Math.max(0, total.value - 1);
    }
  } catch (error) {
    actionError.value = errorMessage(error);
  } finally {
    busyId.value = null;
  }
}

async function markAllRead() {
  if (markingAll.value) return;
  markingAll.value = true;
  actionError.value = "";
  try {
    await api.post("/api/v1/notifications/read-all");
    notifications.clearUnread();
    await loadNotifications();
  } catch (error) {
    actionError.value = errorMessage(error);
  } finally {
    markingAll.value = false;
  }
}

onMounted(reload);
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="article-topbar">
      <NuxtLink to="/">← All stories</NuxtLink>
      <span>Inbox</span>
      <span>Private to you</span>
    </div>

    <header class="saved-head">
      <p class="kicker is-red">Activity</p>
      <h1>Notifications</h1>
      <p class="saved-lead">
        Comments, likes and new followers — everything happening around your stories and profile.
      </p>
    </header>

    <div class="notification-toolbar">
      <div class="tab-group" role="tablist" aria-label="Notification filter">
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :class="{ 'is-active': scope === 'all' }"
          :aria-selected="scope === 'all'"
          @click="changeScope('all')"
        >
          All
        </button>
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :class="{ 'is-active': scope === 'unread' }"
          :aria-selected="scope === 'unread'"
          @click="changeScope('unread')"
        >
          Unread
        </button>
      </div>
      <PrimeButton
        label="Mark all as read"
        class="btn-ghost btn-sm"
        :disabled="markingAll || notifications.unread.value === 0"
        @click="markAllRead"
      />
    </div>

    <p v-if="actionError" class="alert alert-error" role="alert">{{ actionError }}</p>

    <div v-if="loading" class="loading-block">Loading notifications…</div>

    <template v-else-if="errorText">
      <section class="page-shell">
        <EmptyState title="Could not load notifications" :text="errorText">
          <PrimeButton label="Try again" @click="reload" />
        </EmptyState>
      </section>
    </template>

    <template v-else-if="items.length === 0">
      <section class="page-shell">
        <EmptyState
          :title="scope === 'unread' ? 'No unread notifications' : 'No notifications yet'"
          :text="
            scope === 'unread'
              ? 'You are all caught up. Switch to All to review older activity.'
              : 'When someone comments on or likes your stories, or follows you, it shows up here.'
          "
        >
          <NuxtLink to="/" class="link-btn">Read stories <span class="arr" aria-hidden="true">→</span></NuxtLink>
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <div class="profile-tabs">
        <span class="tab-btn is-active">{{ scope === "unread" ? "Unread" : "All activity" }}</span>
        <span class="pager-info">{{ notificationsCountLabel(total) }}</span>
      </div>

      <ol class="notification-list">
        <li v-for="item in items" :key="item.id" class="notification-item" :class="{ 'is-unread': !item.read_at }">
          <span class="notification-dot" aria-hidden="true"></span>
          <div class="notification-body">
            <p class="notification-text">
              <NuxtLink :to="`/users/${item.actor.id}`" class="notification-actor">
                {{ item.actor.username }}
              </NuxtLink>
              {{ notificationVerb(item.type) }}
              <NuxtLink :to="notificationLink(item)" class="notification-target">
                {{ notificationTargetLabel(item) }}
              </NuxtLink>
            </p>
            <p v-if="item.comment_excerpt" class="notification-excerpt">“{{ item.comment_excerpt }}”</p>
            <p class="notification-meta">
              <span :title="formatDate(item.created_at)">{{ relativeTime(item.created_at) }}</span>
              <span v-if="!item.read_at" class="notification-unread-label">Unread</span>
            </p>
          </div>
          <div class="notification-actions">
            <NuxtLink :to="notificationLink(item)" class="section-link">Open</NuxtLink>
            <PrimeButton
              v-if="!item.read_at"
              label="Mark read"
              class="btn-ghost btn-sm"
              :disabled="busyId === item.id"
              @click="markRead(item)"
            />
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
    </template>
  </main>
</template>
