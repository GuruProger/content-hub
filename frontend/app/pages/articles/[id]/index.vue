<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import type { Article, BookmarkOut, CommentOut, Page, UserPublic } from "~/types/api";
import { errorMessage, isApiError } from "~/utils/api-error";
import { buildTableOfContents, readingProgressPercent } from "~/utils/article";
import { reconcileSaveError } from "~/utils/bookmarks";
import { copyTextToClipboard } from "~/utils/clipboard";
import { addReplyToTree, countComments, removeCommentFromTree, updateCommentTree } from "~/utils/comments";
import { coverDataUri } from "~/utils/covers";
import { formatDate, readingTime } from "~/utils/format";
import { validateComment } from "~/utils/validation";

const route = useRoute();
const api = useApi();
const auth = useAuth();

const COMMENTS_LIMIT = 20;

const article = ref<Article | null>(null);
const author = ref<UserPublic | null>(null);
const loading = ref(true);
const errorStatus = ref(0);
const errorText = ref("");

const related = ref<Article[]>([]);
let relatedRequestId = 0;

const comments = ref<CommentOut[]>([]);
const commentsTotal = ref(0);
const commentsOffset = ref(0);
const commentsLoading = ref(false);
const commentsError = ref("");
const commentsLoaded = ref(false);
const commentOrder = ref<"asc" | "desc">("asc");
let commentsRequestId = 0;

const likeBusy = ref(false);
const likeError = ref("");
const saveBusy = ref(false);
const saveError = ref("");

const newComment = ref("");
const commentSubmitting = ref(false);
const commentFormError = ref("");

const showDeleteDialog = ref(false);
const deletingArticle = ref(false);
const deleteError = ref("");

const readingProgress = ref(0);
const copied = ref(false);
const copyError = ref("");
let copyResetTimer: ReturnType<typeof setTimeout> | undefined;
let articleRequestId = 0;
let resizeObserver: ResizeObserver | null = null;

function clearCopyTimer() {
  if (copyResetTimer) {
    clearTimeout(copyResetTimer);
    copyResetTimer = undefined;
  }
}

function updateReadingProgress() {
  readingProgress.value = readingProgressPercent(
    window.scrollY,
    document.documentElement.scrollHeight,
    window.innerHeight,
  );
}

async function copyArticleLink() {
  copyError.value = "";
  const url = `${window.location.origin}/articles/${articleId.value}`;
  const ok = await copyTextToClipboard(url);
  if (!ok) {
    copied.value = false;
    clearCopyTimer();
    copyError.value = "Could not copy the link. Copy it from the address bar instead.";
    return;
  }
  copied.value = true;
  clearCopyTimer();
  copyResetTimer = setTimeout(() => {
    copied.value = false;
    copyResetTimer = undefined;
  }, 2000);
}

onMounted(() => {
  updateReadingProgress();
  window.addEventListener("scroll", updateReadingProgress, { passive: true });
  window.addEventListener("resize", updateReadingProgress);
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(updateReadingProgress);
    resizeObserver.observe(document.body);
  }
});

onBeforeUnmount(() => {
  window.removeEventListener("scroll", updateReadingProgress);
  window.removeEventListener("resize", updateReadingProgress);
  if (resizeObserver) {
    resizeObserver.disconnect();
    resizeObserver = null;
  }
  clearCopyTimer();
});

const articleId = computed(() => {
  const raw = Number(route.params.id);
  return Number.isInteger(raw) && raw > 0 ? raw : 0;
});

const isOwner = computed(() =>
  Boolean(article.value && auth.user.value && article.value.user_id === auth.user.value.id),
);

const authorName = computed(() => author.value?.username || article.value?.author?.username || "Unknown");

const authorBio = computed(() => author.value?.bio || "");

const tagNames = computed(() => (article.value?.tags || []).map((tag) => tag.name));
const tableOfContents = computed(() => (article.value ? buildTableOfContents(article.value.content || "") : []));

const kicker = computed(() => {
  const tag = tagNames.value[0];
  return tag ? `Editorial · ${tag}` : "Editorial";
});

