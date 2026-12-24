// @vitest-environment happy-dom
import { mount } from "@vue/test-utils";
import { defineComponent, h, ref, type Ref } from "vue";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { useArticleDraft, type UseArticleDraftReturn } from "./useArticleDraft";

function mountDraftHarness(initialUserId: number | null = 7) {
  let draft!: UseArticleDraftReturn;
  let userId!: Ref<number | null>;
  const Harness = defineComponent({
    setup() {
      userId = ref<number | null>(initialUserId);
      draft = useArticleDraft({ userId: () => userId.value, articleId: () => null });
      return () => h("div");
    },
  });
  const wrapper = mount(Harness);
  return { wrapper, draft, userId };
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  window.localStorage.clear();
});

describe("useArticleDraft", () => {
  it("keeps the primed storage key and removes the draft after auth user is cleared", () => {
    const { wrapper, draft, userId } = mountDraftHarness();
    const key = "content-hub:article-draft:7:new";

    draft.prime({ title: "", content: "", tags: [], is_published: false });
    draft.onChange({ title: "Local title", content: "Body", tags: ["draft"], is_published: false });
    draft.flush();
    expect(window.localStorage.getItem(key)).not.toBeNull();
    expect(draft.dirty.value).toBe(true);

    // Logout clears auth.user, so the reactive userId callback now returns null.
    userId.value = null;
    draft.discardLocalDraft();

    expect(window.localStorage.getItem(key)).toBeNull();
    expect(draft.dirty.value).toBe(false);
    expect(window.localStorage.length).toBe(0);
    wrapper.unmount();
  });

  it("removes the stored draft on commit even after the user was cleared", () => {
    const { wrapper, draft, userId } = mountDraftHarness(11);
    const key = "content-hub:article-draft:11:new";

    draft.prime({ title: "", content: "", tags: [], is_published: false });
    draft.onChange({ title: "Persisted", content: "Body", tags: [], is_published: false });
    draft.flush();
    expect(window.localStorage.getItem(key)).not.toBeNull();

    userId.value = null;
    draft.commitSuccess();

    expect(window.localStorage.getItem(key)).toBeNull();
    wrapper.unmount();
  });
});
