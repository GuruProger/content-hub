<script setup lang="ts">
import { computed } from "vue";
import { buildTableOfContents, parseArticleContent } from "~/utils/article";

const props = defineProps<{
  content: string;
}>();

const blocks = computed(() => parseArticleContent(props.content));
const headingIds = computed(() => {
  const ids = new Map<number, string>();
  for (const entry of buildTableOfContents(props.content, blocks.value)) {
    ids.set(entry.blockIndex, entry.id);
  }
  return ids;
});
</script>

<template>
  <div class="prose">
    <template v-for="(block, index) in blocks" :key="index">
      <h2 v-if="block.type === 'heading'" :id="headingIds.get(index)">{{ block.text }}</h2>
      <blockquote v-else-if="block.type === 'quote'">{{ block.text }}</blockquote>
      <div v-else-if="block.type === 'code'" class="code-block">
        <div class="code-head">
          <b>{{ block.lang || "code" }}</b>
          <span>Listing</span>
        </div>
        <pre><code>{{ block.text }}</code></pre>
      </div>
      <p v-else>{{ block.text }}</p>
    </template>
  </div>
</template>