const readLabel = computed(() => readingTime(article.value?.content || ""));
const articleCover = computed(() => coverDataUri(article.value?.cover));

const hasMoreComments = computed(
  () => commentsOffset.value < commentsTotal.value && comments.value.length < commentsTotal.value,
);
const totalComments = computed(() => countComments(comments.value));

function compareComments(a: CommentOut, b: CommentOut): number {
  const timeA = Date.parse(a.created_at);
  const timeB = Date.parse(b.created_at);
  if (!Number.isNaN(timeA) && !Number.isNaN(timeB) && timeA !== timeB) {
    return timeA - timeB;
  }
  if (a.created_at !== b.created_at) return a.created_at < b.created_at ? -1 : 1;
  return a.id - b.id;
}

function sortComments(items: CommentOut[]): CommentOut[] {
  const direction = commentOrder.value === "desc" ? -1 : 1;
  return [...items].sort((a, b) => direction * compareComments(a, b));
}

function setCommentOrder(order: "asc" | "desc") {
  if (commentOrder.value === order) return;
  commentOrder.value = order;
  void loadComments(true);
}

useHead({
  title: computed(() => (article.value ? `${article.value.title} — Content Hub` : "Story — Content Hub")),
});

async function requireAuth() {
  if (auth.isAuthenticated.value) return true;
  await navigateTo({ path: "/login", query: { redirect: route.fullPath } });
  return false;
}

/** Clear every per-article view state so a new article never inherits old UI. */
function resetArticleState() {
  article.value = null;
  author.value = null;
  errorStatus.value = 0;
  errorText.value = "";
  related.value = [];
  relatedRequestId += 1;
  comments.value = [];
  commentsTotal.value = 0;
  commentsOffset.value = 0;
  commentsLoading.value = false;
  commentsError.value = "";
  commentsLoaded.value = false;
  commentOrder.value = "asc";
  commentsRequestId += 1;
  likeBusy.value = false;
  likeError.value = "";
  saveBusy.value = false;
  saveError.value = "";
  newComment.value = "";
  commentSubmitting.value = false;
  commentFormError.value = "";
  showDeleteDialog.value = false;
  deletingArticle.value = false;
  deleteError.value = "";
  copied.value = false;
  copyError.value = "";
  clearCopyTimer();
  readingProgress.value = 0;
}

async function loadAuthor(userId: number, requestId: number, articleKey: number) {
  try {
    const loaded = await api.get<UserPublic>(`/api/v1/users/${userId}`, { auth: false });
    if (requestId !== articleRequestId || articleId.value !== articleKey) return;
    author.value = loaded;
  } catch {
    if (requestId !== articleRequestId || articleId.value !== articleKey) return;
    author.value = null;
  }
}

async function loadRelated(targetId = articleId.value) {
  const id = targetId;
  if (!id) return;
  const requestId = ++relatedRequestId;
  related.value = [];
  try {
    const response = await api.get<Page<Article>>(`/api/v1/articles/${id}/related`, {
      query: { limit: 4 },
    });
    if (requestId !== relatedRequestId || articleId.value !== id) return;
    related.value = response.items;
  } catch {
    if (requestId !== relatedRequestId || articleId.value !== id) return;
    related.value = [];
  }
}

async function loadComments(reset = true) {
  const id = articleId.value;
  if (!id) return;
  const requestId = ++commentsRequestId;
  const order = commentOrder.value;
  commentsLoading.value = true;
  commentsError.value = "";
  if (reset) commentsOffset.value = 0;
  try {
    const response = await api.get<Page<CommentOut>>(`/api/v1/comments/article/${id}`, {
      query: {
        limit: COMMENTS_LIMIT,
        offset: reset ? 0 : commentsOffset.value,
        sort_by: "created_at",
        order,
      },
    });
    if (requestId !== commentsRequestId || order !== commentOrder.value || articleId.value !== id) {
      return;
    }
    if (reset) {
      comments.value = sortComments(response.items);
      commentsOffset.value = response.items.length;
    } else {
      const merged = new Map<number, CommentOut>();
      for (const item of comments.value) merged.set(item.id, item);
      for (const item of response.items) merged.set(item.id, item);
      comments.value = sortComments([...merged.values()]);
      commentsOffset.value += response.items.length;
    }
    commentsTotal.value = response.total;
    commentsLoaded.value = true;
  } catch (error) {
    if (requestId !== commentsRequestId || order !== commentOrder.value || articleId.value !== id) {
      return;
    }
    commentsError.value = errorMessage(error);
  } finally {
    if (requestId === commentsRequestId) commentsLoading.value = false;
  }
}

