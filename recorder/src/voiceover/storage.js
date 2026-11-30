/**
 * Tiny IndexedDB wrapper for voiceover blobs. One store, one record per
 * (clipId, phraseId). Survives page refresh / browser restart until the
 * user explicitly clears it (or downloads the bundle and chooses "clear").
 *
 * Connection caching and the transaction helpers live in ../shared/idb.js
 * (shared with the sfx recorder); the database name, store and keys here
 * are unchanged so existing recordings keep restoring.
 */
import { deleteWhere, openDB, readReq, writeTx } from "../shared/idb";

const DB_NAME = "picturelock-voiceover";
const DB_VERSION = 1;
const STORE = "phrases";

const db = () => openDB(DB_NAME, DB_VERSION, { [STORE]: "key" });

function recordKey(clipId, phraseId) {
  return `${clipId}::${String(phraseId).padStart(3, "0")}`;
}

export function savePhrase(clipId, phraseId, payload) {
  return writeTx(db(), STORE, (store) =>
    store.put({
      key: recordKey(clipId, phraseId),
      clipId,
      phraseId,
      ...payload,
      savedAt: Date.now(),
    }),
  );
}

export async function loadPhrase(clipId, phraseId) {
  const row = await readReq(db(), STORE, (store) =>
    store.get(recordKey(clipId, phraseId)),
  );
  return row || null;
}

export function deletePhrase(clipId, phraseId) {
  return writeTx(db(), STORE, (store) =>
    store.delete(recordKey(clipId, phraseId)),
  );
}

export async function listPhrases(clipId) {
  const all = await readReq(db(), STORE, (store) => store.getAll());
  return (all || []).filter((row) => row.clipId === clipId);
}

export function clearClip(clipId) {
  return deleteWhere(db(), STORE, (row) => row.clipId === clipId);
}
