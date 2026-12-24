import { onBeforeUnmount, onMounted, ref, type Ref } from "vue";
import { onBeforeRouteLeave } from "vue-router";

export function useUnsavedChanges(
  dirty: Ref<boolean>,
  options: {
    onDiscard?: () => void;
    message?: string;
  } = {},
) {
  const allowLeave = ref(false);
  const defaultMessage =
    options.message ?? "You have unsaved changes. Leave and discard your local draft?";

  function armLeave(): void {
    allowLeave.value = true;
  }

  function confirmLeave(message: string = defaultMessage): boolean {
    if (!dirty.value || allowLeave.value) return true;
    if (!import.meta.client) return false;
    if (!window.confirm(message)) return false;
    options.onDiscard?.();
    allowLeave.value = true;
    return true;
  }

  function handleBeforeUnload(event: BeforeUnloadEvent): void {
    if (!dirty.value || allowLeave.value) return;
    event.preventDefault();
    // Chromium requires returnValue to be set to show the native prompt.
    event.returnValue = "";
  }

  onMounted(() => {
    if (import.meta.client) window.addEventListener("beforeunload", handleBeforeUnload);
  });

  onBeforeUnmount(() => {
    if (import.meta.client) window.removeEventListener("beforeunload", handleBeforeUnload);
  });

  onBeforeRouteLeave(() => {
    if (!dirty.value || allowLeave.value) return true;
    if (!import.meta.client) return false;
    if (!window.confirm(defaultMessage)) return false;
    options.onDiscard?.();
    return true;
  });

  return { allowLeave, armLeave, confirmLeave };
}
