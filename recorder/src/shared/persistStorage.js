/**
 * Ask the browser once for persistent storage, so IndexedDB takes are not
 * evicted under storage pressure. Called at app start (main.jsx); the result
 * drives a small warning banner when persistence is denied or unavailable.
 *
 * Resolves to "granted" | "denied" | "unavailable". Never rejects.
 */
let pending = null;

export async function askPersist(storage) {
  if (!storage || typeof storage.persist !== "function") return "unavailable";
  try {
    if (typeof storage.persisted === "function" && (await storage.persisted())) {
      return "granted";
    }
    return (await storage.persist()) ? "granted" : "denied";
  } catch {
    return "unavailable";
  }
}

/** Memoised: the request is made at most once per page load. */
export function requestPersistentStorage() {
  if (!pending) {
    const storage = typeof navigator !== "undefined" ? navigator.storage : undefined;
    pending = askPersist(storage);
  }
  return pending;
}
