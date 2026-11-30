import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  EMPTY_SLOTS,
  beginReRecord,
  persistFailed,
  restorePrevious,
  saveErrorName,
  takeRecorded,
  takeSaved,
} from "./takeSlots.js";

const blobA = { id: "A" };
const blobB = { id: "B" };
const blobC = { id: "C" };
const approvedA = { blob: blobA, duration: 3.2, approved: true };

test("re-record keeps an approved take as «take anterior» instead of deleting it", () => {
  const s = beginReRecord({ current: approvedA, previous: null });
  assert.equal(s.current, null);
  assert.equal(s.previous, approvedA);
  assert.equal(s.previous.approved, true);
});

test("previous take survives until the new take is saved, then is replaced", () => {
  let s = beginReRecord({ current: approvedA, previous: null });
  const takeB = { blob: blobB, duration: 2, approved: false };
  s = takeRecorded(s, takeB);
  assert.equal(s.current, takeB);
  assert.equal(s.previous, approvedA, "still parked while the save is pending");
  // A save confirmation for some other blob must not drop it.
  assert.equal(takeSaved(s, blobC), s);
  s = takeSaved(s, blobB);
  assert.equal(s.current, takeB);
  assert.equal(s.previous, null);
});

test("restore brings the previous take back", () => {
  let s = beginReRecord({ current: approvedA, previous: null });
  s = takeRecorded(s, { blob: blobB, duration: 2, approved: false });
  s = restorePrevious(s);
  assert.equal(s.current, approvedA);
  assert.equal(s.previous, null);
  assert.equal(restorePrevious(EMPTY_SLOTS), EMPTY_SLOTS);
});

test("re-recording again after a failed save keeps the persisted take, not the unsaved one", () => {
  let s = beginReRecord({ current: approvedA, previous: null });
  s = takeRecorded(s, { blob: blobB, duration: 2, approved: false }); // save failed
  s = beginReRecord(s);
  assert.equal(s.current, null);
  assert.equal(s.previous, approvedA);
});

test("save errors are reported by name (QuotaExceededError)", () => {
  const quota = Object.assign(new Error("quota"), { name: "QuotaExceededError" });
  assert.equal(saveErrorName(quota), "QuotaExceededError");
  assert.deepEqual(persistFailed(quota), { status: "failed", error: "QuotaExceededError" });
  assert.equal(saveErrorName(null), "Error");
});

test("PhraseCard never deletes the stored take (no deletePhrase, no swallowed saves)", () => {
  const src = readFileSync(new URL("./PhraseCard.jsx", import.meta.url), "utf8");
  assert.ok(!/deletePhrase/.test(src), "PhraseCard must not call deletePhrase");
  assert.ok(!/\.catch\(\(?\)?\s*=>\s*\{\s*\}\)/.test(src), "no silent .catch(() => {})");
});
