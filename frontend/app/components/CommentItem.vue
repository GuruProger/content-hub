<script setup lang="ts">
import type { CommentOut } from "~/types/api";
import { errorMessage } from "~/utils/api-error";
import { relativeTime } from "~/utils/format";
import { validateComment } from "~/utils/validation";

const props = withDefaults(
  defineProps<{
    comment: CommentOut;
    currentUserId: number | null;
    isReply?: boolean;
    onToggleLike: (comment: CommentOut) => Promise<void>;
    onUpdate: (comment: CommentOut, content: string) => Promise<void>;
    onDelete: (comment: CommentOut) => Promise<void>;
    onReply?: (comment: CommentOut, content: string) => Promise<void>;
  }>(),
  { isReply: false, onReply: undefined },
);

const editing = ref(false);
const draft = ref(props.comment.content);
const confirmingDelete = ref(false);
const busyLike = ref(false);
const busySave = ref(false);
const busyDelete = ref(false);
const localError = ref("");

const replying = ref(false);
const replyDraft = ref("");
const busyReply = ref(false);
const replyError = ref("");

const isOwner = computed(() => props.currentUserId !== null && props.currentUserId === props.comment.user_id);
const authorName = computed(() => props.comment.author?.username || "Unknown");
const canReply = computed(() => !props.isReply && Boolean(props.onReply));

function startEdit() {
  draft.value = props.comment.content;
  localError.value = "";
  editing.value = true;
  confirmingDelete.value = false;
  cancelReply();
}

function cancelEdit() {
  editing.value = false;
  draft.value = props.comment.content;
  localError.value = "";
}

function startReply() {
  replying.value = true;
  replyDraft.value = "";
  replyError.value = "";
  editing.value = false;
  confirmingDelete.value = false;
}

function cancelReply() {
  replying.value = false;
  replyDraft.value = "";
  replyError.value = "";
}

async function submitReply() {
  if (!props.onReply) return;
  const content = replyDraft.value;
  const validationError = validateComment(content, {
    blankMessage: "Write a reply before posting.",
  });
  if (validationError) {
    replyError.value = validationError;
    return;
  }
  busyReply.value = true;
  replyError.value = "";
  try {
    await props.onReply(props.comment, content);
    replying.value = false;
    replyDraft.value = "";
  } catch (error) {
    replyError.value = errorMessage(error);
  } finally {
    busyReply.value = false;
  }
}

async function saveEdit() {
  const content = draft.value;
  const validationError = validateComment(content);
  if (validationError) {
    localError.value = validationError;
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
  <li class="comment" :class="{ 'is-reply': isReply }">
    <AvatarBadge :username="authorName" :size="isReply ? 32 : 40" />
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
            <PrimeButton label="Save" class="btn-sm" :loading="busySave" @click="saveEdit" />
            <PrimeButton label="Cancel" class="btn-ghost btn-sm" :disabled="busySave" @click="cancelEdit" />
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
          @click="toggleLike"
        >
          <span class="heart" aria-hidden="true">♥</span>
          <span class="sr-only">{{ comment.is_liked ? "Unlike" : "Like" }} comment by {{ authorName }}: </span>
          {{ comment.like_count }}
        </button>
        <button
          v-if="canReply"
          type="button"
          class="comment-action"
          :aria-label="`Reply to ${authorName}`"
          @click="startReply"
        >
          Reply
        </button>
        <template v-if="isOwner">
          <button type="button" class="comment-action" @click="startEdit">Edit</button>
          <button type="button" class="comment-action" @click="confirmingDelete = true">Delete</button>
        </template>
      </div>

      <form v-if="replying && canReply" class="comment-reply-form" @submit.prevent="submitReply">
        <PrimeTextarea
          v-model="replyDraft"
          rows="3"
          :aria-label="`Reply to ${authorName}`"
          :placeholder="`Reply to ${authorName}…`"
          :invalid="Boolean(replyError)"
        />
        <div v-if="replyError" class="field-error" role="alert">{{ replyError }}</div>
        <div class="comment-edit-actions">
          <PrimeButton type="submit" label="Post reply" class="btn-sm" :loading="busyReply" />
          <PrimeButton label="Cancel" class="btn-ghost btn-sm" :disabled="busyReply" @click="cancelReply" />
        </div>
      </form>

      <div v-if="confirmingDelete && !editing" class="comment-edit-actions">
        <span class="field-error">Delete this comment?</span>
        <PrimeButton label="Yes, delete" class="btn-danger btn-sm" :loading="busyDelete" @click="deleteComment" />
        <PrimeButton label="Keep" class="btn-ghost btn-sm" :disabled="busyDelete" @click="confirmingDelete = false" />
      </div>

      <p v-if="localError" class="field-error" role="alert">{{ localError }}</p>

      <ol v-if="!isReply && comment.replies?.length" class="comment-replies">
        <CommentItem
          v-for="reply in comment.replies"
          :key="reply.id"
          :comment="reply"
          :current-user-id="currentUserId"
          :is-reply="true"
          :on-toggle-like="onToggleLike"
          :on-update="onUpdate"
          :on-delete="onDelete"
        />
      </ol>
    </div>
  </li>
</template>
