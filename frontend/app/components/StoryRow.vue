<script setup lang="ts">
import type { Article } from "~/types/api";
import { coverDataUri } from "~/utils/covers";
import { buildExcerpt, readingTime } from "~/utils/format";

const props = withDefaults(
  defineProps<{
    article: Article;
    index?: number;
    showIndex?: boolean;
    onToggleSave?: (article: Article) => Promise<void> | void;
  }>(),
  { index: 0, showIndex: true, onToggleSave: undefined },
);

const saving = ref(false);

async function handleToggleSave() {
  if (!props.onToggleSave || saving.value) return;
  saving.value = true;
  try {
    await props.onToggleSave(props.article);
  } finally {
    saving.value = false;
  }
}

const category = computed(() => props.article.tags?.[0]?.name || "Story");

const coverSrc = computed(() => coverDataUri(props.article.cover));

const excerpt = computed(() => {
  if (props.article.content) return buildExcerpt(props.article.content, 175);
  if (props.article.tags?.length) {
    return `Filed under ${props.article.tags.map((tag) => tag.name).join(", ")}.`;
  }
  return "";
});

const stats = computed(() => {
  const parts: string[] = [];
  if (props.article.content) parts.push(readingTime(props.article.content));
  parts.push(`${props.article.like_count} ${props.article.like_count === 1 ? "like" : "likes"}`);
  const comments = props.article.comment_count || 0;
  if (comments > 0) parts.push(`${comments} ${comments === 1 ? "comment" : "comments"}`);
  if (props.article.rating > 0) parts.push(`Rating ${props.article.rating.toFixed(1)}`);
  return parts.join(" · ");
});

const indexLabel = computed(() => String(props.index + 1).padStart(2, "0"));
</script>

<template>
  <li class="story-row">
    <span v-if="showIndex" class="story-idx" aria-hidden="true">{{ indexLabel }}</span>
    <div class="story-body">
      <img v-if="coverSrc" class="story-thumb" :src="coverSrc" alt="" loading="lazy" />
      <div class="story-text">
        <p class="story-cat">
          {{ category }}
          <span v-if="!article.is_published" class="draft-flag">· Draft</span>
        </p>
        <h3 class="story-title">
          <NuxtLink :to="`/articles/${article.id}`">{{ article.title }}</NuxtLink>
        </h3>
        <p v-if="excerpt" class="story-excerpt">{{ excerpt }}</p>
      </div>
    </div>
    <div class="story-meta">
      <NuxtLink :to="`/users/${article.user_id}`" class="m-author">
        {{ article.author?.username || "Unknown" }}
      </NuxtLink>
      <span class="m-arrow" aria-hidden="true">→</span>
      <span class="m-stats">{{ stats }}</span>
      <button
        v-if="onToggleSave"
        type="button"
        class="save-btn is-sm story-save-btn"
        :class="{ 'is-saved': article.is_saved }"
        :disabled="saving"
        :aria-pressed="article.is_saved"
        :aria-label="
          article.is_saved ? `Remove ${article.title} from saved stories` : `Save ${article.title} for later`
        "
        @click="handleToggleSave"
      >
        <span aria-hidden="true">{{ saving ? "…" : article.is_saved ? "✓" : "+" }}</span>
        {{ article.is_saved ? "Saved" : "Save" }}
      </button>
    </div>
  </li>
</template>
