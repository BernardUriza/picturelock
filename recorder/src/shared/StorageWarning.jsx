import { useEffect, useState } from "react";
import { requestPersistentStorage } from "./persistStorage";

/**
 * Small banner shown when the browser denied (or does not support)
 * persistent storage: takes still autosave to IndexedDB, but the browser may
 * evict them under storage pressure, so download bundles promptly.
 */
export default function StorageWarning() {
  const [state, setState] = useState(null);
  useEffect(() => {
    let alive = true;
    requestPersistentStorage().then((s) => alive && setState(s));
    return () => {
      alive = false;
    };
  }, []);
  if (state !== "denied" && state !== "unavailable") return null;
  return (
    <div
      role="status"
      data-testid="storage-warning"
      className="fixed bottom-3 right-3 z-50 max-w-xs rounded-lg border border-amber-500/50 bg-graphite-950/95 px-3 py-2 text-xs text-amber-300 shadow-lg"
    >
      Persistent storage {state === "denied" ? "was denied" : "is unavailable"}: the
      browser may evict saved takes under storage pressure. Download your bundle
      when you finish a session.
    </div>
  );
}
