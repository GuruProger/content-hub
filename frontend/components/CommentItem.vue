<script setup lang="ts">
import type { CommentOut } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import { relativeTime } from "~/utils/format";

const props = defineProps<{
  comment: CommentOut;
  currentUserId: number | null;
  onToggleLike: (comment: CommentOut) => Promise<void>;
  onUpdate: (comment: CommentOut, content: string) => Promise<void>;
  onDelete: (comment: CommentOut) => Promise<void>;
}>();

const editing = ref(false);
const draft = ref(props.comment.content);
const confirmingDelete = ref(false);
const busyLike = ref(false);
const busySave = ref(false);
const busyDelete = ref(false);
const localError = ref("");

const isOwner = computed(
  () => props.currentUserId !== null && props.currentUserId === props.comment.user_id,
);

const authorName = computed(() => props.comment.author?.username || "Unknown");

function startEdit() {
  draft.value = props.comment.content;
  localError.value = "";
  editing.value = true;
  confirmingDelete.value = false;
}

function cancelEdit() {
  editing.value = false;
  draft.value = props.comment.content;
  localError.value = "";
}

async function saveEdit() {
  const content = draft.value;
  if (!content.trim()) {
    localError.value = "Comment text cannot be blank.";
    return;
  }
  if (content.length > 10000) {
    localError.value = "Comment must be at most 10000 characters.";
    return;
  }
  if (content.includes("\u0000")) {
    localError.value = "Comment contains an invalid character.";
    return;
  }
  busySave.value = true;
  localError.value = "";
  try {
    await props.onUpdate(props.comment, content);
    editing.value = false;
  } catch (error) {
    localError.value = errorMessage(error);
  } finally {
    busySave.value = false;
  }
}

async function toggleLike() {
  busyLike.value = true;
  localError.value = "";
  try {
    await props.onToggleLike(props.comment);
  } catch (error) {
    localError.value = errorMessage(error);
  } finally {
    busyLike.value = false;
  }
}

async function deleteComment() {
  busyDelete.value = true;
  localError.value = "";
  try {
    await props.onDelete(props.comment);
  } catch (error) {
    localError.value = errorMessage(error);
    confirmingDelete.value = false;
  } finally {
    busyDelete.value = false;
  }
}
</script>

<template>
  <li class="comment">
    <AvatarBadge :username="authorName" :size="40" />
    <div class="comment-main">
      <div class="comment-head">
        <NuxtLink :to="`/users/${comment.user_id}`" class="comment-author">
          {{ authorName }}
        </NuxtLink>
        <span class="comment-time">{{ relativeTime(comment.created_at) }}</span>
      </div>

      <template v-if="editing">
        <div class="comment-edit">
          <PrimeTextarea v-model="draft" rows="3" aria-label="Edit comment" />
          <div class="comment-edit-actions">
            <PrimeButton
              label="Save"
              class="btn-sm"
              :loading="busySave"
              @click="saveEdit"
            />
            <PrimeButton
              label="Cancel"
              class="btn-ghost btn-sm"
              :disabled="busySave"
              @click="cancelEdit"
            />
          </div>
        </div>
      </template>
      <p v-else class="comment-text">{{ comment.content }}</p>

      <div v-if="!editing" class="comment-actions">
        <button
          type="button"
          class="like-btn is-sm"
          :class="{ 'is-liked': comment.is_liked }"
          :disabled="busyLike"
          :aria-pressed="comment.is_liked"
          :aria-label="`${comment.is_liked ? 'Unlike' : 'Like'} comment by ${authorName}`"
          @click="toggleLike"
        >
          <span class="heart" aria-hidden="true">♥</span>
          {{ comment.like_count }}
        </button>
        <template v-if="isOwner">
          <button type="button" class="comment-action" @click="startEdit">Edit</button>
          <button type="button" class="comment-action" @click="confirmingDelete = true">
            Delete
          </button>
        </template>
      </div>

      <div v-if="confirmingDelete && !editing" class="comment-edit-actions">
        <span class="field-error">Delete this comment?</span>
        <PrimeButton
          label="Yes, delete"
          class="btn-danger btn-sm"
          :loading="busyDelete"
          @click="deleteComment"
        />
        <PrimeButton
          label="Keep"
          class="btn-ghost btn-sm"
          :disabled="busyDelete"
          @click="confirmingDelete = false"
        />
      </div>

      <p v-if="localError" class="field-error" role="alert">{{ localError }}</p>
    </div>
  </li>
</template>
