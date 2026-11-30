import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import JSZip from "jszip";
import { AlertTriangle, Archive, Download, Mic, Trash2, Volume2, Turtle, Square as SquareIcon } from "lucide-react";

import { SCRIPTS, DEFAULT_CLIP } from "./scripts-registry";
import PhraseCard from "./PhraseCard";
import { clearClip, listPhrases } from "./storage";
import { QA_FILES } from "./qa-registry";
import { missingArchived, parseQaFile, splitPhrases } from "./qaSplit";
import { buildManifestPhrases } from "./bundleManifest";
import { playFullScript, stopSpeaking } from "./tts";

export default function VoiceoverRecorder() {
  const { clipId } = useParams();
  const resolvedClipId = clipId && SCRIPTS[clipId] ? clipId : DEFAULT_CLIP;
  const SCRIPT = SCRIPTS[resolvedClipId];
  const [phraseState, setPhraseState] = useState({});

  // Post-QA view: picturelock's qa/<clipId>.json splits the script into
  // «Por grabar» (the redo phrases) and «Archivadas» (the rest).
  const qa = useMemo(
    () => parseQaFile(QA_FILES[resolvedClipId], SCRIPT.phrases.map((p) => p.id)),
    [resolvedClipId, SCRIPT],
  );
  const unarchivedKey = `voiceover-qa-unarchived::${resolvedClipId}`;
  const [unarchived, setUnarchived] = useState(() => readIdSet(unarchivedKey));
  const [tab, setTab] = useState("record");
  const { toRecord, archived } = useMemo(
    () => splitPhrases(SCRIPT.phrases, qa, unarchived),
    [SCRIPT, qa, unarchived],
  );
  const archivedIds = useMemo(() => new Set(archived.map((p) => p.id)), [archived]);
  const onUnarchive = useCallback(
    (id) =>
      setUnarchived((prev) => {
        const next = new Set(prev).add(Number(id));
        writeIdSet(unarchivedKey, next);
        return next;
      }),
    [unarchivedKey],
  );

  // Which phrases have a take in THIS browser's IndexedDB (the bundle can only
  // carry those). null until the lookup finishes, so no warning flashes.
  const [storedIds, setStoredIds] = useState(null);
  useEffect(() => {
    let cancelled = false;
    listPhrases(SCRIPT.id)
      .then((rows) => {
        if (!cancelled) setStoredIds(new Set(rows.filter((r) => r.blob).map((r) => Number(r.phraseId))));
      })
      .catch((err) => {
        console.warn("[VoiceoverRecorder] listing stored takes failed:", err);
        if (!cancelled) setStoredIds(new Set());
      });
    return () => {
      cancelled = true;
    };
  }, [SCRIPT.id]);
  const missing = useMemo(() => {
    if (!qa || !storedIds) return [];
    const takes = { ...phraseState };
    for (const id of storedIds) takes[id] = takes[id]?.blob ? takes[id] : { blob: true };
    return missingArchived(archived, takes);
  }, [qa, storedIds, phraseState, archived]);

  const onPhraseChange = useCallback((next) => {
    setPhraseState((prev) => ({ ...prev, [next.id]: next }));
  }, []);

  const totalPhrases = SCRIPT.phrases.length;
  const approvedCount = useMemo(
    () =>
      Object.values(phraseState).filter((p) => p && p.approved && p.blob)
        .length,
    [phraseState],
  );
  const recordedCount = useMemo(
    () => Object.values(phraseState).filter((p) => p && p.blob).length,
    [phraseState],
  );
  const allApproved = approvedCount === totalPhrases;
  const hasAtLeastOne = recordedCount > 0;

  const handleDownload = async () => {
    // Archived phrases without a take here stay in the manifest, pointing at
    // their existing file in picturelock/voiceover/<clip>/ (bundleManifest.js).
    const built = buildManifestPhrases(SCRIPT.phrases, phraseState, {
      archivedIds: new Set(archived.map((p) => Number(p.id))),
      existing: qa?.existing,
    });
    if (built.referenced.length > 0) {
      const names = built.referenced
        .map((id) => built.phrases.find((p) => p.id === id).audioFile)
        .join(", ");
      const durationNote =
        built.noDuration.length > 0
          ? `\n\nTheir recorded durations are unknown to this browser (${built.noDuration.join(", ")}): ` +
            "mix-audio will treat them as fitting their slot (no speed-up, no freeze-frame)."
          : "";
      if (
        !window.confirm(
          `${built.referenced.length} archived phrase(s) have no take in this browser. ` +
            `The manifest still lists them, pointing at the files already in picturelock/voiceover/${SCRIPT.id}/ ` +
            `(${names}); the zip does not carry them.\n\n` +
            `Unzip over that existing folder so those files stay referenced. ` +
            `If one is missing, mix-audio stops with «audio file missing».${durationNote}\n\nDownload?`,
        )
      )
        return;
    }
    try {
      const zip = new JSZip();
      for (const { id, fileName } of built.zip) {
        zip.file(fileName, await phraseState[id].blob.arrayBuffer());
      }
      const manifest = {
        clip: SCRIPT.id,
        videoFile: SCRIPT.videoFile,
        videoDuration: SCRIPT.videoDuration,
        generatedAt: new Date().toISOString(),
        phrases: built.phrases,
      };
      zip.file("manifest.json", JSON.stringify(manifest, null, 2));

      const blob = await zip.generateAsync({ type: "blob" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `voiceover-${SCRIPT.id}.zip`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("[VoiceoverRecorder] bundle download failed:", err);
      window.alert(`Could not build the bundle: ${err?.name ?? "Error"} — ${err?.message ?? String(err)}`);
    }
  };

  const handleClear = async () => {
    if (!window.confirm("Clear all saved recordings for this clip? This cannot be undone.")) return;
    try {
      await clearClip(SCRIPT.id);
    } catch (err) {
      console.error("[VoiceoverRecorder] clearing saved takes failed:", err);
      window.alert(`Could not clear saved recordings: ${err?.name ?? "Error"} — ${err?.message ?? String(err)}`);
      return;
    }
    window.location.reload();
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-graphite-950 via-graphite-900 to-graphite-950 text-white">
      <header className="sticky top-0 z-30 border-b border-graphite-800 bg-graphite-950/80 backdrop-blur">
        <div className="max-w-4xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-sm font-mono text-gray-400">
              voiceover recorder · {SCRIPT.id}
              {SCRIPT.title && ` · ${SCRIPT.title}`}
            </span>
          </div>
          <Link
            to="/showcases"
            className="text-sm text-gray-400 hover:text-white transition-colors"
          >
            ← Showcases
          </Link>
        </div>
      </header>

      <section className="max-w-4xl mx-auto px-6 pt-16 pb-10">
        <span className="inline-block text-xs font-mono uppercase tracking-widest text-primary-400 mb-3">
          Per-phrase voiceover capture
        </span>
        <h1 className="text-4xl md:text-5xl font-bold leading-tight mb-4 bg-gradient-to-br from-white via-white to-gray-400 bg-clip-text text-transparent">
          Record each line in its own take.
        </h1>
        <p className="text-lg text-gray-400 max-w-2xl">
          Read one phrase. Stop. Replay. If it sounds bad, re-record just that
          one — no need to redo the whole script. Approve when happy, then
          download the bundle and let picturelock mix it onto the silent video.
        </p>

        {/* Pronunciation helper — hear the English before recording */}
        <div className="mt-6 flex flex-wrap items-center gap-3 rounded-xl border border-sky-500/30 bg-sky-500/5 px-4 py-3">
          <span className="text-sm text-sky-200/90 font-medium">
            🔊 Pronunciation helper <span className="text-sky-300/60">(onyx voice)</span>:
          </span>
          <button
            type="button"
            onClick={() => playFullScript(SCRIPT.phrases.map((p) => p.id))}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-sky-500/20 border border-sky-500/40 text-sky-100 text-sm font-medium hover:bg-sky-500/30 transition-colors"
          >
            <Volume2 className="w-4 h-4" /> Hear full script
          </button>
          <button
            type="button"
            onClick={() => playFullScript(SCRIPT.phrases.map((p) => p.id), { rate: 0.7 })}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-graphite-700 text-gray-300 text-sm hover:bg-graphite-800 transition-colors"
          >
            <Turtle className="w-4 h-4" /> Slow
          </button>
          <button
            type="button"
            onClick={stopSpeaking}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-graphite-700 text-gray-400 text-sm hover:bg-graphite-800 transition-colors"
          >
            <SquareIcon className="w-3.5 h-3.5" /> Stop
          </button>
          <span className="text-xs text-gray-500">
            each phrase below also has its own <Volume2 className="inline w-3 h-3" /> button
          </span>
        </div>

        <div className="mt-8 flex flex-wrap items-center gap-4 text-sm">
          <div className="font-mono">
            <span className="text-primary-300 font-bold text-2xl">
              {approvedCount}
            </span>
            <span className="text-gray-500">/{totalPhrases} approved</span>
          </div>
          <div className="flex-1 h-2 rounded-full bg-graphite-800 overflow-hidden max-w-md">
            <div
              className="h-full bg-primary-500 transition-all"
              style={{ width: `${(approvedCount / totalPhrases) * 100}%` }}
            />
          </div>
          <button
            type="button"
            onClick={handleDownload}
            disabled={!hasAtLeastOne}
            className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-lg font-bold transition-colors ${
              !hasAtLeastOne
                ? "bg-graphite-800 text-gray-500 cursor-not-allowed"
                : allApproved
                ? "bg-emerald-500 text-graphite-950 hover:bg-emerald-400"
                : "bg-primary-500 text-white hover:bg-primary-400"
            }`}
            title={allApproved ? "Download final bundle" : "Download partial bundle (includes unapproved takes)"}
          >
            <Download className="w-4 h-4" />
            Download bundle ({recordedCount}/{totalPhrases})
          </button>
          <button
            type="button"
            onClick={handleClear}
            className="inline-flex items-center gap-2 px-3 py-2.5 rounded-lg text-gray-500 hover:text-red-400 hover:bg-red-500/5 transition-colors"
            title="Clear all saved recordings for this clip"
            aria-label="Clear all saved recordings for this clip"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </section>

      {qa && (
        <section className="max-w-4xl mx-auto px-6 pb-5">
          {missing.length > 0 && (
            <div
              role="alert"
              data-testid="missing-archived"
              className="mb-4 flex items-start gap-2 rounded-lg border border-amber-500/60 bg-amber-500/10 px-3 py-2 text-sm text-amber-200"
            >
              <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
              <span>
                {missing.length === archived.length
                  ? `None of the ${archived.length} archived phrases has a take in this browser.`
                  : `${missing.length} archived phrase${missing.length === 1 ? "" : "s"} have no take in this browser (${missing.join(", ")}).`}{" "}
                «Download bundle» lists them in its manifest pointing at
                their existing files in <code className="font-mono">picturelock/voiceover/{SCRIPT.id}/</code>{" "}
                without carrying them: unzip the bundle over that folder so they
                stay referenced (mix-audio stops if one is missing).
              </span>
            </div>
          )}
          <div role="tablist" className="flex gap-2 border-b border-graphite-800">
            <TabButton active={tab === "record"} onClick={() => setTab("record")} testId="tab-record">
              <Mic className="w-4 h-4" /> Por grabar ({toRecord.length})
            </TabButton>
            <TabButton active={tab === "archived"} onClick={() => setTab("archived")} testId="tab-archived">
              <Archive className="w-4 h-4" /> Archivadas ({archived.length})
            </TabButton>
          </div>
          {qa.unknownIds.length > 0 && (
            <p className="mt-2 text-xs text-amber-400">
              QA file lists phrase(s) not in this script: {qa.unknownIds.join(", ")}
            </p>
          )}
        </section>
      )}

      <section className="max-w-4xl mx-auto px-6 pb-24 space-y-5">
        {/* Every card stays mounted (the inactive tab is only hidden) so each
            restores its take from IndexedDB and the bundle carries them all. */}
        {SCRIPT.phrases.map((phrase) => {
          const isArchived = archivedIds.has(phrase.id);
          const visible = !qa || (tab === "archived") === isArchived;
          return (
            <div key={phrase.id} hidden={!visible} data-phrase-id={phrase.id}>
              <PhraseCard
                phrase={phrase}
                clipId={SCRIPT.id}
                onChange={onPhraseChange}
                qaReason={qa?.redo.get(phrase.id) ?? null}
                archived={isArchived}
                onUnarchive={onUnarchive}
              />
            </div>
          );
        })}
      </section>

      <footer className="border-t border-graphite-800">
        <div className="max-w-4xl mx-auto px-6 py-10 text-sm text-gray-500">
          <p className="mb-2">
            <strong className="text-gray-300">Next step:</strong> save the
            downloaded zip into{" "}
            <code className="text-primary-300 font-mono">
              picturelock/voiceover/{SCRIPT.id}/
            </code>{" "}
            (unzipped), then run:
          </p>
          <pre className="bg-graphite-900 border border-graphite-700 rounded-lg p-3 font-mono text-xs text-emerald-200 overflow-x-auto">
{`cd picturelock
uv run picturelock mix-audio \\
  --video ./build/trimmed.mp4 \\
  --voiceover ./voiceover/${SCRIPT.id} \\
  --output ./build/final.mp4`}
          </pre>
        </div>
      </footer>
    </div>
  );
}

function TabButton({ active, onClick, testId, children }) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      data-testid={testId}
      onClick={onClick}
      className={`-mb-px inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
        active
          ? "border-primary-400 text-white"
          : "border-transparent text-gray-500 hover:text-gray-300"
      }`}
    >
      {children}
    </button>
  );
}

// «Sacar de archivadas» is a per-browser choice: remembered in localStorage,
// and the page still works when storage is blocked.
function readIdSet(key) {
  try {
    const raw = window.localStorage.getItem(key);
    return new Set(raw ? JSON.parse(raw).map(Number) : []);
  } catch {
    return new Set();
  }
}

function writeIdSet(key, set) {
  try {
    window.localStorage.setItem(key, JSON.stringify([...set]));
  } catch (err) {
    console.warn("[VoiceoverRecorder] could not remember unarchived phrases:", err);
  }
}

