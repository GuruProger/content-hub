<script setup lang="ts">
import { formatDate } from "~/utils/format";

const auth = useAuth();
const route = useRoute();
const today = computed(() => formatDate(new Date().toISOString()));

// The auth middleware redirects anonymous visitors with ?redirect=/articles/new.
const writeTarget = "/articles/new";

async function handleLogout() {
  await auth.logout();
  if (route.path.startsWith("/articles/new") || route.path.endsWith("/edit")) {
    await navigateTo("/");
  } else if (route.path.startsWith("/users/")) {
    await navigateTo("/");
  }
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
          <NuxtLink to="/" class="nav-link" :class="{ 'router-link-active': route.path === '/' }">
            Stories
          </NuxtLink>
          <NuxtLink
            to="/writers"
            class="nav-link"
            :class="{ 'router-link-active': route.path === '/writers' }"
          >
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
          <NuxtLink to="/about" class="nav-link">About</NuxtLink>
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