async function loadArticle() {
  const requestId = ++articleRequestId;
  const id = articleId.value;
  resetArticleState();
  loading.value = true;

  if (!id) {
    if (requestId !== articleRequestId || articleId.value !== id) return;
    errorStatus.value = 404;
    errorText.value = "Article not found.";
    loading.value = false;
    return;
  }

  try {
    const loaded = await api.get<Article>(`/api/v1/articles/${id}`);
    if (requestId !== articleRequestId || articleId.value !== id) return;
    article.value = loaded;
    loading.value = false;
    void loadAuthor(loaded.user_id, requestId, id);
    void loadRelated(id);
    await loadComments(true);
  } catch (error) {
    if (requestId !== articleRequestId || articleId.value !== id) return;
    if (isApiError(error)) {
      errorStatus.value = error.status;
      errorText.value = error.message;
    } else {
      errorText.value = errorMessage(error);
    }
    loading.value = false;
  }
}

async function toggleArticleLike() {
  if (!article.value) return;
  if (!(await requireAuth())) return;
  const uid = auth.user.value?.id;
  if (!uid || likeBusy.value) return;
  const target = article.value;
  const requestId = articleRequestId;
  likeBusy.value = true;
  likeError.value = "";
  try {
    if (target.is_liked) {
      try {
        await api.del(`/api/v1/like_articles/${target.id}/${uid}`);
        target.is_liked = false;
        target.like_count = Math.max(0, target.like_count - 1);
      } catch (error) {
        if (isApiError(error) && error.status === 404) {
          target.is_liked = false;
          target.like_count = Math.max(0, target.like_count - 1);
        } else {
          throw error;
        }
      }
    } else {
      try {
        await api.post("/api/v1/like_articles/", { article_id: target.id, user_id: uid });
        target.is_liked = true;
        target.like_count += 1;
      } catch (error) {
        if (isApiError(error) && error.status === 400 && /already exists/i.test(error.message)) {
          target.is_liked = true;
          target.like_count += 1;
        } else {
          throw error;
        }
      }
    }
  } catch (error) {
    if (requestId === articleRequestId) likeError.value = errorMessage(error);
  } finally {
    if (requestId === articleRequestId) likeBusy.value = false;
  }
}

async function toggleArticleSave() {
  if (!article.value) return;
  if (!(await requireAuth())) return;
  const uid = auth.user.value?.id;
  if (!uid || saveBusy.value) return;
  const target = article.value;
  const requestId = articleRequestId;
  const wantSaved = !target.is_saved;
  saveBusy.value = true;
  saveError.value = "";
  try {
    if (wantSaved) {
      await api.post<BookmarkOut>("/api/v1/bookmarks/", {
        article_id: target.id,
        user_id: uid,
      });
      target.is_saved = true;
    } else {
      await api.del(`/api/v1/bookmarks/${target.id}`);
      target.is_saved = false;
    }
  } catch (error) {
    if (requestId !== articleRequestId) return;
    const reconciled = reconcileSaveError(wantSaved, error);
    if (reconciled !== null) {
      target.is_saved = reconciled;
    } else {
      saveError.value = errorMessage(error);
    }
  } finally {
    if (requestId === articleRequestId) saveBusy.value = false;
  }
}

