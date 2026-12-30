import { describe, expect, it } from "vitest";
import {
  adminStatusLabel,
  adminUsersCountLabel,
  buildAdminUsersQuery,
  canModerateStatus,
  normalizeAdminQuery,
  normalizeAdminStatus,
} from "./admin";

describe("admin utils", () => {
  it("normalizes query and status filters", () => {
    expect(normalizeAdminQuery("  jane  ")).toBe("jane");
    expect(normalizeAdminQuery(null)).toBe("");
    expect(normalizeAdminQuery("x".repeat(250))).toHaveLength(200);
    expect(normalizeAdminStatus("banned")).toBe("banned");
    expect(normalizeAdminStatus("unknown")).toBe("");
    expect(normalizeAdminStatus(undefined)).toBe("");
  });

  it("builds API queries with limit and offset", () => {
    expect(buildAdminUsersQuery({ limit: 20, page: 3, q: " jane ", status: "active" })).toEqual({
      limit: 20,
      offset: 40,
      q: "jane",
      status: "active",
    });
    expect(buildAdminUsersQuery({ limit: 10, page: 1 })).toEqual({ limit: 10, offset: 0 });
    expect(buildAdminUsersQuery({ limit: 10, page: 0, q: "   ", status: "" })).toEqual({
      limit: 10,
      offset: 0,
    });
  });

  it("labels statuses and limits moderation actions", () => {
    expect(adminStatusLabel("active")).toBe("Active");
    expect(adminStatusLabel("banned")).toBe("Banned");
    expect(adminStatusLabel("deleted")).toBe("Deleted");
    expect(canModerateStatus("active")).toBe(true);
    expect(canModerateStatus("banned")).toBe(true);
    expect(canModerateStatus("deleted")).toBe(false);
    expect(adminUsersCountLabel(1)).toBe("1 account");
    expect(adminUsersCountLabel(5)).toBe("5 accounts");
  });
});
