<script setup lang="ts">
import type { Article } from "~/types/api";
import type { ArticleFormPayload } from "~/components/ArticleForm.vue";
import { errorMessage, isApiError } from "~/utils/api-error";

definePageMeta({ middleware: "auth" });
useHead({ title: "Write a story — Content Hub" });

const api = useApi();
const auth = useAuth();

const loading = ref(false);
const formError = ref("");
const fieldErrors = ref<Record<string, string>>({});

async function submit(payload: ArticleFormPayload) {
  if (!auth.user.value) return;
  loading.value = true;
  formError.value = "";
  fieldErrors.value = {};
  try {
    const created = await api.post<Article>("/api/v1/articles/", {
      title: payload.title,
      content: payload.content,
      user_id: auth.user.value.id,
      is_published: payload.is_published,
      tags: payload.tags,
    });
    await navigateTo(`/articles/${created.id}`);
  } catch (error) {
    if (isApiError(error)) {
      fieldErrors.value = error.fields || {};
      formError.value = error.message;
    } else {
      formError.value = errorMessage(error);
    }
  } finally {
    loading.value = false;
  }
}

function cancel() {
  navigateTo("/");
}
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="editor-shell">
      <div class="page-head">
        <p class="kicker">Newsroom</p>
        <h1>Write a story</h1>
        <p>File a new essay or note. You can keep it private as a draft and publish later.</p>
      </div>
      <ArticleForm
        submit-label="Save article"
        :loading="loading"
        :form-error="formError"
        :field-errors="fieldErrors"
        @submit="submit"
        @cancel="cancel"
      />
    </div>
  </main>
</template>
