/**
 * Pure take-slot logic for one PhraseCard — no React, no IndexedDB, so it is
 * unit-testable under `node --test`.
 *
 * A card holds at most two takes:
 *   current   the take shown in the card (a fresh recording or the restored one)
 *   previous  the «take anterior»: the take still persisted in IndexedDB while
 *             the user re-records. It is NEVER deleted on «Re-record»; it is
 *             only dropped once a new take has been SAVED successfully (the
 *             save overwrites the same IndexedDB row), or put back with
 *             «Restore».
 *
 * A take is `{ blob, duration, approved }`.
 *
 * Persistence state (one per card):
 *   { status: "idle" | "saving" | "saved" | "failed", error: string | null }
 */

export const EMPTY_SLOTS = Object.freeze({ current: null, previous: null });

/** «Re-record» clicked: clear the card, keep the persisted take as «take anterior». */
export function beginReRecord(slots) {
  // If a previous take is already parked, the current one is a new take whose
  // save never succeeded — the persisted take is still `previous`, keep it.
  const previous = slots.previous ?? slots.current;
  return { current: null, previous };
}

/** A fresh recording finished (save not confirmed yet): previous stays parked. */
export function takeRecorded(slots, take) {
  return { current: take, previous: slots.previous };
}

/** The current take was written to IndexedDB: now — and only now — drop the previous one. */
export function takeSaved(slots, savedBlob) {
  if (!slots.current || slots.current.blob !== savedBlob) return slots;
  return { current: slots.current, previous: null };
}

/** «Restore» clicked: the previous take comes back as current. */
export function restorePrevious(slots) {
  if (!slots.previous) return slots;
  return { current: slots.previous, previous: null };
}

/** Name to show for a failed save (QuotaExceededError, InvalidStateError, …). */
export function saveErrorName(err) {
  if (!err) return "Error";
  if (typeof err === "string") return err;
  return err.name || err.message || "Error";
}

export const PERSIST_IDLE = Object.freeze({ status: "idle", error: null });
export const persistSaving = () => ({ status: "saving", error: null });
export const persistSaved = () => ({ status: "saved", error: null });
export const persistFailed = (err) => ({ status: "failed", error: saveErrorName(err) });
