/**
 * Legacy clipboard copy for browsers without (or rejecting) the async
 * Clipboard API. Restores focus and the previous selection afterwards.
 */
export function legacyCopyText(text: string, doc: Document): boolean {
  const activeElement = (doc.activeElement as HTMLElement | null) ?? null;
  const selection = typeof doc.getSelection === "function" ? doc.getSelection() : null;
  const savedRanges: Range[] = [];
  if (selection) {
    for (let index = 0; index < selection.rangeCount; index += 1) {
      try {
        savedRanges.push(selection.getRangeAt(index).cloneRange());
      } catch {
        // Ignore ranges that cannot be cloned.
      }
    }
  }

  const textarea = doc.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.setAttribute("aria-hidden", "true");
  textarea.style.position = "fixed";
  textarea.style.top = "0";
  textarea.style.left = "-9999px";
  textarea.style.opacity = "0";
  doc.body.appendChild(textarea);

  let copied = false;
  try {
    textarea.focus({ preventScroll: true });
    textarea.select();
    if (typeof textarea.setSelectionRange === "function") {
      textarea.setSelectionRange(0, text.length);
    }
    copied = typeof doc.execCommand === "function" && doc.execCommand("copy") === true;
  } catch {
    copied = false;
  } finally {
    textarea.remove();
    if (activeElement && typeof activeElement.focus === "function") {
      try {
        activeElement.focus({ preventScroll: true });
      } catch {
        try {
          activeElement.focus();
        } catch {
          // Focus restoration is best-effort.
        }
      }
    }
    if (selection) {
      selection.removeAllRanges();
      for (const range of savedRanges) {
        try {
          selection.addRange(range);
        } catch {
          // Ignore ranges invalidated by DOM changes.
        }
      }
    }
  }
  return copied;
}

/**
 * Copy text using the async Clipboard API when available, falling back to a
 * hidden textarea + `execCommand("copy")` if the API is missing or rejects.
 */
export async function copyTextToClipboard(
  text: string,
  env: { navigator?: Pick<Navigator, "clipboard"> | null; document?: Document | null } = {},
): Promise<boolean> {
  const nav =
    env.navigator === undefined
      ? typeof navigator !== "undefined"
        ? navigator
        : null
      : env.navigator;
  const doc =
    env.document === undefined
      ? typeof document !== "undefined"
        ? document
        : null
      : env.document;

  if (nav?.clipboard?.writeText) {
    try {
      await nav.clipboard.writeText(text);
      return true;
    } catch {
      // Permission denied or insecure context: try the legacy path.
    }
  }
  if (!doc || !doc.body) return false;
  return legacyCopyText(text, doc);
}
