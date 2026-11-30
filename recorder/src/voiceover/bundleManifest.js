/**
 * Pure manifest building for «Download bundle» — no React, no JSZip, so it
 * runs under `node --test`.
 *
 * After a QA split the browser usually holds only the re-recorded phrases;
 * the archived ones live as files in `picturelock/voiceover/<clip>/`
 * (e.g. pa-01's `phrase-NN.m4a`, cut by split-take). `mix-audio` builds the
 * timeline ONLY from `manifest.phrases`, so a manifest listing just the new
 * takes would silently drop every archived phrase from the mix. Archived
 * phrases without a browser take therefore stay in the manifest, pointing at
 * their existing file name, with no file in the zip. If that file is not in
 * the folder, `mix-audio` fails loudly ("audio file missing") — the right
 * failure.
 */

/** Extension for a browser-recorded blob's MIME type. */
export function blobExtension(mimeType) {
  if (!mimeType) return "webm";
  if (mimeType.includes("webm")) return "webm";
  if (mimeType.includes("ogg")) return "ogg";
  if (mimeType.includes("mp4") || mimeType.includes("m4a")) return "m4a";
  if (mimeType.includes("wav")) return "wav";
  return "webm";
}

/** Extension the existing voiceover folders use (split-take bundles). */
export const DEFAULT_EXISTING_EXT = "m4a";

export function phraseFileName(id, ext) {
  return `phrase-${String(id).padStart(2, "0")}.${ext}`;
}

/**
 * @param phrases      the script's phrases, in order
 * @param takes        { [id]: { blob: { type }, duration } } — takes in this browser
 * @param opts.archivedIds  Set of archived phrase ids (Number)
 * @param opts.existing     Map id → { audioFile, recordedDurationSeconds?, mimeType? }
 *                          from the QA file's `bundle` (the folder's manifest), if any
 * @param opts.defaultExt   extension assumed for an archived phrase with no `existing` entry
 * @returns {
 *   phrases:    manifest entries, one per phrase that has audio (script order)
 *   zip:        [{ id, fileName }] — browser takes to put in the zip
 *   referenced: ids of archived phrases that point at a file already in the folder
 *   noDuration: ids among `referenced` whose recorded duration is unknown
 * }
 */
export function buildManifestPhrases(phrases, takes, {
  archivedIds = new Set(), existing = new Map(), defaultExt = DEFAULT_EXISTING_EXT,
} = {}) {
  const out = [];
  const zip = [];
  const referenced = [];
  const noDuration = [];
  for (const phrase of phrases) {
    const id = Number(phrase.id);
    const base = { id: phrase.id, start: phrase.start, end: phrase.end, text: phrase.text };
    const take = takes[phrase.id];
    if (take?.blob) {
      const fileName = phraseFileName(phrase.id, blobExtension(take.blob.type));
      zip.push({ id: phrase.id, fileName });
      out.push({
        ...base,
        audioFile: fileName,
        recordedDurationSeconds: Number(take.duration?.toFixed(2) ?? 0),
        mimeType: take.blob.type,
      });
      continue;
    }
    if (!archivedIds.has(id)) continue; // a phrase still to record: no audio yet
    const prior = existing.get(id);
    const entry = { ...base, audioFile: prior?.audioFile ?? phraseFileName(phrase.id, defaultExt) };
    if (Number.isFinite(prior?.recordedDurationSeconds)) {
      entry.recordedDurationSeconds = prior.recordedDurationSeconds;
    } else {
      noDuration.push(phrase.id);
    }
    if (prior?.mimeType) entry.mimeType = prior.mimeType;
    entry.existingFile = true;
    referenced.push(phrase.id);
    out.push(entry);
  }
  return { phrases: out, zip, referenced, noDuration };
}
