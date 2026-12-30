<script setup lang="ts">
import { nextTick, onBeforeUnmount } from "vue";
import { coverDataUri, validateCoverFile, type CoverChange } from "~/utils/covers";
import { parseTags, readingTime, validateTags } from "~/utils/format";

export interface ArticleFormInitial {
  title: string;
  content: string;
  tags: string[];
  is_published: boolean;
}

export interface ArticleFormPayload {
  title: string;
  content: string;
  tags: string[];
  is_published: boolean;
}

const props = withDefaults(
  defineProps<{
    initial?: ArticleFormInitial;
    initialCover?: string | null;
    submitLabel?: string;
    loading?: boolean;
    formError?: string;
    fieldErrors?: Record<string, string>;
    statusText?: string;
  }>(),
  {
    initial: () => ({ title: "", content: "", tags: [], is_published: false }),
    initialCover: null,
    submitLabel: "Save article",
    loading: false,
    formError: "",
    fieldErrors: () => ({}),
    statusText: "",
  },
);

const emit = defineEmits<{
  submit: [payload: ArticleFormPayload];
  cancel: [];
  change: [payload: ArticleFormPayload];
  coverChange: [change: CoverChange];
}>();

type EditorTab = "write" | "preview";
const TAB_ORDER: EditorTab[] = ["write", "preview"];

const title = ref(props.initial.title);
const content = ref(props.initial.content);
const tagsRaw = ref(props.initial.tags.join(", "));
const isPublished = ref(props.initial.is_published);
const localErrors = ref<Record<string, string>>({});
const activeTab = ref<EditorTab>("write");
const writeTabRef = ref<HTMLButtonElement | null>(null);
const previewTabRef = ref<HTMLButtonElement | null>(null);

const coverInput = ref<HTMLInputElement | null>(null);
const coverPreview = ref<string | null>(null);
const coverRemoved = ref(false);
const coverError = ref("");

const displayedCover = computed(() => {
  if (coverPreview.value) return coverPreview.value;
  if (coverRemoved.value) return null;
  return coverDataUri(props.initialCover);
});
const coverErrorText = computed(() => props.fieldErrors.cover || coverError.value);

function revokeCoverPreview() {
  if (coverPreview.value) {
    URL.revokeObjectURL(coverPreview.value);
    coverPreview.value = null;
  }
}

onBeforeUnmount(revokeCoverPreview);

function onCoverSelected(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0] || null;
  if (!file) return;
  coverError.value = "";
  const validationError = validateCoverFile(file);
  if (validationError) {
    coverError.value = validationError;
    input.value = "";
    return;
  }
  revokeCoverPreview();
  coverPreview.value = URL.createObjectURL(file);
  coverRemoved.value = false;
  emit("coverChange", { file, remove: false });
}

function removeCover() {
  coverError.value = "";
  revokeCoverPreview();
  coverRemoved.value = true;
  if (coverInput.value) coverInput.value.value = "";
  emit("coverChange", { file: null, remove: true });
}

const parsedTags = computed(() => parseTags(tagsRaw.value));

const combinedErrors = computed(() => ({ ...props.fieldErrors, ...localErrors.value }));

function currentPayload(): ArticleFormPayload {
  return {
    title: title.value,
    content: content.value,
    tags: parsedTags.value,
    is_published: isPublished.value,
  };
}

watch([title, content, tagsRaw, isPublished], () => {
  emit("change", currentPayload());
});

function selectTab(tab: EditorTab) {
  activeTab.value = tab;
}

function onTabKeydown(event: KeyboardEvent, current: EditorTab) {
  let nextIndex: number | null = null;
  if (event.key === "ArrowRight") {
    nextIndex = (TAB_ORDER.indexOf(current) + 1) % TAB_ORDER.length;
  } else if (event.key === "ArrowLeft") {
    nextIndex = (TAB_ORDER.indexOf(current) - 1 + TAB_ORDER.length) % TAB_ORDER.length;
  } else if (event.key === "Home") {
    nextIndex = 0;
  } else if (event.key === "End") {
    nextIndex = TAB_ORDER.length - 1;
  }
  if (nextIndex === null) return;
  event.preventDefault();
  const next = TAB_ORDER[nextIndex];
  if (!next) return;
  activeTab.value = next;
  nextTick(() => (next === "write" ? writeTabRef : previewTabRef).value?.focus());
}

function validate(): boolean {
  const errors: Record<string, string> = {};
  if (!title.value.trim()) {
    errors.title = "Title is required.";
  } else if (title.value.length > 255) {
    errors.title = "Title must be at most 255 characters.";
  }
  if (!content.value.trim()) {
    errors.content = "Content is required.";
  } else if (content.value.length > 100000) {
    errors.content = "Content must be at most 100000 characters.";
  }
  const tagError = validateTags(parsedTags.value);
  if (tagError) errors.tags = tagError;
  localErrors.value = errors;
  return Object.keys(errors).length === 0;
}

function onSubmit() {
  if (!validate()) return;
  emit("submit", {
    title: title.value,
    content: content.value,
    tags: parsedTags.value,
    is_published: isPublished.value,
  });
}
</script>

