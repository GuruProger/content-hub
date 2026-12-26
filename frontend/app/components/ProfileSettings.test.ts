// @vitest-environment happy-dom
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, h, nextTick } from "vue";
import ProfileSettings from "./ProfileSettings.vue";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthSession, UserPublic } from "~/types/api";
import { ApiError } from "~/utils/api-error";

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
        onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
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

const SESSION_CURRENT: AuthSession = {
  id: 11,
  user_agent: "Chrome on Linux",
  created_at: "2026-12-27T10:00:00",
  last_used_at: "2026-12-27T10:05:00",
  expires_at: "2027-01-03T10:00:00",
  is_current: true,
};

const SESSION_OTHER: AuthSession = {
  id: 12,
  user_agent: null,
  created_at: "2026-12-26T08:00:00",
  last_used_at: "2026-12-26T09:00:00",
  expires_at: "2027-01-02T08:00:00",
  is_current: false,
};

beforeEach(() => {
  vi.unstubAllGlobals();
  mocks.api.get.mockReset();
  mocks.api.get.mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 });
  mocks.api.del.mockReset();
  mocks.auth.clearSession.mockReset();
});

describe("ProfileSettings active sessions", () => {
  it("loads sessions and revokes another device without touching the local session", async () => {
    const navigateTo = vi.fn();
    vi.stubGlobal("navigateTo", navigateTo);
    mocks.api.get.mockResolvedValue({
      items: [SESSION_CURRENT, SESSION_OTHER],
      total: 2,
      limit: 50,
      offset: 0,
    });
    mocks.api.del.mockResolvedValue(undefined);

    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });
    await flushPromises();

    expect(mocks.api.get).toHaveBeenCalledWith("/jwt/sessions/", { query: { limit: 50 } });
    expect(wrapper.findAll(".session-row")).toHaveLength(2);
    expect(wrapper.text()).toContain("Chrome on Linux");
    expect(wrapper.text()).toContain("Unknown device");
    expect(wrapper.text()).toContain("This device");

    const revokeButton = wrapper.findAll("button").find((button) => button.text() === "Revoke session");
    expect(revokeButton).toBeTruthy();
    await revokeButton!.trigger("click");
    await flushPromises();

    expect(mocks.api.del).toHaveBeenCalledWith("/jwt/sessions/12");
    expect(wrapper.findAll(".session-row")).toHaveLength(1);
    expect(wrapper.text()).toContain("Chrome on Linux");
    expect(mocks.auth.clearSession).not.toHaveBeenCalled();
    expect(navigateTo).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("clears the local session and redirects when revoking the current device", async () => {
    const navigateTo = vi.fn();
    vi.stubGlobal("navigateTo", navigateTo);
    mocks.api.get.mockResolvedValue({
      items: [SESSION_CURRENT],
      total: 1,
      limit: 50,
      offset: 0,
    });
    mocks.api.del.mockResolvedValue(undefined);

    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });
    await flushPromises();

    const button = wrapper.findAll("button").find((item) => item.text() === "Sign out this device");
    expect(button).toBeTruthy();
    await button!.trigger("click");
    await flushPromises();

    expect(mocks.api.del).toHaveBeenCalledWith("/jwt/sessions/11");
    expect(mocks.auth.clearSession).toHaveBeenCalledTimes(1);
    expect(navigateTo).toHaveBeenCalledWith("/login");
    wrapper.unmount();
  });

  it("shows an error when sessions fail to load", async () => {
    mocks.api.get.mockRejectedValue(new Error("Network down"));
    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });
    await flushPromises();

    expect(wrapper.find('[role="alert"]').text()).toContain("Network down");
    expect(wrapper.text()).toContain("No active sessions.");
    wrapper.unmount();
  });

  it("drops a session that is already gone and keeps the row on other errors", async () => {
    mocks.api.get.mockResolvedValue({
      items: [SESSION_OTHER],
      total: 1,
      limit: 50,
      offset: 0,
    });
    mocks.api.del.mockRejectedValueOnce(new ApiError(404, "Session not found"));

    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Revoke session")!
      .trigger("click");
    await flushPromises();
    expect(wrapper.findAll(".session-row")).toHaveLength(0);
    expect(wrapper.text()).toContain("No active sessions.");
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("keeps the session row and shows the error when revoke fails", async () => {
    mocks.api.get.mockResolvedValue({
      items: [SESSION_OTHER],
      total: 1,
      limit: 50,
      offset: 0,
    });
    mocks.api.del.mockRejectedValue(new ApiError(500, "Server error"));

    const wrapper = mount(ProfileSettings, {
      props: { profile: makeProfile() },
      global: { stubs },
    });
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Revoke session")!
      .trigger("click");
    await flushPromises();
    expect(mocks.api.del).toHaveBeenCalledWith("/jwt/sessions/12");
    expect(wrapper.findAll(".session-row")).toHaveLength(1);
    expect(wrapper.find('[role="alert"]').text()).toContain("Server error");
    wrapper.unmount();
  });
});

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
