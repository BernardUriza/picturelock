import { RECEIPTS } from "./sfx-tasks-receipts.js";

/**
 * Registry of sfx recording sessions keyed by sessionId — the `:sessionId`
 * in `/sfx/record/:sessionId`. To leave Bernard new tasks, copy
 * `sfx-tasks-receipts.js`, edit the tasks, and register it here.
 */
export const SESSIONS = {
  receipts: RECEIPTS,
};

export const DEFAULT_SESSION = "receipts";
export const DEFAULT_TAKES = 6;
