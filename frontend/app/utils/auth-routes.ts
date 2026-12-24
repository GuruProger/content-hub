function normalizePath(path: string): string {
  const pathname = (path.split(/[?#]/, 1)[0] || "/").trim();
  const trimmed = pathname.replace(/\/+$/, "");
  return trimmed || "/";
}

/** Routes that require an authenticated session (see page middleware). */
export function isAuthProtectedPath(path: string): boolean {
  const pathname = normalizePath(path);
  if (pathname === "/saved" || pathname === "/articles/new") return true;
  return /^\/articles\/[^/]+\/edit$/.test(pathname);
}

/**
 * Where to send the user before logging out, if staying on the current page
 * would leave a protected view rendered or bypass an unsaved-draft guard.
 */
export function logoutRedirectTarget(path: string): string | null {
  const pathname = normalizePath(path);
  if (isAuthProtectedPath(pathname)) return "/";
  if (pathname.startsWith("/users/")) return "/";
  return null;
}
