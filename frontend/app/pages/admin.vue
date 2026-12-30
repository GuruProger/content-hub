<script setup lang="ts">
import type { AdminUser, AdminUserStatus, Page } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import {
  ADMIN_STATUS_OPTIONS,
  adminStatusLabel,
  adminUsersCountLabel,
  buildAdminUsersQuery,
  canModerateStatus,
  normalizeAdminQuery,
  normalizeAdminStatus,
} from "~/utils/admin";
import { formatDate } from "~/utils/format";

useHead({ title: "Admin — Content Hub" });

const api = useApi();
const auth = useAuth();
const route = useRoute();

const LIMIT = 20;

const accessState = ref<"loading" | "forbidden" | "ok">("loading");
const users = ref<AdminUser[]>([]);
const total = ref(0);
const page = ref(1);
const loading = ref(false);
const errorText = ref("");
const actionError = ref("");
const actionId = ref<number | null>(null);

const searchInput = ref("");
const appliedQuery = ref("");
const statusFilter = ref<AdminUserStatus | "">("");

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / LIMIT)));
const rangeStart = computed(() => (total.value === 0 ? 0 : (page.value - 1) * LIMIT + 1));
const rangeEnd = computed(() => (page.value - 1) * LIMIT + users.value.length);

let requestId = 0;

function isSelf(user: AdminUser): boolean {
  return auth.user.value?.id === user.id;
}

async function loadUsers() {
  const current = ++requestId;
  loading.value = true;
  errorText.value = "";
  try {
    const response = await api.get<Page<AdminUser>>("/api/v1/admin/users/", {
      query: buildAdminUsersQuery({
        limit: LIMIT,
        page: page.value,
        q: appliedQuery.value,
        status: statusFilter.value,
      }),
    });
    if (current !== requestId) return;
    users.value = response.items;
    total.value = response.total;
  } catch (error) {
    if (current !== requestId) return;
    users.value = [];
    total.value = 0;
    errorText.value = errorMessage(error);
  } finally {
    if (current === requestId) loading.value = false;
  }
}

function submitSearch() {
  appliedQuery.value = normalizeAdminQuery(searchInput.value);
  searchInput.value = appliedQuery.value;
  page.value = 1;
  void loadUsers();
}

function clearSearch() {
  searchInput.value = "";
  appliedQuery.value = "";
  page.value = 1;
  void loadUsers();
}

function applyStatusFilter() {
  statusFilter.value = normalizeAdminStatus(statusFilter.value);
  page.value = 1;
  void loadUsers();
}

function goToPage(nextPage: number) {
  if (nextPage < 1 || nextPage > totalPages.value || loading.value) return;
  page.value = nextPage;
  void loadUsers();
}

async function moderate(user: AdminUser, nextStatus: "active" | "banned") {
  const verb = nextStatus === "banned" ? "Ban" : "Unban";
  if (typeof window !== "undefined" && !window.confirm(`${verb} ${user.username}?`)) return;
  actionId.value = user.id;
  actionError.value = "";
  try {
    const updated = await api.patch<{ id: number; username: string; status: AdminUserStatus }>(
      `/api/v1/users/${user.id}/status`,
      { status: nextStatus },
    );
    users.value = users.value.map((item) => (item.id === updated.id ? { ...item, status: updated.status } : item));
  } catch (error) {
    actionError.value = errorMessage(error);
  } finally {
    actionId.value = null;
  }
}

