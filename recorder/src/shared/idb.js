/**
 * Shared IndexedDB plumbing for the recorder's features (voiceover, sfx).
 *
 * One cached connection per database name — every save/load used to open
 * (and leak) a fresh handle. The cache is dropped if the connection closes
 * (tab eviction, a version change elsewhere) so the next call reopens
 * instead of using a dead handle.
 */

const connections = new Map();

/**
 * Open (or reuse) `name` at `version`, creating any store in `stores`
 * (`{ storeName: keyPath }`) that does not exist yet.
 */
export function openDB(name, version, stores) {
  if (connections.has(name)) return connections.get(name);
  const promise = new Promise((resolve, reject) => {
    const req = indexedDB.open(name, version);
    req.onupgradeneeded = () => {
      const db = req.result;
      for (const [store, keyPath] of Object.entries(stores)) {
        if (!db.objectStoreNames.contains(store)) {
          db.createObjectStore(store, { keyPath });
        }
      }
    };
    req.onsuccess = () => {
      const db = req.result;
      db.onclose = () => {
        connections.delete(name);
      };
      resolve(db);
    };
    req.onerror = () => {
      connections.delete(name);
      reject(req.error);
    };
  });
  connections.set(name, promise);
  return promise;
}

/** Run one readwrite op against `store`; resolves when the transaction commits. */
export async function writeTx(dbPromise, store, op) {
  const db = await dbPromise;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, "readwrite");
    op(tx.objectStore(store));
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}

/** Run one readonly request against `store`; resolves with its result. */
export async function readReq(dbPromise, store, op) {
  const db = await dbPromise;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, "readonly");
    const req = op(tx.objectStore(store));
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/** Delete every row of `store` for which `match(row)` is true. */
export async function deleteWhere(dbPromise, store, match) {
  const db = await dbPromise;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, "readwrite");
    const req = tx.objectStore(store).openCursor();
    req.onsuccess = () => {
      const cursor = req.result;
      if (!cursor) return;
      if (match(cursor.value)) cursor.delete();
      cursor.continue();
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}
