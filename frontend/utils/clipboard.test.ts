// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";
import { copyTextToClipboard, legacyCopyText } from "./clipboard";

const originalExecCommand = Object.getOwnPropertyDescriptor(document, "execCommand");

function setExecCommand(impl: (() => boolean) | undefined) {
  if (impl === undefined) {
    delete (document as { execCommand?: unknown }).execCommand;
    return;
  }
  Object.defineProperty(document, "execCommand", {
    value: vi.fn(impl),
    configurable: true,
    writable: true,
  });
}

afterEach(() => {
  document.body.innerHTML = "";
  if (originalExecCommand) {
    Object.defineProperty(document, "execCommand", originalExecCommand);
  } else {
    delete (document as { execCommand?: unknown }).execCommand;
  }
  vi.restoreAllMocks();
});

describe("copyTextToClipboard", () => {
  it("uses the async Clipboard API when available", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    const nav = { clipboard: { writeText } } as unknown as Pick<Navigator, "clipboard">;
    await expect(copyTextToClipboard("https://example.test/a", { navigator: nav, document })).resolves.toBe(true);
    expect(writeText).toHaveBeenCalledWith("https://example.test/a");
  });

  it("falls back to execCommand when the Clipboard API rejects", async () => {
    const writeText = vi.fn().mockRejectedValue(new Error("Permission denied"));
    const nav = { clipboard: { writeText } } as unknown as Pick<Navigator, "clipboard">;
    setExecCommand(() => true);

    await expect(copyTextToClipboard("https://example.test/a", { navigator: nav, document })).resolves.toBe(true);
    expect(document.execCommand).toHaveBeenCalledWith("copy");
  });

  it("reports failure when neither clipboard path succeeds", async () => {
    setExecCommand(() => false);
    await expect(copyTextToClipboard("text", { navigator: null, document })).resolves.toBe(false);
    await expect(copyTextToClipboard("text", { navigator: null, document: null })).resolves.toBe(false);
  });
});

describe("legacyCopyText", () => {
  it("selects a temporary textarea, copies and restores focus", () => {
    const input = document.createElement("input");
    input.value = "keep me";
    document.body.appendChild(input);
    input.focus();
    expect(document.activeElement).toBe(input);

    setExecCommand(() => true);
    expect(legacyCopyText("https://example.test/story", document)).toBe(true);

    expect(document.execCommand).toHaveBeenCalledWith("copy");
    expect(document.querySelectorAll("textarea")).toHaveLength(0);
    expect(document.activeElement).toBe(input);
  });

  it("returns false when execCommand fails", () => {
    setExecCommand(() => false);
    expect(legacyCopyText("text", document)).toBe(false);
    expect(document.querySelectorAll("textarea")).toHaveLength(0);
  });
});
