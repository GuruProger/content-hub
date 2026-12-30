<script setup lang="ts">
import { computed } from "vue";
import { avatarDataUri, initials } from "~/utils/format";

const props = withDefaults(
  defineProps<{
    username?: string | null;
    avatar?: string | null;
    size?: number;
  }>(),
  { username: "", avatar: null, size: 40 },
);

const src = computed(() => avatarDataUri(props.avatar));
const label = computed(() => initials(props.username));
</script>

<template>
  <span
    class="avatar-badge"
    role="img"
    :style="{ '--avatar-size': `${size}px` }"
    :aria-label="username ? `Avatar of ${username}` : undefined"
  >
    <img v-if="src" :src="src" alt="" />
    <span v-else aria-hidden="true">{{ label }}</span>
  </span>
</template>
