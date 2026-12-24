<script setup lang="ts">
import type { NuxtError } from "#app";

const props = defineProps<{ error: NuxtError }>();

const code = computed(() => (props.error?.statusCode ? String(props.error.statusCode) : "500"));
const title = computed(() => {
  if (code.value === "404") return "This page is not in the issue.";
  if (code.value === "403") return "You do not have access to this page.";
  return "Something went wrong in the press room.";
});
const message = computed(() => {
  if (code.value === "404") {
    return "The story, profile or page you were looking for does not exist, or it is a private draft.";
  }
  return props.error?.message || "Please try again in a moment.";
});

function goHome() {
  clearError({ redirect: "/" });
}
</script>

<template>
  <NuxtLayout>
    <main id="main-content" tabindex="-1" class="wrap">
      <section class="error-page">
        <p class="kicker">Error {{ code }}</p>
        <p class="error-code" aria-hidden="true">{{ code }}</p>
        <h1>{{ title }}</h1>
        <p>{{ message }}</p>
        <div class="form-actions">
          <PrimeButton label="Back to the front page" @click="goHome" />
        </div>
      </section>
    </main>
  </NuxtLayout>
</template>
