<script setup lang="ts">
import { buildFeedUrl } from "~/utils/feed";

const config = useRuntimeConfig();
const feedUrl = buildFeedUrl(String(config.public.apiBase || ""));

useHead({
  link: [
    {
      rel: "alternate",
      type: "application/rss+xml",
      title: "Content Hub — Stories",
      href: feedUrl,
    },
  ],
});
</script>

<template>
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>
