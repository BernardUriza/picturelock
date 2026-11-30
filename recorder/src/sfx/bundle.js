/**
 * Pure layout of `sfx-<session>.zip` — what goes where, and the manifest
 * unborn reads (`python cli.py import-sfx sfx-<session>.zip`).
 *
 *   sfx-<session>.zip
 *   ├── manifest.json
 *   └── <task-id>/take-NN.wav     48 kHz · mono · 16-bit PCM
 *
 * Discarded takes stay out of the zip. Takes not yet judged ship as
 * "pending" so nothing recorded is lost, but unborn imports only "keep"
 * unless asked otherwise.
 */
import { DEFAULT_TAKES } from "./sessions-registry.js";
import { SFX_SAMPLE_RATE } from "./audio.js";

export const MANIFEST_KIND = "videopipe-sfx";
export const MANIFEST_VERSION = 1;

export function takeFileName(take) {
  return `take-${String(take).padStart(2, "0")}.wav`;
}

/**
 * @param session  a session module (id, title, tasks[])
 * @param rows     take rows from storage (any order)
 * @returns { zipName, files: [{ path, row }], manifest }
 */
export function buildBundle(session, rows, now = new Date()) {
  const files = [];
  const tasks = session.tasks.map((task) => {
    const takes = rows
      .filter((r) => r.taskId === task.id && r.status !== "discard" && r.wav)
      .sort((a, b) => a.take - b.take)
      .map((r) => {
        const path = `${task.id}/${takeFileName(r.take)}`;
        files.push({ path, row: r });
        return {
          take: r.take,
          file: path,
          status: r.status === "keep" ? "keep" : "pending",
          durationSeconds: Math.round(r.durationSeconds * 1000) / 1000,
          peakDbfs: r.peakDbfs,
          clipped: !!r.clipped,
        };
      });
    return {
      id: task.id,
      title: task.title,
      takesWanted: task.takes ?? DEFAULT_TAKES,
      kept: takes.filter((t) => t.status === "keep").map((t) => t.take),
      takes,
    };
  });
  const manifest = {
    kind: MANIFEST_KIND,
    version: MANIFEST_VERSION,
    session: session.id,
    title: session.title,
    generatedAt: now.toISOString(),
    audio: { format: "wav", sampleRate: SFX_SAMPLE_RATE, channels: 1, bitDepth: 16 },
    tasks,
  };
  return { zipName: `sfx-${session.id}.zip`, files, manifest };
}
