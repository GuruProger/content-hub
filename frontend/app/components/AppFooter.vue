<script setup lang="ts">
import { isNavigationFailure } from "vue-router";
import { logoutRedirectTarget } from "~/utils/auth-routes";
import { buildFeedUrl } from "~/utils/feed";
import { scrollToTopBehavior } from "~/utils/motion";

const auth = useAuth();
const route = useRoute();
const config = useRuntimeConfig();
const feedUrl = computed(() => buildFeedUrl(String(config.public.apiBase || "")));

function scrollToTop() {
  if (!import.meta.client) return;
  window.scrollTo({ top: 0, behavior: scrollToTopBehavior() });
}

async function handleLogout() {
  const target = logoutRedirectTarget(route.path);
  if (target) {
    const failure = await navigateTo(target);
    if (isNavigationFailure(failure)) return;
  }
  await auth.logout();
}
</script>

<template>
  <footer class="site-footer">
    <div class="wrap">
      <div class="footer-mark" aria-label="Content Hub">
        <span>Content Hub</span>
        <span class="dot" aria-hidden="true"></span>
      </div>
      <div class="footer-grid">
        <div class="f-about">
          <span class="f-label">About</span>
          <p>
            An independent journal of software craft — backend engineering, interface design, and
            the daily practice of shipping work that lasts.
          </p>
        </div>
        <div class="f-explore">
          <span class="f-label">Explore</span>
          <ul class="f-list">
            <li><NuxtLink to="/">Stories</NuxtLink></li>
            <li><NuxtLink to="/writers">Writers</NuxtLink></li>
            <li><NuxtLink to="/articles/new">Write</NuxtLink></li>
            <li>
              <a :href="feedUrl" type="application/rss+xml">RSS feed</a>
            </li>
            <li><NuxtLink to="/about">About</NuxtLink></li>
          </ul>
        </div>
        <div class="f-topics">
          <span class="f-label">Account</span>
          <ul class="f-list">
            <li v-if="auth.isAuthenticated.value && auth.user.value">
              <NuxtLink :to="`/users/${auth.user.value.id}`">Profile</NuxtLink>
            </li>
            <li v-if="auth.isAuthenticated.value"><NuxtLink to="/saved">Saved</NuxtLink></li>
            <li v-if="!auth.isAuthenticated.value"><NuxtLink to="/login">Sign in</NuxtLink></li>
            <li v-if="!auth.isAuthenticated.value"><NuxtLink to="/register">Register</NuxtLink></li>
            <li v-if="auth.isAuthenticated.value">
              <button type="button" class="footer-link-btn" @click="handleLogout">Log out</button>
            </li>
          </ul>
        </div>
        <div class="f-colophon">
          <span class="f-label">Colophon</span>
          <p class="stamp">Grid &amp; Ink Edition</p>
          <p>
            Set in Liberation Sans and JetBrains Mono. Drawn on a twelve-column grid with fine
            rules and a single signal red.
          </p>
          <button type="button" class="top-link" @click="scrollToTop">Back to top ↑</button>
        </div>
      </div>
      <div class="footer-bottom">
        <span><b>© 2026 Content Hub</b> — All rights reserved</span>
        <span class="spacer"></span>
        <span>Nuxt 3 · PrimeVue 5 · Grid &amp; Ink</span>
      </div>
    </div>
  </footer>
</template>
