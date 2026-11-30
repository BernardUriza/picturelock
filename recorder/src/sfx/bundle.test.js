import { test } from "node:test";
import assert from "node:assert/strict";

import { buildBundle, takeFileName } from "./bundle.js";
import { RECEIPTS } from "./sfx-tasks-receipts.js";
import { SESSIONS } from "./sessions-registry.js";

const wav = { arrayBuffer: async () => new ArrayBuffer(0) };
const row = (taskId, take, status, extra = {}) => ({
  sessionId: "receipts", taskId, take, status, wav, durationSeconds: 1.23456, peakDbfs: -6.2, clipped: false, ...extra,
});

test("zip layout: <task-id>/take-NN.wav, discarded and unconverted takes left out", () => {
  const rows = [
    row("paper_flip", 2, "keep"),
    row("paper_flip", 1, "pending"),
    row("paper_flip", 3, "discard"),
    row("stamp_hit", 1, "keep", { clipped: true }),
    row("stamp_hit", 2, "pending", { wav: null }),
  ];
  const { zipName, files, manifest } = buildBundle(RECEIPTS, rows, new Date("2026-10-08T00:00:00Z"));
  assert.equal(zipName, "sfx-receipts.zip");
  assert.deepEqual(files.map((f) => f.path).sort(), [
    "paper_flip/take-01.wav", "paper_flip/take-02.wav", "stamp_hit/take-01.wav",
  ]);
  assert.equal(manifest.kind, "videopipe-sfx");
  assert.equal(manifest.session, "receipts");
  assert.deepEqual(manifest.audio, { format: "wav", sampleRate: 48000, channels: 1, bitDepth: 16 });
  const flip = manifest.tasks.find((t) => t.id === "paper_flip");
  assert.deepEqual(flip.kept, [2]);
  assert.deepEqual(flip.takes.map((t) => [t.take, t.status]), [[1, "pending"], [2, "keep"]]);
  assert.equal(flip.takes[0].durationSeconds, 1.235);
  assert.equal(flip.takesWanted, 6);
  assert.equal(manifest.tasks.find((t) => t.id === "stamp_hit").takes[0].clipped, true);
  assert.equal(manifest.tasks.length, RECEIPTS.tasks.length);
});

test("take file names are zero-padded", () => {
  assert.equal(takeFileName(3), "take-03.wav");
  assert.equal(takeFileName(12), "take-12.wav");
});

test("every registered session has unique snake_case task ids and Spanish copy", () => {
  for (const [id, s] of Object.entries(SESSIONS)) {
    assert.equal(s.id, id);
    const ids = s.tasks.map((t) => t.id);
    assert.equal(new Set(ids).size, ids.length, `duplicate task id in ${id}`);
    for (const t of s.tasks) {
      assert.match(t.id, /^[a-z][a-z0-9_]*$/, `${t.id} is not soundbank-style snake_case`);
      assert.ok(t.title && t.instructions.length > 0, `${t.id} needs a title and instructions`);
    }
  }
  assert.deepEqual(RECEIPTS.tasks.map((t) => t.id), [
    "paper_flip", "paper_slide", "stamp_hit", "folder_drop", "paper_tear_short", "pen_click",
  ]);
  assert.ok(RECEIPTS.tasks.every((t) => t.takes === 6));
});
