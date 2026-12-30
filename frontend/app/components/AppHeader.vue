<script setup lang="ts">
import { isNavigationFailure } from "vue-router";
import { logoutRedirectTarget } from "~/utils/auth-routes";
import { formatDate } from "~/utils/format";

const auth = useAuth();
const route = useRoute();
const today = computed(() => formatDate(new Date().toISOString()));

// The auth middleware redirects anonymous visitors with ?redirect=/articles/new.
const writeTarget = "/articles/new";

async function handleLogout() {
  const target = logoutRedirectTarget(route.path);
  if (target) {
    const failure = await navigateTo(target);
    // Stay signed in when the route guard cancelled the navigation (e.g. an
    // unsaved draft was kept by the confirm dialog).
    if (isNavigationFailure(failure)) return;
  }
  await auth.logout();
}
</script>

<template>
  <header class="site-header">
    <div class="wrap">
      <div class="topline">
        <span>A journal of software craft</span>
        <span><strong>Content Hub</strong> — Independent since 2026</span>
      </div>
      <div class="masthead-inner">
        <NuxtLink to="/" class="brand" aria-label="Content Hub — home">
          <span class="brand-mark" aria-hidden="true"></span>Content Hub
        </NuxtLink>
        <p class="issue">Vol. 04 · {{ today }}</p>
        <nav class="nav" aria-label="Primary">
          <NuxtLink to="/" class="nav-link" :class="{ 'router-link-active': route.path === '/' }"> Stories </NuxtLink>
          <NuxtLink to="/writers" class="nav-link" :class="{ 'router-link-active': route.path === '/writers' }">
            Writers
          </NuxtLink>
          <NuxtLink :to="writeTarget" class="nav-link">Write</NuxtLink>
          <NuxtLink
            v-if="auth.isAuthenticated.value"
            to="/saved"
            class="nav-link"
            :class="{ 'router-link-active': route.path === '/saved' }"
          >
            Saved
          </NuxtLink>
          <NuxtLink
            v-if="auth.isAuthenticated.value"
            to="/following"
            class="nav-link"
            :class="{ 'router-link-active': route.path === '/following' }"
          >
            Following
          </NuxtLink>
          <NuxtLink to="/about" class="nav-link">About</NuxtLink>
          <NuxtLink
            v-if="auth.user.value?.is_admin"
            to="/admin"
            class="nav-link"
            :class="{ 'router-link-active': route.path === '/admin' }"
          >
            Admin
          </NuxtLink>
          <template v-if="auth.isAuthenticated.value && auth.user.value">
            <span class="nav-account">
              <NuxtLink :to="`/users/${auth.user.value.id}`" class="nav-user">
                <AvatarBadge :username="auth.user.value.username" :size="26" />
                <span>{{ auth.user.value.username }}</span>
              </NuxtLink>
              <button type="button" class="nav-signin" @click="handleLogout">Log out</button>
            </span>
          </template>
          <NuxtLink v-else to="/login" class="nav-signin">Sign in</NuxtLink>
        </nav>
      </div>
    </div>
  </header>
</template>
