<script setup lang="ts">
import { ref } from "vue";

withDefaults(
  defineProps<{
    modelValue: string;
    id: string;
    autocomplete?: string;
    placeholder?: string;
    invalid?: boolean;
  }>(),
  {
    autocomplete: undefined,
    placeholder: "",
    invalid: false,
  },
);

const emit = defineEmits<{ "update:modelValue": [value: string] }>();

const visible = ref(false);

function toggleVisibility() {
  visible.value = !visible.value;
}

function onUpdate(value: string | undefined) {
  emit("update:modelValue", value ?? "");
}
</script>

<template>
  <div class="password-input">
    <PrimeInputText
      :id="id"
      :model-value="modelValue"
      :type="visible ? 'text' : 'password'"
      :autocomplete="autocomplete"
      :placeholder="placeholder"
      :invalid="invalid"
      @update:model-value="onUpdate"
    />
    <button
      type="button"
      class="password-toggle"
      :aria-label="visible ? 'Hide password' : 'Show password'"
      :aria-pressed="visible"
      :aria-controls="id"
      @click="toggleVisibility"
    >
      {{ visible ? "Hide" : "Show" }}
    </button>
  </div>
</template>
