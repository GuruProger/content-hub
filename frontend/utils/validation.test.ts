import { describe, expect, it } from "vitest";
import {
  validateBio,
  validateComment,
  validateEmail,
  validatePassword,
  validateUsername,
} from "./validation";

describe("validateUsername", () => {
  it("accepts valid usernames and normalises whitespace", () => {
    expect(validateUsername("  Jane_Doe-1.0  ")).toBeNull();
    expect(validateUsername("ab")).toBeNull();
    expect(validateUsername("a".repeat(50))).toBeNull();
  });

  it("rejects blank, invalid characters, lengths and reserved names", () => {
    expect(validateUsername("   ")).toBe("Username is required.");
    expect(validateUsername("a")).toContain("2–50");
    expect(validateUsername("a".repeat(51))).toContain("2–50");
    expect(validateUsername("bad name")).toContain("2–50");
    expect(validateUsername("dev")).toBe("This username is reserved.");
    expect(validateUsername("DEV")).toBe("This username is reserved.");
    expect(validateUsername("deleted_123")).toBe("This username is reserved.");
  });
});

describe("validateEmail", () => {
  it("accepts valid emails", () => {
    expect(validateEmail("person@example.com")).toBeNull();
    expect(validateEmail("  person@example.com  ")).toBeNull();
  });

  it("rejects blank, malformed and long emails", () => {
    expect(validateEmail("")).toBe("Email is required.");
    expect(validateEmail("not-an-email")).toContain("valid email");
    expect(validateEmail(`${"a".repeat(45)}@example.com`)).toContain("50");
  });
});

describe("validatePassword", () => {
  it("accepts 8–30 characters and up to 72 UTF-8 bytes", () => {
    expect(validatePassword("12345678")).toBeNull();
    expect(validatePassword("a".repeat(30))).toBeNull();
    expect(validatePassword("a".repeat(31))).toContain("8–30");
  });

  it("enforces the UTF-8 byte limit", () => {
    // 30 two-byte characters = 60 bytes (valid); 25 three-byte characters = 75 bytes.
    expect(validatePassword("é".repeat(30))).toBeNull();
    expect(validatePassword("€".repeat(25))).toContain("72 bytes");
  });

  it("supports a custom required message", () => {
    expect(validatePassword("", { requiredMessage: "New password is required." })).toBe(
      "New password is required.",
    );
    expect(validatePassword("")).toBe("Password is required.");
  });
});

describe("validateBio", () => {
  it("limits bios to 1000 characters", () => {
    expect(validateBio("a".repeat(1000))).toBeNull();
    expect(validateBio("a".repeat(1001))).toContain("1000");
  });
});

describe("validateComment", () => {
  it("accepts normal comments", () => {
    expect(validateComment("Hello there")).toBeNull();
    expect(validateComment("a".repeat(10000))).toBeNull();
  });

  it("rejects blank, long and NUL-containing comments", () => {
    expect(validateComment("   ")).toBe("Comment text cannot be blank.");
    expect(validateComment("   ", { blankMessage: "Write something before posting." })).toBe(
      "Write something before posting.",
    );
    expect(validateComment("a".repeat(10001))).toContain("10000");
    expect(validateComment("bad\u0000text")).toContain("invalid character");
  });
});
