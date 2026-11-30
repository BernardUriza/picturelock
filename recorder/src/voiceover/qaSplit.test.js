import { test } from "node:test";
import assert from "node:assert/strict";

import { missingArchived, parseQaFile, splitPhrases } from "./qaSplit.js";

const phrases = Array.from({ length: 44 }, (_, i) => ({ id: i + 1, text: `p${i + 1}` }));
const ids = phrases.map((p) => p.id);

test("no QA file → no split, the recorder behaves as before", () => {
  assert.equal(parseQaFile(undefined, ids), null);
  assert.equal(parseQaFile({ archived: "rest" }, ids), null);
  const s = splitPhrases(phrases, null);
  assert.equal(s.toRecord.length, 44);
  assert.equal(s.archived.length, 0);
});

test("pa-01's first QA (2 and 17 to redo, with reasons): 2 to record, 42 archived", () => {
  const raw = {
    clip: "pa-01",
    redo: [
      { id: 2, why: "se perdió «Este repo» al inicio", heard: "Tepo nació el 26 de mayo." },
      { id: 17, why: "falta «Esa es» al inicio", heard: "La prueba de que una regla sirve" },
    ],
    archived: "rest",
  };
  const qa = parseQaFile(raw, ids);
  const s = splitPhrases(phrases, qa);
  assert.deepEqual(s.toRecord.map((p) => p.id), [2, 17]);
  assert.equal(s.archived.length, 42);
  assert.match(qa.redo.get(2).heard, /Tepo/);
  assert.ok(qa.redo.get(17).why.length > 0);
});

test("redo ids not in the script are reported, not crashed on", () => {
  const qa = parseQaFile({ redo: [{ id: 99 }, { id: 3, why: "x" }], archived: "rest" }, ids);
  assert.deepEqual(qa.unknownIds, [99]);
  assert.deepEqual([...qa.redo.keys()], [3]);
});

test("explicit archived list: a phrase in neither list stays in Por grabar", () => {
  const qa = parseQaFile({ redo: [{ id: 1 }], archived: [2, 3, 1] }, [1, 2, 3, 4]);
  const s = splitPhrases(phrases.slice(0, 4), qa);
  assert.deepEqual(s.toRecord.map((p) => p.id), [1, 4]);
  assert.deepEqual(s.archived.map((p) => p.id), [2, 3]);
});

test("«sacar de archivadas» moves a phrase back to Por grabar", () => {
  const qa = parseQaFile({ redo: [{ id: 2 }], archived: "rest" }, ids);
  const s = splitPhrases(phrases, qa, new Set([5]));
  assert.deepEqual(s.toRecord.map((p) => p.id), [2, 5]);
  assert.equal(s.archived.length, 42);
});

test("archived phrases missing from browser storage are listed for the warning", () => {
  const archived = [{ id: 1 }, { id: 3 }, { id: 4 }];
  assert.deepEqual(missingArchived(archived, { 1: { blob: {} }, 3: {} }), [3, 4]);
});
