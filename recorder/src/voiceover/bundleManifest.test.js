import { test } from "node:test";
import assert from "node:assert/strict";

import { buildManifestPhrases } from "./bundleManifest.js";
import { parseQaFile, splitPhrases } from "./qaSplit.js";

const phrases = Array.from({ length: 44 }, (_, i) => ({
  id: i + 1, start: i * 10, end: i * 10 + 8, text: `p${i + 1}`,
}));
const ids = phrases.map((p) => p.id);
const take = (type, duration) => ({ blob: { type }, duration });

test("pa-01: 44 phrases, 2 re-recorded → 44 manifest entries, 42 archived point at their existing files", () => {
  const qa = parseQaFile({ clip: "pa-01", redo: [{ id: 2 }, { id: 17 }], archived: "rest" }, ids);
  const { archived } = splitPhrases(phrases, qa);
  const takes = { 2: take("audio/webm;codecs=opus", 2.71), 17: take("audio/webm", 5.04) };

  const m = buildManifestPhrases(phrases, takes, {
    archivedIds: new Set(archived.map((p) => p.id)),
    existing: qa.existing,
  });

  assert.equal(m.phrases.length, 44);
  assert.deepEqual(m.phrases.map((p) => p.id), ids, "script order, no duplicates");
  assert.deepEqual(m.zip, [
    { id: 2, fileName: "phrase-02.webm" },
    { id: 17, fileName: "phrase-17.webm" },
  ]);
  assert.equal(m.phrases[1].recordedDurationSeconds, 2.71);
  assert.equal(m.referenced.length, 42);
  for (const p of m.phrases.filter((e) => e.id !== 2 && e.id !== 17)) {
    assert.equal(p.audioFile, `phrase-${String(p.id).padStart(2, "0")}.m4a`);
    assert.equal(p.existingFile, true);
  }
  assert.equal(m.noDuration.length, 42, "no bundle info in the QA file → durations unknown, reported");
});

test("QA file `bundle` keeps the folder's exact file name and duration", () => {
  const raw = {
    redo: [{ id: 2 }],
    archived: "rest",
    bundle: [
      { id: 1, audioFile: "phrase-01.mp3", recordedDurationSeconds: 6.74, mimeType: "audio/mpeg" },
      { id: 3, audioFile: "../escape.m4a", recordedDurationSeconds: 1 },
    ],
  };
  const qa = parseQaFile(raw, ids);
  const { archived } = splitPhrases(phrases, qa);
  const m = buildManifestPhrases(phrases, { 2: take("audio/mp4", 3) }, {
    archivedIds: new Set(archived.map((p) => p.id)),
    existing: qa.existing,
  });
  assert.deepEqual(
    { f: m.phrases[0].audioFile, d: m.phrases[0].recordedDurationSeconds, t: m.phrases[0].mimeType },
    { f: "phrase-01.mp3", d: 6.74, t: "audio/mpeg" },
  );
  assert.equal(m.phrases[1].audioFile, "phrase-02.m4a");
  assert.equal(m.phrases[2].audioFile, "phrase-03.m4a", "a path in `bundle` is rejected");
  assert.ok(!m.noDuration.includes(1));
});

test("a phrase still to record with no take is left out; without QA nothing is referenced", () => {
  const m = buildManifestPhrases(phrases, { 5: take("audio/webm", 4) });
  assert.deepEqual(m.phrases.map((p) => p.id), [5]);
  assert.equal(m.referenced.length, 0);
});
