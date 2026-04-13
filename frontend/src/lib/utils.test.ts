import { describe, expect, it } from "vitest";

import {
  formatReference,
  getReferenceGroupPageNavigation,
  getReferenceGroupPages,
  getReferencePageNavigation,
  getReferencePages,
  limitReferences,
} from "./utils";

describe("formatReference", () => {
  it("formats single-page references", () => {
    expect(formatReference({ pages: [5], default_page: 5 })).toBe("第 5 页");
  });

  it("formats multi-page references", () => {
    expect(formatReference({ pages: [6, 5], default_page: 5 })).toBe("第 5-6 页");
  });
});

describe("limitReferences", () => {
  it("keeps only the first three references", () => {
    expect(limitReferences([1, 2, 3, 4, 5])).toEqual([1, 2, 3]);
  });
});

describe("getReferencePages", () => {
  it("sorts and deduplicates sparse pages", () => {
    expect(getReferencePages({ pages: [11, 1, 3, 3], default_page: 1 })).toEqual([1, 3, 11]);
  });

  it("falls back to the default page when pages are empty", () => {
    expect(getReferencePages({ pages: [], default_page: 7 })).toEqual([7]);
  });
});

describe("getReferencePageNavigation", () => {
  it("navigates only inside the active reference pages", () => {
    expect(getReferencePageNavigation({ pages: [11, 1, 3], default_page: 1 }, 1)).toEqual({
      pages: [1, 3, 11],
      hasMultiplePages: true,
      currentPage: 1,
      prevPage: null,
      nextPage: 3,
    });
  });

  it("returns the previous sparse page when navigating backward", () => {
    expect(getReferencePageNavigation({ pages: [11, 1, 3], default_page: 1 }, 11)).toEqual({
      pages: [1, 3, 11],
      hasMultiplePages: true,
      currentPage: 11,
      prevPage: 3,
      nextPage: null,
    });
  });

  it("finds the surrounding sparse pages when the current page is outside the hit list", () => {
    expect(getReferencePageNavigation({ pages: [1, 3, 11], default_page: 1 }, 4)).toEqual({
      pages: [1, 3, 11],
      hasMultiplePages: true,
      currentPage: 4,
      prevPage: 3,
      nextPage: 11,
    });
  });

  it("returns no adjacent pages for a single-page reference", () => {
    expect(getReferencePageNavigation({ pages: [9], default_page: 9 }, 9)).toEqual({
      pages: [9],
      hasMultiplePages: false,
      currentPage: 9,
      prevPage: null,
      nextPage: null,
    });
  });
});

describe("getReferenceGroupPages", () => {
  it("combines sparse pages across references in the same document", () => {
    expect(
      getReferenceGroupPages(
        [
          { doc_id: "doc-1", pages: [9], default_page: 9 },
          { doc_id: "doc-1", pages: [2], default_page: 2 },
          { doc_id: "doc-2", pages: [7], default_page: 7 },
          { doc_id: "doc-1", pages: [], default_page: 5 },
        ],
        "doc-1",
      ),
    ).toEqual([2, 5, 9]);
  });
});

describe("getReferenceGroupPageNavigation", () => {
  it("navigates across the current message hit pages for the active document", () => {
    expect(
      getReferenceGroupPageNavigation(
        [
          { doc_id: "doc-1", pages: [2], default_page: 2 },
          { doc_id: "doc-1", pages: [5], default_page: 5 },
          { doc_id: "doc-1", pages: [9], default_page: 9 },
        ],
        5,
        "doc-1",
      ),
    ).toEqual({
      pages: [2, 5, 9],
      hasMultiplePages: true,
      currentPage: 5,
      prevPage: 2,
      nextPage: 9,
    });
  });
});
