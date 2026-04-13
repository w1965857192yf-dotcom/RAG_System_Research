import type { ReferenceItem } from "../types/api";

export const MAX_VISIBLE_REFERENCES = 3;

type ReferencePageSource = Pick<ReferenceItem, "pages" | "default_page">;
type ReferencePageGroupSource = Pick<ReferenceItem, "doc_id" | "pages" | "default_page">;

export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function formatDateTime(value?: string | null): string {
  if (!value) {
    return "";
  }

  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function formatReference(reference?: Pick<ReferenceItem, "pages" | "default_page"> | null): string {
  if (!reference) {
    return "未定位";
  }

  const pages = getReferencePages(reference);
  if (pages.length <= 1) {
    return `第 ${pages[0] ?? reference.default_page} 页`;
  }

  return `第 ${pages[0]}-${pages[pages.length - 1]} 页`;
}

export function formatPageList(pages: number[]): string {
  if (!pages.length) {
    return "未提供页码";
  }

  return `第 ${pages.join("、")} 页`;
}

export function limitReferences<T>(references: T[], limit = MAX_VISIBLE_REFERENCES): T[] {
  return references.slice(0, limit);
}

function normalizePageNumbers(pages: number[]): number[] {
  return Array.from(new Set(pages.filter((page) => Number.isInteger(page) && page > 0))).sort((left, right) => left - right);
}

export function getReferencePages(reference?: ReferencePageSource | null): number[] {
  if (!reference) {
    return [];
  }

  const normalized = normalizePageNumbers(reference.pages);

  if (normalized.length > 0) {
    return normalized;
  }

  return reference.default_page > 0 ? [reference.default_page] : [];
}

export function getReferenceGroupPages(
  references: ReferencePageGroupSource[],
  docId?: string | null,
): number[] {
  const scopedReferences = docId ? references.filter((reference) => reference.doc_id === docId) : references;
  return normalizePageNumbers(scopedReferences.flatMap((reference) => getReferencePages(reference)));
}

export function getPageNavigation(pages: number[], currentPage?: number | null) {
  if (pages.length === 0) {
    return {
      pages,
      hasMultiplePages: false,
      currentPage: null,
      prevPage: null,
      nextPage: null,
    };
  }

  if (!currentPage || currentPage < 1) {
    return {
      pages,
      hasMultiplePages: pages.length > 1,
      currentPage: pages[0],
      prevPage: null,
      nextPage: pages[1] ?? null,
    };
  }

  const exactIndex = pages.indexOf(currentPage);
  if (exactIndex >= 0) {
    return {
      pages,
      hasMultiplePages: pages.length > 1,
      currentPage,
      prevPage: exactIndex > 0 ? pages[exactIndex - 1] : null,
      nextPage: exactIndex < pages.length - 1 ? pages[exactIndex + 1] : null,
    };
  }

  let nextIndex = pages.findIndex((page) => page > currentPage);
  if (nextIndex < 0) {
    nextIndex = pages.length;
  }

  return {
    pages,
    hasMultiplePages: pages.length > 1,
    currentPage,
    prevPage: nextIndex > 0 ? pages[nextIndex - 1] : null,
    nextPage: nextIndex < pages.length ? pages[nextIndex] : null,
  };
}

export function getReferencePageNavigation(
  reference?: ReferencePageSource | null,
  currentPage?: number | null,
) {
  return getPageNavigation(getReferencePages(reference), currentPage);
}

export function getReferenceGroupPageNavigation(
  references: ReferencePageGroupSource[],
  currentPage?: number | null,
  docId?: string | null,
) {
  return getPageNavigation(getReferenceGroupPages(references, docId), currentPage);
}

export function formatDocumentStatus(status?: string | null): string {
  switch (status) {
    case "ingested":
      return "已入库";
    case "processing":
      return "解析中";
    case "failed":
      return "解析失败";
    case "registered":
      return "待解析";
    default:
      return status || "未知状态";
  }
}

export function formatDocumentExtent(metadata: Record<string, unknown>, totalPages?: number | null): string {
  const pages =
    totalPages ??
    (typeof metadata.page_count === "number" ? metadata.page_count : null) ??
    (typeof metadata.parsed_page_count === "number" ? metadata.parsed_page_count : null);

  return pages ? `${pages} 页` : "未解析";
}
