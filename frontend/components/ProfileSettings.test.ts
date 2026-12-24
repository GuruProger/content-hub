// @vitest-environment happy-dom
import { mount } from "@vue/test-utils";
import { defineComponent, h, nextTick, type PropType } from "vue";
import { describe, expect, it, vi } from "vitest";
import type { UserPublic } from "~/types/api";

const mocks = vi.hoisted(() => {
  const user = {
    value: {
      id: 7,
      username: "jane",
      email: "jane@example.com",
      is_admin: false,
      logged_in_at: 1,
    },
  };
  return {
    auth: {
      user,
      isAuthenticated: { value: true },
      fetchMe: vi.fn(async () => user.value),
      clearSession: vi.fn(),
      logout: vi.fn(),
    },
    api: {
      patch: vi.fn(),
      get: vi.fn(),
      post: vi.fn(),
      put: vi.fn(),
      del: vi.fn(),
    },
  };
});

vi.mock("~/composables/useAuth", () => ({ useAuth: () => mocks.auth }));
vi.mock("~/composables/useApi", () => ({ useApi: () => mocks.api }));

import ProfileSettings from "./ProfileSettings.vue";

const InputStub = defineComponent({
  name: "PrimeInputText",
  inheritAttrs: false,
  props: { modelValue: { type: String, default: "" } },
  emits: ["update:modelValue"],
  setup(props, { attrs, emit }) {
    return () =>
      h("input", {
        ...attrs,
        value: props.modelValue,
        onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLInputElement).value),
      });
  },
});

const TextareaStub = defineComponent({
  name: "PrimeTextarea",
  inheritAttrs: false,
  props: { modelValue: { type: String, default: "" } },
  emits: ["update:modelValue"],
  setup(props, { attrs, emit }) {
    return () =>
      h("textarea", {
        ...attrs,
        value: props.modelValue,
        onInput: (event: Event) =>
          emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
      });
  },
});

const PasswordStub = defineComponent({
  name: "PrimePassword",
  inheritAttrs: false,
  props: { modelValue: { type: String, default: "" }, inputId: String },
  emits: ["update:modelValue"],
  setup(props, { attrs, emit }) {
    return () =>
      h("input", {
        ...attrs,
        id: props.inputId,
        type: "password",
        value: props.modelValue,
        onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLInputElement).value),
      });
  },
});

const ButtonStub = defineComponent({
  name: "PrimeButton",
  inheritAttrs: false,
  props: { label: String, type: { type: String, default: "button" } },
  setup(props, { attrs, slots }) {
    return () => h("button", { ...attrs, type: props.type }, slots.default?.() ?? props.label);
  },
});

const DialogStub = defineComponent({
  name: "PrimeDialog",
  props: { visible: Boolean },
  setup(_, { slots }) {
    return () => h("div", slots.default?.());
  },
});

const AvatarStub = defineComponent({
  name: "AvatarBadge",
  props: { username: String, avatar: String, size: { type: Number, default: 40 } },
  setup() {
    return () => h("span", { class: "avatar-stub" });
  },
});

const stubs = {
  PrimeInputText: InputStub,
  PrimeTextarea: TextareaStub,
  PrimePassword: PasswordStub,
  PrimeButton: ButtonStub,
  PrimeDialog: DialogStub,
  AvatarBadge: AvatarStub,
};

function makeProfile(overrides: Partial<UserPublic> = {}): UserPublic {
  return {
    id: 7,
    username: "jane",
    bio: "Original bio",
    created_at: "2026-01-01T00:00:00Z",
    rating: 0,
    avatar: null,
    ...overrides,
  };
}

function fieldValue(wrapper: ReturnType<typeof mount>, selector: string): string {
  const element = wrapper.find(selector).element as HTMLInputElement | HTMLTextAreaElement;
  return element.value;
}

describe("ProfileSettings", () => {
  it("preserves unsaved username and bio edits when the profile reloads after email save", async () => {
    const profile = makeProfile();
    const wrapper = mount(ProfileSettings, {
      props: { profile },
      global: { stubs },
    });

    await wrapper.find("#settings-username").setValue("jane-local");
    await wrapper.find("#settings-bio").setValue("Local bio in progress");
    await nextTick();

    await wrapper.setProps({ profile: makeProfile({ avatar: "data:image/png;base64,AAAA" }) });
    await nextTick();

    expect(fieldValue(wrapper, "#settings-username")).toBe("jane-local");
    expect(fieldValue(wrapper, "#settings-bio")).toBe("Local bio in progress");
    wrapper.unmount();
  });

  it("syncs local fields when the form is clean", async () => {
    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });

    await wrapper.setProps({ profile: makeProfile({ username: "jane-renamed", bio: "New bio" }) });
    await nextTick();

    expect(fieldValue(wrapper, "#settings-username")).toBe("jane-renamed");
    expect(fieldValue(wrapper, "#settings-bio")).toBe("New bio");
    wrapper.unmount();
  });

  it("resets local fields when the profile id changes even if dirty", async () => {
    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });

    await wrapper.find("#settings-username").setValue("dirty-name");
    await nextTick();

    await wrapper.setProps({
      profile: makeProfile({ id: 8, username: "other", bio: "Other bio" }),
    });
    await nextTick();

    expect(fieldValue(wrapper, "#settings-username")).toBe("other");
    expect(fieldValue(wrapper, "#settings-bio")).toBe("Other bio");
    wrapper.unmount();
  });
});
