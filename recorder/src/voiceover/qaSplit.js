/**
 * Pure logic for the post-QA view — no React, no Vite, so it runs under
 * `node --test`.
 *
 * picturelock writes `qa/<clipId>.json` (`picturelock qa-to-recorder`):
 *   { "clip": "pa-01",
 *     "redo": [{ "id": 2, "why": "…", "verdict": "RE-RECORD", "expected": "…", "heard": "…" }],
 *     "archived": "rest",
 *     "bundle": [{ "id": 1, "audioFile": "phrase-01.m4a", "recordedDurationSeconds": 6.74 }] }
 * `bundle` (optional) mirrors the existing voiceover folder's manifest.
 * `archived` is "rest" (every phrase not in `redo`) or an explicit id list;
 * with a list, a phrase in neither list stays in «Por grabar» (never hidden by
 * accident). The human decision in the file is the source of truth.
 */

/**
 * Validate a raw QA file against the clip's phrase ids.
 * Returns null when there is no usable file (the recorder then behaves as before).
 */
export function parseQaFile(raw, phraseIds) {
  if (!raw || typeof raw !== "object" || !Array.isArray(raw.redo)) return null;
  const known = new Set(phraseIds.map(Number));
  const redo = new Map();
  const unknownIds = [];
  for (const entry of raw.redo) {
    const id = Number(entry?.id);
    if (!Number.isInteger(id)) continue;
    if (!known.has(id)) {
      unknownIds.push(id);
      continue;
    }
    redo.set(id, {
      id,
      why: typeof entry.why === "string" ? entry.why : "",
      verdict: typeof entry.verdict === "string" ? entry.verdict : "",
      expected: typeof entry.expected === "string" ? entry.expected : "",
      heard: typeof entry.heard === "string" ? entry.heard : "",
    });
  }
  let archived;
  if (Array.isArray(raw.archived)) {
    archived = new Set(raw.archived.map(Number).filter((id) => known.has(id) && !redo.has(id)));
  } else {
    // "rest" (or missing): everything that is not a redo.
    archived = new Set([...known].filter((id) => !redo.has(id)));
  }
  return { clip: raw.clip ?? null, redo, archived, unknownIds, existing: parseExisting(raw.bundle, known) };
}

/**
 * Optional `bundle`: the existing voiceover folder's manifest entries
 * ([{ id, audioFile, recordedDurationSeconds, mimeType }]), so archived phrases
 * keep their exact file name and duration in a new bundle's manifest.
 * Returns Map id → entry; only plain file names are accepted.
 */
function parseExisting(bundle, known) {
  const existing = new Map();
  if (!Array.isArray(bundle)) return existing;
  for (const e of bundle) {
    const id = Number(e?.id);
    if (!known.has(id) || typeof e.audioFile !== "string" || !/^[\w.-]+$/.test(e.audioFile)) continue;
    const entry = { audioFile: e.audioFile };
    const d = Number(e.recordedDurationSeconds);
    if (e.recordedDurationSeconds != null && Number.isFinite(d)) entry.recordedDurationSeconds = d;
    if (typeof e.mimeType === "string") entry.mimeType = e.mimeType;
    existing.set(id, entry);
  }
  return existing;
}

/**
 * Split the script into the two tabs. `unarchived` holds ids the user moved
 * back to «Por grabar» in this browser («sacar de archivadas»).
 */
export function splitPhrases(phrases, qa, unarchived = new Set()) {
  if (!qa) return { toRecord: phrases, archived: [] };
  const toRecord = [];
  const archived = [];
  for (const p of phrases) {
    const id = Number(p.id);
    if (qa.archived.has(id) && !unarchived.has(id)) archived.push(p);
    else toRecord.push(p);
  }
  return { toRecord, archived };
}

/**
 * Archived phrases with no take in this browser: the bundle would lack them.
 * `takes` is the recorder's phraseState ({ [id]: { blob } }).
 */
export function missingArchived(archivedPhrases, takes) {
  return archivedPhrases
    .map((p) => Number(p.id))
    .filter((id) => !takes[id]?.blob);
}
