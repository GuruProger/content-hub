// @vitest-environment happy-dom
import { mount } from "@vue/test-utils";
import { defineComponent, h, ref, type Ref } from "vue";
import { createMemoryHistory, createRouter, RouterView } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useUnsavedChanges } from "./useUnsavedChanges";

function setupRouter(dirty: Ref<boolean>, onDiscard: () => void) {
  const Harness = defineComponent({
    setup() {
      useUnsavedChanges(dirty, { onDiscard });
      return () => h("div", "editor");
    },
  });
  const Other = defineComponent({ setup: () => () => h("div", "other") });
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: Harness },
      { path: "/other", component: Other },
    ],
  });
  const Root = defineComponent({ setup: () => () => h(RouterView) });
  return { router, Root };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useUnsavedChanges", () => {
  it("blocks navigation when the confirm dialog is cancelled", async () => {
    const dirty = ref(true);
    const onDiscard = vi.fn();
    const { router, Root } = setupRouter(dirty, onDiscard);
    await router.push("/");
    await router.isReady();
    const wrapper = mount(Root, { global: { plugins: [router] } });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);

    const failure = await router.push("/other");

    expect(failure).toBeTruthy();
    expect(router.currentRoute.value.path).toBe("/");
    expect(confirmSpy).toHaveBeenCalledTimes(1);
    expect(onDiscard).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("discards the draft and navigates when confirmed", async () => {
    const dirty = ref(true);
    const onDiscard = vi.fn();
    const { router, Root } = setupRouter(dirty, onDiscard);
    await router.push("/");
    await router.isReady();
    const wrapper = mount(Root, { global: { plugins: [router] } });
    vi.spyOn(window, "confirm").mockReturnValue(true);

    await router.push("/other");

    expect(router.currentRoute.value.path).toBe("/other");
    expect(onDiscard).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  });

  it("skips the prompt when the form is clean", async () => {
    const dirty = ref(false);
    const onDiscard = vi.fn();
    const { router, Root } = setupRouter(dirty, onDiscard);
    await router.push("/");
    await router.isReady();
    const wrapper = mount(Root, { global: { plugins: [router] } });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);

    await router.push("/other");

    expect(router.currentRoute.value.path).toBe("/other");
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(onDiscard).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