async function toggleCommentLike(comment: CommentOut) {
  if (!(await requireAuth())) return;
  const uid = auth.user.value?.id;
  if (!uid) return;
  if (comment.is_liked) {
    try {
      await api.del(`/api/v1/like_comments/${comment.id}/${uid}`);
      comment.is_liked = false;
      comment.like_count = Math.max(0, comment.like_count - 1);
    } catch (error) {
      if (isApiError(error) && error.status === 404) {
        comment.is_liked = false;
        comment.like_count = Math.max(0, comment.like_count - 1);
      } else {
        throw error;
      }
    }
  } else {
    try {
      await api.post("/api/v1/like_comments/", { comment_id: comment.id, user_id: uid });
      comment.is_liked = true;
      comment.like_count += 1;
    } catch (error) {
      if (isApiError(error) && error.status === 400 && /already exists/i.test(error.message)) {
        comment.is_liked = true;
        comment.like_count += 1;
      } else {
        throw error;
      }
    }
  }
}

async function submitComment() {
  if (!article.value) return;
  if (!(await requireAuth())) return;
  const uid = auth.user.value?.id;
  if (!uid) return;
  const targetId = article.value.id;
  const requestId = articleRequestId;
  const content = newComment.value;
  commentFormError.value = "";
  const validationError = validateComment(content, {
    blankMessage: "Write something before posting.",
  });
  if (validationError) {
    commentFormError.value = validationError;
    return;
  }
  commentSubmitting.value = true;
  try {
    const created = await api.post<CommentOut>("/api/v1/comments/", {
      content,
      article_id: targetId,
      user_id: uid,
    });
    if (requestId !== articleRequestId || article.value?.id !== targetId) return;
    if (!comments.value.some((item) => item.id === created.id)) {
      const rootComment: CommentOut = {
        ...created,
        parent_id: null,
        replies: created.replies ?? [],
        reply_count: created.reply_count ?? 0,
      };
      comments.value = sortComments([...comments.value, rootComment]);
    }
    commentsTotal.value += 1;
    newComment.value = "";
  } catch (error) {
    if (requestId === articleRequestId) commentFormError.value = errorMessage(error);
  } finally {
    if (requestId === articleRequestId) commentSubmitting.value = false;
  }
}

async function submitReply(root: CommentOut, content: string) {
  if (!article.value) return;
  if (!(await requireAuth())) throw new Error("Sign in to reply.");
  const uid = auth.user.value?.id;
  if (!uid) throw new Error("Sign in to reply.");
  const targetId = article.value.id;
  const requestId = articleRequestId;
  const created = await api.post<CommentOut>("/api/v1/comments/", {
    content,
    article_id: targetId,
    user_id: uid,
    parent_id: root.id,
  });
  if (requestId !== articleRequestId || article.value?.id !== targetId) return;
  comments.value = addReplyToTree(comments.value, root.id, {
    ...created,
    parent_id: root.id,
    replies: [],
    reply_count: 0,
  });
}

async function updateComment(comment: CommentOut, content: string) {
  const requestId = articleRequestId;
  const updated = await api.put<CommentOut>(`/api/v1/comments/${comment.id}`, { content });
  if (requestId !== articleRequestId) return;
  comments.value = updateCommentTree(comments.value, updated);
}

async function deleteComment(comment: CommentOut) {
  const requestId = articleRequestId;
  try {
    await api.del(`/api/v1/comments/${comment.id}`);
  } catch (error) {
    if (!(isApiError(error) && error.status === 404)) throw error;
  }
  if (requestId !== articleRequestId) return;
  const removed = removeCommentFromTree(comments.value, comment.id);
  comments.value = removed.items;
  if (removed.removedRoot) {
    commentsTotal.value = Math.max(0, commentsTotal.value - 1);
    commentsOffset.value = Math.max(0, commentsOffset.value - 1);
  }
}

async function deleteArticle() {
  if (!article.value) return;
  deletingArticle.value = true;
  deleteError.value = "";
  try {
    await api.del(`/api/v1/articles/${article.value.id}`);
    showDeleteDialog.value = false;
    const uid = auth.user.value?.id;
    await navigateTo(uid ? `/users/${uid}` : "/");
  } catch (error) {
    deleteError.value = errorMessage(error);
  } finally {
    deletingArticle.value = false;
  }
}