onMounted(async () => {
  await auth.init();
  if (!auth.isAuthenticated.value) {
    await navigateTo({ path: "/login", query: { redirect: route.fullPath } });
    return;
  }
  if (!auth.user.value?.is_admin) {
    accessState.value = "forbidden";
    return;
  }
  accessState.value = "ok";
  await loadUsers();
});
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div v-if="accessState === 'loading'" class="loading-block">Checking access…</div>

    <template v-else-if="accessState === 'forbidden'">
      <section class="page-shell">
        <EmptyState
          title="Admin access required"
          text="This area is limited to site administrators. If you believe you should have access, contact the site owner."
        >
          <PrimeButton label="Back to stories" @click="navigateTo('/')" />
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <div class="saved-head">
        <p class="kicker is-red">Moderation</p>
        <h1>Users</h1>
        <p class="saved-lead">
          Review accounts and keep the community healthy. Banning a user signs them out everywhere and hides their
          content immediately.
        </p>
      </div>

      <section class="feed-tools" aria-label="Filter users">
        <form class="search-form" role="search" @submit.prevent="submitSearch">
          <label class="sr-only" for="admin-search">Search users</label>
          <input
            id="admin-search"
            v-model="searchInput"
            class="search-input"
            type="search"
            name="q"
            maxlength="200"
            placeholder="Search by username or email…"
          />
          <button type="submit" class="search-submit">Search</button>
          <button v-if="appliedQuery" type="button" class="search-clear" @click="clearSearch">Clear</button>
        </form>
        <div class="admin-filter">
          <label class="admin-filter-label" for="admin-status">Status</label>
          <select id="admin-status" v-model="statusFilter" class="admin-status-select" @change="applyStatusFilter">
            <option v-for="option in ADMIN_STATUS_OPTIONS" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </div>
      </section>

      <p v-if="actionError" class="alert alert-error" role="alert">{{ actionError }}</p>

      <div v-if="loading" class="loading-block">Loading users…</div>

      <template v-else-if="errorText">
        <section class="page-shell">
          <EmptyState title="Could not load users" :text="errorText">
            <PrimeButton label="Try again" @click="loadUsers" />
          </EmptyState>
        </section>
      </template>

      <template v-else-if="users.length === 0">
        <section class="page-shell">
          <EmptyState
            :title="appliedQuery || statusFilter ? 'No matching users' : 'No users yet'"
            text="Try a different search or status filter."
          >
            <PrimeButton
              v-if="appliedQuery || statusFilter"
              label="Clear filters"
              class="btn-ghost"
              @click="
                clearSearch();
                statusFilter = '';
                applyStatusFilter();
              "
            />
          </EmptyState>
        </section>
      </template>

      <template v-else>
        <div class="profile-tabs">
          <span class="tab-btn is-active">Users</span>
          <span class="pager-info">
            {{ adminUsersCountLabel(total) }}
            <template v-if="totalPages > 1"> · Page {{ page }} of {{ totalPages }}</template>
          </span>
        </div>

        <div class="admin-table-wrap">
          <table class="admin-table">
            <caption class="sr-only">
              User accounts
            </caption>
            <thead>
              <tr>
                <th scope="col">User</th>
                <th scope="col">Email</th>
                <th scope="col">Status</th>
                <th scope="col">Joined</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="user in users" :key="user.id">
                <td>
                  <NuxtLink :to="`/users/${user.id}`" class="admin-username">{{ user.username }}</NuxtLink>
                  <span v-if="user.is_admin" class="admin-badge">Admin</span>
                </td>
                <td class="admin-email">{{ user.email }}</td>
                <td>
                  <span class="admin-status" :class="`is-${user.status}`">{{ adminStatusLabel(user.status) }}</span>
                </td>
                <td>{{ formatDate(user.created_at) }}</td>
                <td>
                  <div v-if="canModerateStatus(user.status)" class="admin-actions">
                    <PrimeButton
                      v-if="user.status === 'active'"
                      label="Ban"
                      class="btn-danger btn-sm"
                      :disabled="actionId === user.id || isSelf(user)"
                      @click="moderate(user, 'banned')"
                    />
                    <PrimeButton
                      v-else
                      label="Unban"
                      class="btn-ghost btn-sm"
                      :disabled="actionId === user.id"
                      @click="moderate(user, 'active')"
                    />
                  </div>
                  <span v-else class="admin-no-action">No actions</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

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
    </template>
  </main>
</template>