<template>
  <form class="editor-form" novalidate @submit.prevent="onSubmit">
    <div v-if="formError" class="alert alert-error" role="alert">{{ formError }}</div>

    <div class="form-grid">
      <div class="form-field span-2">
        <label class="field-label" for="article-title">Title</label>
        <PrimeInputText
          id="article-title"
          v-model="title"
          placeholder="A clear, specific headline"
          maxlength="255"
          :invalid="Boolean(combinedErrors.title)"
        />
        <span class="field-hint">{{ title.length }} / 255 characters.</span>
        <span v-if="combinedErrors.title" class="field-error">{{ combinedErrors.title }}</span>
      </div>

      <div class="form-field span-2">
        <label class="field-label" for="article-cover">Cover image</label>
        <div class="cover-upload">
          <div v-if="displayedCover" class="cover-preview">
            <img :src="displayedCover" alt="Cover preview" />
          </div>
          <div class="cover-upload-controls">
            <input
              id="article-cover"
              ref="coverInput"
              class="cover-file-input"
              type="file"
              accept="image/jpeg,image/jpg,image/png,image/webp,image/gif"
              aria-describedby="article-cover-hint"
              @change="onCoverSelected"
            />
            <div id="article-cover-hint" class="field-hint">
              JPEG, PNG, WEBP or GIF · up to 5 MB. Shown in the feed and at the top of the story.
            </div>
            <PrimeButton
              v-if="displayedCover"
              type="button"
              label="Remove cover"
              class="btn-ghost"
              @click="removeCover"
            />
          </div>
        </div>
        <span v-if="coverErrorText" class="field-error">{{ coverErrorText }}</span>
      </div>

      <div class="form-field span-2 editor-content">
        <div class="editor-field-head">
          <label class="field-label" for="article-content">Content</label>
          <div class="editor-mode-tabs" role="tablist" aria-label="Editor mode">
            <button
              id="editor-tab-write"
              ref="writeTabRef"
              type="button"
              role="tab"
              class="editor-tab-btn"
              :class="{ 'is-active': activeTab === 'write' }"
              :aria-selected="activeTab === 'write'"
              aria-controls="editor-panel-write"
              :tabindex="activeTab === 'write' ? 0 : -1"
              @click="selectTab('write')"
              @keydown="onTabKeydown($event, 'write')"
            >
              Write
            </button>
            <button
              id="editor-tab-preview"
              ref="previewTabRef"
              type="button"
              role="tab"
              class="editor-tab-btn"
              :class="{ 'is-active': activeTab === 'preview' }"
              :aria-selected="activeTab === 'preview'"
              aria-controls="editor-panel-preview"
              :tabindex="activeTab === 'preview' ? 0 : -1"
              @click="selectTab('preview')"
              @keydown="onTabKeydown($event, 'preview')"
            >
              Preview
            </button>
          </div>
        </div>
        <div v-show="activeTab === 'write'" id="editor-panel-write" role="tabpanel" aria-labelledby="editor-tab-write">
          <PrimeTextarea
            id="article-content"
            v-model="content"
            rows="18"
            placeholder="Write your story…&#10;&#10;Blank lines start new paragraphs. Use ## for a subheading, > for a pull quote, and ``` fences for code."
            :invalid="Boolean(combinedErrors.content)"
          />
          <span class="field-hint">
            Plain text with light markup: blank-line paragraphs, ## headings, &gt; pull quotes and ``` fenced code
            blocks. {{ content.length }} / 100000 characters · {{ readingTime(content) }}.
          </span>
          <span v-if="combinedErrors.content" class="field-error">{{ combinedErrors.content }}</span>
        </div>
        <div
          v-show="activeTab === 'preview'"
          id="editor-panel-preview"
          class="editor-preview"
          role="tabpanel"
          aria-labelledby="editor-tab-preview"
          tabindex="0"
        >
          <div class="editor-preview-head">
            <p class="kicker">Live preview</p>
            <h3 class="editor-preview-title">{{ title.trim() || "Untitled story" }}</h3>
            <TagList v-if="parsedTags.length" :names="parsedTags" :linkable="false" />
          </div>
          <ArticleBody v-if="content.trim()" :content="content" />
          <p v-else class="editor-preview-empty">
            Nothing to preview yet. Start writing to see how your story will look.
          </p>
        </div>
      </div>

      <div class="form-field span-2">
        <label class="field-label" for="article-tags">Tags</label>
        <PrimeInputText
          id="article-tags"
          v-model="tagsRaw"
          placeholder="python, fastapi, architecture"
          :invalid="Boolean(combinedErrors.tags)"
        />
        <span class="field-hint"> Comma-separated, stored lowercase. Up to 20 tags, each 1–50 characters. </span>
        <TagList v-if="parsedTags.length" :names="parsedTags" :linkable="false" />
        <span v-if="combinedErrors.tags" class="field-error">{{ combinedErrors.tags }}</span>
      </div>

      <div class="form-field span-2">
        <div class="checkbox-row">
          <PrimeCheckbox v-model="isPublished" binary input-id="article-published" />
          <label for="article-published">
            <strong>Publish now</strong><br />
            <span class="field-hint">
              Leave unchecked to keep this story as a private draft that only you can read.
            </span>
          </label>
        </div>
      </div>
    </div>

    <p class="editor-status" role="status" aria-live="polite">{{ statusText }}</p>

    <div class="form-actions">
      <PrimeButton type="submit" :label="submitLabel" :loading="loading" />
      <PrimeButton type="button" label="Cancel" class="btn-ghost" :disabled="loading" @click="emit('cancel')" />
    </div>
  </form>
</template>