function goEdit() {
  if (article.value) navigateTo(`/articles/${article.value.id}/edit`);
}

watch(
  () => route.params.id,
  () => {
    loadArticle();
  },
  { immediate: true },
);

watch(
  () => auth.user.value?.id,
  () => {
    if (!loading.value) loadArticle();
  },
);

watch(
  () => [loading.value, article.value?.id, related.value.length, comments.value.length],
  async () => {
    await nextTick();
    updateReadingProgress();
  },
);
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div v-if="loading" class="loading-block">Loading story…</div>

    <template v-else-if="errorText || !article">
      <section class="page-shell">
        <EmptyState
          :title="errorStatus === 404 ? 'Article not found' : 'Could not load this story'"
          :text="
            errorStatus === 404
              ? 'This story does not exist, or it is a private draft belonging to another writer.'
              : errorText
          "
        >
          <div class="form-actions">
            <NuxtLink to="/" class="link-btn">All stories <span class="arr">→</span></NuxtLink>
            <PrimeButton v-if="errorStatus !== 404" label="Try again" class="btn-ghost" @click="loadArticle" />
          </div>
        </EmptyState>
      </section>
    </template>

    <template v-else>
      <div class="reading-progress" aria-hidden="true">
        <span :style="{ width: `${readingProgress}%` }"></span>
      </div>
      <div class="article-topbar">
        <NuxtLink to="/">← All stories</NuxtLink>
        <span>{{ kicker }}</span>
        <span>{{ formatDate(article.created_at) }}</span>
      </div>

      <header class="article-head">
        <div class="article-head-grid">
          <div class="article-title-block">
            <span v-if="!article.is_published" class="draft-banner"> Draft — visible only to you </span>
            <p class="kicker">{{ kicker }}</p>
            <h1>{{ article.title }}</h1>
            <div class="article-byline">
              <AvatarBadge :username="authorName" :avatar="author?.avatar || null" :size="34" />
              <span class="author">
                <NuxtLink :to="`/users/${article.user_id}`">{{ authorName }}</NuxtLink>
              </span>
              <span class="meta">
                {{ formatDate(article.created_at) }} · {{ readLabel }}
                <template v-if="article.updated_at !== article.created_at">
                  · Updated {{ formatDate(article.updated_at) }}
                </template>
              </span>
            </div>
          </div>
        </div>
      </header>

      <div class="article-layout">
        <aside class="article-rail article-rail-left" aria-label="Story details">
          <div v-if="tableOfContents.length >= 2" class="rail-block toc-block">
            <span class="rail-label">In this story</span>
            <nav aria-label="Table of contents">
              <ol class="toc-nav">
                <li v-for="entry in tableOfContents" :key="entry.id">
                  <a :href="`#${entry.id}`">{{ entry.text }}</a>
                </li>
              </ol>
            </nav>
          </div>
          <div class="rail-block">
            <span class="rail-label">Published</span>
            <div class="rail-value">{{ formatDate(article.created_at) }}</div>
          </div>
          <div class="rail-block">
            <span class="rail-label">Reading time</span>
            <div class="rail-value">{{ readLabel }}</div>
          </div>
          <div class="rail-block">
            <span class="rail-label">Status</span>
            <div class="rail-value">{{ article.is_published ? "Published" : "Private draft" }}</div>
          </div>
          <div v-if="tagNames.length" class="rail-block">
            <span class="rail-label">Filed under</span>
            <TagList :names="tagNames" class="rail-tags" />
          </div>
        </aside>

        <div class="article-body-col">
          <figure v-if="articleCover" class="article-cover">
            <img :src="articleCover" :alt="`Cover image for ${article.title}`" />
          </figure>
          <ArticleBody :content="article.content || ''" />

          <div class="article-tags-row">
            <TagList v-if="tagNames.length" :names="tagNames" />
            <div class="article-actions">
              <button
                type="button"
                class="like-btn"
                :class="{ 'is-liked': article.is_liked }"
                :disabled="likeBusy"
                :aria-pressed="article.is_liked"
                @click="toggleArticleLike"
              >
                <span class="sr-only">{{ article.is_liked ? "Unlike this story: " : "Like this story: " }}</span>
                <span class="heart" aria-hidden="true">♥</span>
                {{ article.like_count }} {{ article.like_count === 1 ? "like" : "likes" }}
              </button>
              <button
                type="button"
                class="save-btn"
                :class="{ 'is-saved': article.is_saved }"
                :disabled="saveBusy"
                :aria-pressed="article.is_saved"
                :aria-label="article.is_saved ? 'Remove this story from saved' : 'Save this story for later'"
                @click="toggleArticleSave"
              >
                <span aria-hidden="true">{{ saveBusy ? "…" : article.is_saved ? "✓" : "+" }}</span>
                {{ article.is_saved ? "Saved" : "Save" }}
              </button>
              <button
                type="button"
                class="save-btn copy-link-btn"
                :aria-label="copied ? 'Link copied to clipboard' : 'Copy link to this story'"
                @click="copyArticleLink"
              >
                <span aria-hidden="true">{{ copied ? "✓" : "↗" }}</span>
                {{ copied ? "Link copied" : "Copy link" }}
              </button>
              <span class="sr-only" role="status" aria-live="polite">
                {{ copied ? "Link copied to clipboard" : "" }}
              </span>
            </div>
          </div>
          <p v-if="likeError" class="field-error" role="alert">{{ likeError }}</p>
          <p v-if="saveError" class="field-error" role="alert">{{ saveError }}</p>
          <p v-if="copyError" class="field-error" role="alert">{{ copyError }}</p>

          <div class="article-author">
            <AvatarBadge :username="authorName" :avatar="author?.avatar || null" :size="56" />
            <div>
              <p class="author-label">About the author</p>
              <h2>
                <NuxtLink :to="`/users/${article.user_id}`">{{ authorName }}</NuxtLink>
              </h2>
              <p v-if="authorBio">{{ authorBio }}</p>
              <p v-else>{{ authorName }} has not written a bio yet.</p>
              <NuxtLink :to="`/users/${article.user_id}`" class="link-btn">
                More by {{ authorName }} <span class="arr">→</span>
              </NuxtLink>
            </div>
          </div>

          <section v-if="related.length" class="related-section" aria-labelledby="related-title">
            <div class="section-head related-head">
              <h2 id="related-title">More like this</h2>
              <p class="section-note">From the same topics</p>
            </div>
            <ol class="stories">
              <StoryRow v-for="(item, index) in related" :key="item.id" :article="item" :index="index" />
            </ol>
          </section>

          <section id="comments" class="comments-section" aria-labelledby="comments-title">
            <div class="comments-head">
              <h2 id="comments-title">Comments</h2>
              <div class="comments-head-tools">
                <span>
                  {{ totalComments }} {{ totalComments === 1 ? "comment" : "comments" }} ·
                  {{ commentOrder === "asc" ? "oldest first" : "newest first" }}
                </span>
                <div class="comment-sort" role="group" aria-label="Sort comments">
                  <button
                    type="button"
                    class="comment-sort-btn"
                    :class="{ 'is-active': commentOrder === 'asc' }"
                    :aria-pressed="commentOrder === 'asc'"
                    :disabled="commentsLoading"
                    @click="setCommentOrder('asc')"
                  >
                    Oldest
                  </button>
                  <button
                    type="button"
                    class="comment-sort-btn"
                    :class="{ 'is-active': commentOrder === 'desc' }"
                    :aria-pressed="commentOrder === 'desc'"
                    :disabled="commentsLoading"
                    @click="setCommentOrder('desc')"
                  >
                    Newest
                  </button>
                </div>
              </div>
            </div>

            <div v-if="commentsError" class="alert alert-error" role="alert">
              {{ commentsError }}
            </div>

            <p v-if="commentsLoading && !comments.length" class="field-hint">Loading comments…</p>

            <ol v-if="comments.length" class="comment-list">
              <CommentItem
                v-for="comment in comments"
                :key="comment.id"
                :comment="comment"
                :current-user-id="auth.user.value?.id ?? null"
                :on-toggle-like="toggleCommentLike"
                :on-update="updateComment"
                :on-delete="deleteComment"
                :on-reply="auth.isAuthenticated.value ? submitReply : undefined"
              />
            </ol>
            <p v-else-if="commentsLoaded && !commentsError" class="field-hint">
              No comments yet. Start the conversation below.
            </p>

            <div v-if="hasMoreComments" class="comments-more">
              <PrimeButton
                :label="commentsLoading ? 'Loading…' : `Load more comments (${commentsTotal - comments.length})`"
                class="btn-ghost btn-sm"
                :disabled="commentsLoading"
                @click="loadComments(false)"
              />
            </div>

            <form v-if="auth.isAuthenticated.value" class="comment-form" @submit.prevent="submitComment">
              <h3>Leave a comment</h3>
              <div v-if="commentFormError" class="alert alert-error" role="alert">
                {{ commentFormError }}
              </div>
              <PrimeTextarea
                v-model="newComment"
                rows="4"
                placeholder="Write a comment…"
                aria-label="Write a comment"
                :invalid="Boolean(commentFormError)"
              />
              <div class="comment-form-actions">
                <span class="field-hint">{{ newComment.length }} / 10000 characters.</span>
                <PrimeButton type="submit" label="Post comment" :loading="commentSubmitting" />
              </div>
            </form>
            <p v-else class="comment-signin">
              <NuxtLink :to="{ path: '/login', query: { redirect: route.fullPath } }"> Sign in </NuxtLink>
              to leave a comment or like this story.
            </p>
          </section>
        </div>

        <aside class="article-rail article-rail-right" aria-label="Story actions">
          <div class="rail-block">
            <span class="rail-label">At a glance</span>
            <div class="rail-stats">
              <div class="rail-stat">
                <b>{{ article.like_count }}</b>
                <span>{{ article.like_count === 1 ? "like" : "likes" }}</span>
              </div>
              <div class="rail-stat">
                <b>{{ article.rating > 0 ? article.rating.toFixed(1) : "—" }}</b>
                <span>rating</span>
              </div>
              <div class="rail-stat">
                <b>{{ totalComments }}</b>
                <span>{{ totalComments === 1 ? "comment" : "comments" }}</span>
              </div>
            </div>
          </div>

          <div class="rail-block">
            <span class="rail-label">Author</span>
            <div class="rail-author">
              <AvatarBadge :username="authorName" :avatar="author?.avatar || null" :size="38" />
              <NuxtLink :to="`/users/${article.user_id}`">{{ authorName }}</NuxtLink>
            </div>
          </div>

          <div v-if="isOwner" class="rail-block">
            <span class="rail-label">Owner actions</span>
            <div class="owner-actions">
              <PrimeButton label="Edit story" class="btn-ghost btn-sm" @click="goEdit" />
              <PrimeButton label="Delete story" class="btn-danger btn-sm" @click="showDeleteDialog = true" />
            </div>
          </div>
        </aside>
      </div>

      <PrimeDialog v-model:visible="showDeleteDialog" modal header="Delete this story?">
        <p>
          “{{ article.title }}” will be removed permanently along with its comments and likes. This cannot be undone.
        </p>
        <div v-if="deleteError" class="alert alert-error" role="alert">{{ deleteError }}</div>
        <div class="form-actions">
          <PrimeButton label="Yes, delete" class="btn-danger" :loading="deletingArticle" @click="deleteArticle" />
          <PrimeButton label="Cancel" class="btn-ghost" :disabled="deletingArticle" @click="showDeleteDialog = false" />
        </div>
      </PrimeDialog>
    </template>
  </main>
</template>
