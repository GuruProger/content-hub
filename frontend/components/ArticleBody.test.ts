// @vitest-environment happy-dom
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { buildTableOfContents } from "~/utils/article";
import ArticleBody from "./ArticleBody.vue";

describe("ArticleBody", () => {
  it("renders heading ids matching the table of contents and avoids static collisions", () => {
    const content = [
      "## Comments",
      "",
      "Intro text.",
      "",
      "## Foo",
      "",
      "## Foo-2",
      "",
      "## Foo",
      "",
      "## Related title",
    ].join("\n");

    const wrapper = mount(ArticleBody, { props: { content } });
    const ids = wrapper.findAll("h2").map((heading) => heading.attributes("id"));
    const toc = buildTableOfContents(content);

    expect(ids).toEqual(toc.map((entry) => entry.id));
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toContain("article-heading-comments");
    expect(ids).not.toContain("comments");
    expect(ids).not.toContain("comments-title");
    expect(ids).not.toContain("related-title");
  });
});
