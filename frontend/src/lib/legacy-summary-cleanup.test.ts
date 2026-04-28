import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

function sourceFiles(root: string): string[] {
  return readdirSync(root).flatMap((entry) => {
    const path = join(root, entry);
    const stat = statSync(path);
    if (stat.isDirectory()) {
      return sourceFiles(path);
    }
    if (!/\.(ts|tsx)$/.test(path) || path.endsWith("legacy-summary-cleanup.test.ts")) {
      return [];
    }
    return [path];
  });
}

describe("legacy summary cleanup", () => {
  it("does not reference removed session summary stream fields", () => {
    const offenders = sourceFiles("src")
      .map((path) => ({ path, source: readFileSync(path, "utf-8") }))
      .filter(({ source }) => source.includes("session_summary") || source.includes("conversation_summary"))
      .map(({ path }) => path);

    expect(offenders).toEqual([]);
  });
});
