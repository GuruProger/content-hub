/** Whether the user asked the platform to reduce non-essential motion. */
export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

/** Scroll behavior for "back to top" links respecting reduced motion. */
export function scrollToTopBehavior(): ScrollBehavior {
  return prefersReducedMotion() ? "auto" : "smooth";
}
