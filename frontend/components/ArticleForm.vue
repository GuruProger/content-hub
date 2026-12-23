<script setup lang="ts">
import { parseTags, validateTags } from "~/utils/format";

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
    submitLabel?: string;
    loading?: boolean;
    formError?: string;
    fieldErrors?: Record<string, string>;
  }>(),
  {
    initial: () => ({ title: "", content: "", tags: [], is_published: false }),
    submitLabel: "Save article",
    loading: false,
    formError: "",
    fieldErrors: () => ({}),
  },
);

const emit = defineEmits<{
  submit: [payload: ArticleFormPayload];
  cancel: [];
}>();

const title = ref(props.initial.title);
const content = ref(props.initial.content);
const tagsRaw = ref(props.initial.tags.join(", "));
const isPublished = ref(props.initial.is_published);
const localErrors = ref<Record<string, string>>({});

const parsedTags = computed(() => parseTags(tagsRaw.value));

const combinedErrors = computed(() => ({ ...props.fieldErrors, ...localErrors.value }));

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

      <div class="form-field span-2 editor-content">
        <label class="field-label" for="article-content">Content</label>
        <PrimeTextarea
          id="article-content"
          v-model="content"
          rows="18"
          placeholder="Write your story…&#10;&#10;Blank lines start new paragraphs. Use ## for a subheading, > for a pull quote, and ``` fences for code."
          :invalid="Boolean(combinedErrors.content)"
        />
        <span class="field-hint">
          Plain text with light markup: blank-line paragraphs, ## headings, &gt; pull quotes and
          ``` fenced code blocks.
        </span>
        <span v-if="combinedErrors.content" class="field-error">{{ combinedErrors.content }}</span>
      </div>

      <div class="form-field span-2">
        <label class="field-label" for="article-tags">Tags</label>
        <PrimeInputText
          id="article-tags"
          v-model="tagsRaw"
          placeholder="python, fastapi, architecture"
          :invalid="Boolean(combinedErrors.tags)"
        />
        <span class="field-hint">
          Comma-separated, stored lowercase. Up to 20 tags, each 1–50 characters.
        </span>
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

    <div class="form-actions">
      <PrimeButton type="submit" :label="submitLabel" :loading="loading" />
      <PrimeButton
        type="button"
        label="Cancel"
        class="btn-ghost"
        :disabled="loading"
        @click="emit('cancel')"
      />
    </div>
  </form>
</template>
