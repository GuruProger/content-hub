// @vitest-environment happy-dom
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import AvatarBadge from "./AvatarBadge.vue";
import EmptyState from "./EmptyState.vue";
import TagList from "./TagList.vue";

const PNG_BASE64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";

describe("AvatarBadge", () => {
  it("renders an image when an avatar is present", () => {
    const wrapper = mount(AvatarBadge, {
      props: { username: "jane", avatar: PNG_BASE64, size: 56 },
    });
    expect(wrapper.attributes("aria-label")).toBe("Avatar of jane");
    expect(wrapper.find("img").attributes("src")).toBe(`data:image/png;base64,${PNG_BASE64}`);
    expect(wrapper.attributes("style")).toContain("--avatar-size: 56px");
  });

  it("falls back to initials without an avatar", () => {
    const wrapper = mount(AvatarBadge, { props: { username: "Ada Lovelace" } });
    expect(wrapper.find("img").exists()).toBe(false);
    expect(wrapper.text()).toBe("AL");
    expect(wrapper.attributes("aria-label")).toBe("Avatar of Ada Lovelace");
  });

  it("omits the aria label when no username is provided", () => {
    const wrapper = mount(AvatarBadge);
    expect(wrapper.attributes("aria-label")).toBeUndefined();
    expect(wrapper.find("span").text()).toBe("?");
  });
});

describe("EmptyState", () => {
  it("renders title, optional text and slot content", () => {
    const wrapper = mount(EmptyState, {
      props: { title: "Nothing here", text: "Come back later." },
      slots: { default: '<a href="/">Home</a>' },
    });
    expect(wrapper.find("h2").text()).toBe("Nothing here");
    expect(wrapper.find("p").text()).toBe("Come back later.");
    expect(wrapper.find("a").attributes("href")).toBe("/");
  });

  it("omits the text paragraph when not provided", () => {
    const wrapper = mount(EmptyState, { props: { title: "Empty" } });
    expect(wrapper.find("p").exists()).toBe(false);
  });
});

describe("TagList", () => {
  const stubs = {
    NuxtLink: {
      props: ["to"],
      template: '<a :data-to="JSON.stringify(to)"><slot /></a>',
    },
  };

  it("renders nothing when there are no tags", () => {
    const wrapper = mount(TagList, { props: { names: [] }, global: { stubs } });
    expect(wrapper.find("ul").exists()).toBe(false);
  });

  it("renders linked tags with the active marker", () => {
    const wrapper = mount(TagList, {
      props: { names: ["vue", "nuxt"], active: "nuxt" },
      global: { stubs },
    });
    const links = wrapper.findAll("a.tag-link");
    expect(links).toHaveLength(2);
    const [first, second] = links;
    expect(first?.text()).toBe("vue");
    expect(first?.classes()).not.toContain("is-active");
    expect(second?.classes()).toContain("is-active");
    expect(second?.attributes("data-to")).toContain('"tag":"nuxt"');
  });

  it("renders plain spans when links are disabled", () => {
    const wrapper = mount(TagList, {
      props: { names: ["vue"], linkable: false },
      global: { stubs },
    });
    expect(wrapper.find("a").exists()).toBe(false);
    expect(wrapper.find("span.tag-link").text()).toBe("vue");
  });
});
