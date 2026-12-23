<script setup lang="ts">
withDefaults(
  defineProps<{
    names: string[];
    active?: string;
    linkable?: boolean;
  }>(),
  { active: "", linkable: true },
);
</script>

<template>
  <ul v-if="names.length" class="tag-list">
    <li v-for="name in names" :key="name">
      <NuxtLink
        v-if="linkable"
        :to="{ path: '/', query: { tag: name } }"
        class="tag-link"
        :class="{ 'is-active': active === name }"
      >
        {{ name }}
      </NuxtLink>
      <span v-else class="tag-link">{{ name }}</span>
    </li>
  </ul>
</template>
