/**
 * Shared client-side form validation helpers.
 *
 * Rules mirror the backend contracts documented in `backend/docs/api-endpoints.md`
 * so forms fail fast with consistent messages before hitting the API.
 */

export function validateUsername(value: string): string | null {
  const name = value.trim();
  if (!name) return "Username is required.";
  if (!/^[A-Za-z0-9_.-]+$/.test(name) || name.length < 2 || name.length > 50) {
    return "Use 2–50 characters: letters, digits, dot, dash or underscore.";
  }
  if (name.toLowerCase() === "dev" || name.toLowerCase().startsWith("deleted_")) {
    return "This username is reserved.";
  }
  return null;
}

export function validateEmail(value: string): string | null {
  const mail = value.trim();
  if (!mail) return "Email is required.";
  if (mail.length > 50 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail)) {
    return "Enter a valid email address (max 50 characters).";
  }
  return null;
}

export function validatePassword(
  value: string,
  options: { requiredMessage?: string } = {},
): string | null {
  if (!value) return options.requiredMessage || "Password is required.";
  if (value.length < 8 || value.length > 30) {
    return "Password must be 8–30 characters.";
  }
  if (new TextEncoder().encode(value).length > 72) {
    return "Password must be at most 72 bytes in UTF-8.";
  }
  return null;
}

export function validateBio(value: string): string | null {
  return value.length > 1000 ? "Bio must be at most 1000 characters." : null;
}

export function validateComment(
  value: string,
  options: { blankMessage?: string } = {},
): string | null {
  if (!value.trim()) {
    return options.blankMessage || "Comment text cannot be blank.";
  }
  if (value.length > 10000) {
    return "Comment must be at most 10000 characters.";
  }
  if (value.includes("\u0000")) {
    return "Comment contains an invalid character.";
  }
  return null;
}
