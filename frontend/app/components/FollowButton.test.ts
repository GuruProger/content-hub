// @vitest-environment happy-dom
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "~/utils/api-error";
import FollowButton from "./FollowButton.vue";

const mocks = vi.hoisted(() => ({
  api: {
    post: vi.fn(),
    del: vi.fn(),
  },
  auth: {
    isAuthenticated: { value: true },
  },
  route: { fullPath: "/writers?page=2" },
}));

beforeEach(() => {
  mocks.api.post.mockReset();
  mocks.api.del.mockReset();
  mocks.auth.isAuthenticated.value = true;
  vi.stubGlobal("useApi", () => mocks.api);
  vi.stubGlobal("useAuth", () => mocks.auth);
  vi.stubGlobal("useRoute", () => mocks.route);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("FollowButton", () => {
  it("redirects unauthenticated users to login", async () => {
    mocks.auth.isAuthenticated.value = false;
    const navigateTo = vi.fn();
    vi.stubGlobal("navigateTo", navigateTo);
    const wrapper = mount(FollowButton, {
      props: { userId: 9, username: "jane", isFollowing: false },
    });

    await wrapper.find("button").trigger("click");
    await flushPromises();

    expect(navigateTo).toHaveBeenCalledWith({
      path: "/login",
      query: { redirect: "/writers?page=2" },
    });
    expect(mocks.api.post).not.toHaveBeenCalled();
  });

  it("follows a writer and emits the updated counts", async () => {
    mocks.api.post.mockResolvedValue(undefined);
    const wrapper = mount(FollowButton, {
      props: { userId: 9, username: "jane", isFollowing: false, followersCount: 3 },
    });
    const button = wrapper.find("button");
    expect(button.text()).toBe("Follow");
    expect(button.attributes("aria-label")).toBe("Follow jane");

    await button.trigger("click");
    await flushPromises();

    expect(mocks.api.post).toHaveBeenCalledWith("/api/v1/follows/9");
    expect(button.text()).toBe("Following");
    expect(button.attributes("aria-pressed")).toBe("true");
    expect(wrapper.emitted("updated")).toEqual([[{ isFollowing: true, followersCount: 4 }]]);
  });

  it("unfollows a writer and accepts a missing follow as success", async () => {
    mocks.api.del.mockRejectedValue(new ApiError(404, "Follow not found"));
    const wrapper = mount(FollowButton, {
      props: { userId: 9, username: "jane", isFollowing: true, followersCount: 4 },
    });

    await wrapper.find("button").trigger("click");
    await flushPromises();

    expect(mocks.api.del).toHaveBeenCalledWith("/api/v1/follows/9");
    expect(wrapper.find("button").text()).toBe("Follow");
    expect(wrapper.emitted("updated")).toEqual([[{ isFollowing: false, followersCount: 3 }]]);
  });

  it("shows an error and keeps state when unfollow fails", async () => {
    mocks.api.del.mockRejectedValue(new ApiError(500, "Server error"));
    const wrapper = mount(FollowButton, {
      props: { userId: 9, username: "jane", isFollowing: true, followersCount: 4 },
    });

    await wrapper.find("button").trigger("click");
    await flushPromises();

    expect(wrapper.find("[role=alert]").text()).toBe("Server error");
    expect(wrapper.find("button").text()).toBe("Following");
    expect(wrapper.emitted("updated")).toBeUndefined();
  });

  it("syncs props and renders compact follower counts", async () => {
    const wrapper = mount(FollowButton, {
      props: { userId: 9, username: "jane", compact: true, followersCount: 2 },
    });
    expect(wrapper.find(".follow-count").text()).toBe("2");

    await wrapper.setProps({ followersCount: 5, isFollowing: true });
    expect(wrapper.find(".follow-count").text()).toBe("5");
    expect(wrapper.find("button").classes()).toContain("is-following");
  });
});
