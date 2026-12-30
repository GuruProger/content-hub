import type { AdminUserStatus } from "~/types/api";

export const ADMIN_STATUS_OPTIONS: ReadonlyArray<{ value: AdminUserStatus | ""; label: string }> = [
  { value: "", label: "All statuses" },
  { value: "active", label: "Active" },
  { value: "banned", label: "Banned" },
  { value: "deleted", label: "Deleted" },
];

export function normalizeAdminQuery(value: unknown): string {
  return typeof value === "string" ? value.trim().slice(0, 200) : "";
}

export function normalizeAdminStatus(value: unknown): AdminUserStatus | "" {
  return value === "active" || value === "banned" || value === "deleted" ? value : "";
}

export function buildAdminUsersQuery(input: {
  limit: number;
  page: number;
  q?: string;
  status?: AdminUserStatus | "";
}): Record<string, string | number> {
  const query: Record<string, string | number> = {
    limit: input.limit,
    offset: Math.max(0, (input.page - 1) * input.limit),
  };
  const q = normalizeAdminQuery(input.q);
  if (q) query.q = q;
  const status = normalizeAdminStatus(input.status);
  if (status) query.status = status;
  return query;
}

export function adminStatusLabel(status: AdminUserStatus | string): string {
  if (status === "active") return "Active";
  if (status === "banned") return "Banned";
  if (status === "deleted") return "Deleted";
  return status;
}

export function canModerateStatus(status: AdminUserStatus | string): boolean {
  return status === "active" || status === "banned";
}

export function adminUsersCountLabel(total: number): string {
  return `${total} ${total === 1 ? "account" : "accounts"}`;
}
