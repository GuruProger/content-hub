import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useNotifications } from "./useNotifications";

const api = {
  get: vi.fn(),
};

const auth = {
  isAuthenticated: { value: true },
};

beforeEach(() => {
  (globalThis as { __resetNuxtState?: () => void }).__resetNuxtState?.();
  api.get.mockReset();
  auth.isAuthenticated.value = true;
  vi.stubGlobal("useApi", () => api);
  vi.stubGlobal("useAuth", () => auth);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useNotifications", () => {
  it("clears the badge without requesting when unauthenticated", async () => {
    auth.isAuthenticated.value = false;
    const notifications = useNotifications();
    notifications.setUnread(7);

    await expect(notifications.refreshUnread()).resolves.toBe(0);
    expect(notifications.unread.value).toBe(0);
    expect(api.get).not.toHaveBeenCalled();
  });

  it("loads the unread count from the api", async () => {
    api.get.mockResolvedValue({ count: 12 });
    const notifications = useNotifications();

    await expect(notifications.refreshUnread()).resolves.toBe(12);
    expect(api.get).toHaveBeenCalledWith("/api/v1/notifications/unread-count");
    expect(notifications.unread.value).toBe(12);
  });

  it("keeps the last known badge when a refresh fails", async () => {
    api.get.mockRejectedValue(new Error("offline"));
    const notifications = useNotifications();
    notifications.setUnread(4);

    await expect(notifications.refreshUnread()).resolves.toBe(4);
    expect(notifications.unread.value).toBe(4);
  });

  it("normalizes counts and clamps decrements at zero", () => {
    api.get.mockResolvedValue({ count: -3 });
    const notifications = useNotifications();

    notifications.setUnread(Number.NaN);
    expect(notifications.unread.value).toBe(0);
    notifications.setUnread(-5);
    expect(notifications.unread.value).toBe(0);
    notifications.setUnread(2.9);
    expect(notifications.unread.value).toBe(2);

    notifications.decrementUnread();
    expect(notifications.unread.value).toBe(1);
    notifications.decrementUnread();
    notifications.decrementUnread();
    expect(notifications.unread.value).toBe(0);

    notifications.setUnread(5);
    notifications.clearUnread();
    expect(notifications.unread.value).toBe(0);
  });
});
