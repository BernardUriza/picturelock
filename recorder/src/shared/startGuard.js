/**
 * Single-flight guard for an async start(). While one call is in flight
 * (e.g. awaiting getUserMedia), every other call returns `undefined` at once
 * instead of opening a second mic stream / MediaRecorder.
 *
 * `flagRef` is any `{ current: boolean }` (a React ref in useTakeRecorder).
 * `onChange(starting)` lets the caller mirror the flag into state so the
 * Record button can be disabled while starting.
 */
export async function guardedStart(flagRef, fn, onChange) {
  if (flagRef.current) return undefined;
  flagRef.current = true;
  onChange?.(true);
  try {
    return await fn();
  } finally {
    flagRef.current = false;
    onChange?.(false);
  }
}
