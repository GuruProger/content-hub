<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { errorMessage, isApiError } from "~/utils/api-error";
import { followButtonAriaLabel, followButtonText, followEndpoint } from "~/utils/follows";

const props = withDefaults(
  defineProps<{
    userId: number;
    username: string;
    isFollowing?: boolean;
    followersCount?: number;
    compact?: boolean;
  }>(),
  { isFollowing: false, followersCount: 0, compact: false },
);

const emit = defineEmits<{
  (event: "updated", payload: { isFollowing: boolean; followersCount: number }): void;
}>();

const api = useApi();
const auth = useAuth();
const route = useRoute();

const following = ref(props.isFollowing);
const followers = ref(props.followersCount);
const pending = ref(false);
const errorText = ref("");

watch(
  () => props.isFollowing,
  (value) => {
    following.value = value;
  },
);
watch(
  () => props.followersCount,
  (value) => {
    followers.value = value;
  },
);

const text = computed(() => followButtonText(following.value, pending.value));
const ariaLabel = computed(() => followButtonAriaLabel(props.username, following.value));

async function toggle() {
  if (pending.value) return;
  if (!auth.isAuthenticated.value) {
    await navigateTo({ path: "/login", query: { redirect: route.fullPath } });
    return;
  }
  errorText.value = "";
  pending.value = true;
  const next = !following.value;
  try {
    if (next) {
      await api.post(followEndpoint(props.userId));
    } else {
      try {
        await api.del(followEndpoint(props.userId));
      } catch (error) {
        if (!(isApiError(error) && error.status === 404)) throw error;
      }
    }
    following.value = next;
    followers.value = Math.max(0, followers.value + (next ? 1 : -1));
    emit("updated", { isFollowing: following.value, followersCount: followers.value });
  } catch (error) {
    errorText.value = errorMessage(error);
  } finally {
    pending.value = false;
  }
}
</script>

<template>
  <div class="follow-control" :class="{ 'is-compact': compact }">
    <button
      type="button"
      class="follow-btn"
      :class="{ 'is-following': following }"
      :disabled="pending"
      :aria-pressed="following"
      :aria-label="ariaLabel"
      @click="toggle"
    >
      {{ text }}
    </button>
    <span v-if="compact && followersCount !== undefined" class="follow-count">{{ followers }}</span>
    <p v-if="errorText" class="follow-error" role="alert">{{ errorText }}</p>
  </div>
</template>
