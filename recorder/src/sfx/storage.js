/**
 * IndexedDB persistence for sfx takes. One record per (session, task, take).
 * Every take is written the moment recording stops and its WAV is ready —
 * there is no save button; a refresh restores everything.
 *
 * Its own database (not the voiceover one) so the two features can never
 * clobber each other's rows or schema versions.
 */
import { deleteWhere, openDB, readReq, writeTx } from "../shared/idb";

const DB_NAME = "videopipe-sfx";
const DB_VERSION = 1;
const STORE = "takes";

const db = () => openDB(DB_NAME, DB_VERSION, { [STORE]: "key" });

export function takeKey(sessionId, taskId, take) {
  return `${sessionId}::${taskId}::${String(take).padStart(3, "0")}`;
}

/** Insert or replace a take row (must carry sessionId, taskId, take). */
export function saveTake(row) {
  return writeTx(db(), STORE, (store) =>
    store.put({
      ...row,
      key: takeKey(row.sessionId, row.taskId, row.take),
      savedAt: Date.now(),
    }),
  );
}

export async function listTakes(sessionId) {
  const all = await readReq(db(), STORE, (store) => store.getAll());
  return (all || []).filter((row) => row.sessionId === sessionId);
}

export function deleteTake(sessionId, taskId, take) {
  return writeTx(db(), STORE, (store) => store.delete(takeKey(sessionId, taskId, take)));
}

export function clearSession(sessionId) {
  return deleteWhere(db(), STORE, (row) => row.sessionId === sessionId);
}
