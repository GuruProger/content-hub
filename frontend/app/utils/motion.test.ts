import { afterEach, describe, expect, it, vi } from "vitest";
import { prefersReducedMotion, scrollToTopBehavior } from "./motion";

const originalMatchMedia = (window as { matchMedia?: unknown }).matchMedia;

afterEach(() => {
  if (originalMatchMedia === undefined) {
    delete (window as { matchMedia?: unknown }).matchMedia;
  } else {
    (window as { matchMedia?: unknown }).matchMedia = originalMatchMedia;
  }
});

describe("motion preferences", () => {
  it("defaults to smooth scrolling when matchMedia is unavailable", () => {
    delete (window as { matchMedia?: unknown }).matchMedia;
    expect(prefersReducedMotion()).toBe(false);
    expect(scrollToTopBehavior()).toBe("smooth");
  });

  it("uses instant scrolling when reduced motion is requested", () => {
    (window as { matchMedia?: unknown }).matchMedia = vi.fn((query: string) => ({
      matches: query === "(prefers-reduced-motion: reduce)",
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    expect(prefersReducedMotion()).toBe(true);
    expect(scrollToTopBehavior()).toBe("auto");
  });

  it("uses smooth scrolling when reduced motion is not requested", () => {
    (window as { matchMedia?: unknown }).matchMedia = vi.fn((query: string) => ({
      matches: false,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    expect(prefersReducedMotion()).toBe(false);
    expect(scrollToTopBehavior()).toBe("smooth");
  });
});
