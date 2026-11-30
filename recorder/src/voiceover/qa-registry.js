/**
 * QA files written by `picturelock qa-to-recorder` into ./qa/<clipId>.json,
 * bundled by Vite at build/dev time (no fetch, no server: files only).
 * A clip without a file has no QA view.
 */
const modules = import.meta.glob("./qa/*.json", { eager: true, import: "default" });

export const QA_FILES = Object.fromEntries(
  Object.entries(modules).map(([path, data]) => [path.replace(/^.*\/(.+)\.json$/, "$1"), data]),
);
