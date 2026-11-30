import { useEffect, useRef, useState } from "react";
import {
  Mic, Square, Play, RotateCcw, Check, Save, Download, Volume2, Turtle, Undo2, AlertTriangle, Loader2, ArchiveRestore,
} from "lucide-react";
import usePhraseRecorder from "./usePhraseRecorder";
import { loadPhrase, savePhrase } from "./storage";
import {
  EMPTY_SLOTS,
  PERSIST_IDLE,
  beginReRecord,
  persistFailed,
  persistSaved,
  persistSaving,
  restorePrevious,
  takeRecorded,
  takeSaved,
} from "./takeSlots";
import { playPronunciation } from "./tts";

// Pace target (CLAUDE.md hard-learned rule 3): ~2.5 words/sec. A phrase whose
// text needs more than WPS_FLAG words/sec to fit its window is flagged before
// recording, so the budget problem shows up before the take, not after.
const WPS_TARGET = 2.5;
const WPS_FLAG = 2.8;

function countWords(text) {
  return text.split(/\s+/).filter((w) => /[\p{L}\p{N}]/u.test(w)).length;
}

function formatTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "00.0";
  return `${seconds.toFixed(1)}s`;
}

function formatRange(start, end) {
  const fmt = (s) => {
    const m = Math.floor(s / 60);
    const r = Math.floor(s % 60);
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  };
  return `${fmt(start)} – ${fmt(end)}`;
}

/** Object URL for a blob, revoked when the blob changes or the card unmounts. */
function useObjectUrl(blob) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    if (!blob) {
      setUrl(null);
      return undefined;
    }
    const u = URL.createObjectURL(blob);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [blob]);
  return url;
}

export default function PhraseCard({ phrase, clipId, onChange, qaReason = null, archived = false, onUnarchive }) {
  // Two slots: the take shown in the card, and the «take anterior» that stays
  // in IndexedDB while re-recording until a new take is saved (takeSlots.js).
  const [slots, setSlots] = useState(EMPTY_SLOTS);
  const [persist, setPersist] = useState(PERSIST_IDLE);
  const [restoredFromDB, setRestoredFromDB] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const audioRef = useRef(null);
  const saveSeqRef = useRef(0);
  const lastPayloadRef = useRef(null);

  const recorder = usePhraseRecorder();

  const current = slots.current;
  const previous = slots.previous;
  const blob = current?.blob ?? null;
  const duration = current?.duration ?? 0;
  const approved = current?.approved ?? false;
  const url = useObjectUrl(blob);
  const previousUrl = useObjectUrl(previous?.blob ?? null);

  // Write the take to IndexedDB and surface the outcome on the card. Only the
  // latest save drives the indicator; a failure is never swallowed.
  const persistTake = (take) => {
    const payload = {
      blob: take.blob,
      mimeType: take.blob.type,
      duration: take.duration,
      approved: take.approved,
      text: phrase.text,
      start: phrase.start,
      end: phrase.end,
    };
    lastPayloadRef.current = payload;
    const seq = ++saveSeqRef.current;
    setPersist(persistSaving());
    savePhrase(clipId, phrase.id, payload)
      .then(() => {
        // The new take is on disk (same row): the previous take can go now.
        setSlots((s) => takeSaved(s, payload.blob));
        if (seq === saveSeqRef.current) setPersist(persistSaved());
      })
      .catch((err) => {
        console.warn("[PhraseCard] save failed:", err);
        if (seq === saveSeqRef.current) setPersist(persistFailed(err));
      });
  };

  const handleRetrySave = () => {
    const p = lastPayloadRef.current;
    if (!p) return;
    persistTake({ blob: p.blob, duration: p.duration, approved: p.approved });
  };

  // Restore from IndexedDB on mount
  useEffect(() => {
    let cancelled = false;
    loadPhrase(clipId, phrase.id)
      .then((row) => {
        if (cancelled || !row || !row.blob) return;
        const take = {
          blob: row.blob,
          duration: row.duration ?? 0,
          approved: row.approved ?? false,
        };
        setSlots((s) => (s.current || s.previous ? s : { current: take, previous: null }));
        setPersist(persistSaved());
        setRestoredFromDB(true);
        onChange?.({ id: phrase.id, ...take });
      })
      .catch((err) => console.warn("[PhraseCard] restore failed:", err));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clipId, phrase.id]);

  // When the recorder finishes a fresh take, show it + persist it. The
  // previous take stays parked (and in IndexedDB) until this save succeeds.
  useEffect(() => {
    if (recorder.status !== "ready" || !recorder.blob) return;
    if (recorder.blob === blob) return;

    const take = { blob: recorder.blob, duration: recorder.duration, approved: false };
    setSlots((s) => takeRecorded(s, take));
    setRestoredFromDB(false);
    persistTake(take);
    onChange?.({ id: phrase.id, ...take });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recorder.status, recorder.blob]);

  // Stop playback on unmount (object URLs are revoked by useObjectUrl)
  useEffect(
    () => () => {
      if (audioRef.current) audioRef.current.pause();
    },
    [],
  );

  const budget = phrase.end - phrase.start;
  const wordCount = countWords(phrase.text);
  const wps = budget > 0 ? wordCount / budget : Infinity;
  const tooDense = wps > WPS_FLAG;
  const isRecording = recorder.status === "recording";
  const hasRecording = !!blob;
  const overBudget = duration > budget;

  const playUrl = (u) => {
    if (!u) return;
    if (audioRef.current) audioRef.current.pause();
    const audio = new Audio(u);
    audioRef.current = audio;
    setIsPlaying(true);
    audio.onended = () => setIsPlaying(false);
    audio.onerror = () => setIsPlaying(false);
    audio.play().catch(() => setIsPlaying(false));
  };
  const handlePlay = () => playUrl(url);
  const handlePlayPrevious = () => playUrl(previousUrl);

  const stopPlayback = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    setIsPlaying(false);
  };

  // «Re-record» never deletes anything: the stored take stays in IndexedDB
  // (a refresh restores it) and in the card as «take anterior».
  const handleReset = () => {
    stopPlayback();
    saveSeqRef.current++; // ignore any in-flight save of the discarded take
    setSlots((s) => beginReRecord(s));
    setPersist(PERSIST_IDLE);
    setRestoredFromDB(false);
    recorder.reset();
  };

  // «Restore»: the previous take comes back. Re-save it so IndexedDB matches
  // the card even if a new take's save was still in flight.
  const handleRestorePrevious = () => {
    if (!previous) return;
    stopPlayback();
    recorder.reset();
    setSlots((s) => restorePrevious(s));
    setRestoredFromDB(false);
    persistTake(previous);
    onChange?.({ id: phrase.id, ...previous });
  };

  const handleDownloadSingle = () => {
    if (!blob) return;
    const ext = blob.type.includes("ogg") ? "ogg" : "webm";
    const fileName = `phrase-${String(phrase.id).padStart(2, "0")}.${ext}`;
    const downloadUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = downloadUrl;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(downloadUrl);
  };

  const handleApprove = () => {
    if (!current) return;
    const take = { ...current, approved: true };
    setSlots((s) => (s.current ? { ...s, current: { ...s.current, approved: true } } : s));
    persistTake(take);
    onChange?.({ id: phrase.id, ...take });
  };

  return (
    <div
      className={`rounded-2xl border p-6 transition-colors ${
        approved
          ? "border-emerald-500/50 bg-emerald-500/5"
          : "border-graphite-700 bg-graphite-900/60"
      }`}
    >
      <div className="flex items-baseline justify-between gap-3 mb-3">
        <div className="flex items-center gap-3">
          <span
            className={`shrink-0 w-9 h-9 rounded-full border text-sm font-mono font-bold flex items-center justify-center ${
              approved
                ? "bg-emerald-500/20 border-emerald-500/50 text-emerald-300"
                : "bg-primary-500/15 border-primary-500/40 text-primary-200"
            }`}
          >
            {phrase.id}
          </span>
          <span className="font-mono text-xs text-gray-400">
            {formatRange(phrase.start, phrase.end)}
          </span>
          <span className="font-mono text-xs text-gray-500">
            ({budget.toFixed(0)}s budget)
          </span>
          <span
            data-testid="wps-budget"
            className={`font-mono text-xs ${tooDense ? "text-amber-400" : "text-gray-500"}`}
            title={`Pace target ~${WPS_TARGET} words/sec; flagged above ${WPS_FLAG}`}
          >
            {wordCount} words · {wps.toFixed(1)} w/s{tooDense && " · too dense"}
          </span>
          {restoredFromDB && hasRecording && (
            <span className="inline-flex items-center gap-1 text-[10px] uppercase tracking-widest text-primary-300/80">
              <Save className="w-3 h-3" /> restored
            </span>
          )}
        </div>
        {approved && (
          <span className="inline-flex items-center gap-1 text-xs font-mono uppercase tracking-widest text-emerald-300">
            <Check className="w-3.5 h-3.5" /> approved
          </span>
        )}
      </div>

      {phrase.cue && (
        <p className="text-[11px] uppercase tracking-widest text-gray-500 mb-2">
          cue · {phrase.cue}
        </p>
      )}

      <p className="text-base leading-relaxed text-gray-100 mb-3 whitespace-pre-wrap">
        {phrase.text}
      </p>

      {qaReason && (
        <div
          data-testid="qa-reason"
          className="mb-4 rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-sm"
        >
          <p className="text-amber-200">
            <span className="font-mono text-[10px] uppercase tracking-widest text-amber-400 mr-2">
              QA{qaReason.verdict && ` · ${qaReason.verdict}`}
            </span>
            {qaReason.why}
          </p>
          {qaReason.heard && (
            <p className="mt-1 text-xs text-gray-400">
              <span className="text-gray-500">heard:</span> «{qaReason.heard}»
            </p>
          )}
          {qaReason.expected && (
            <p className="text-xs text-gray-400">
              <span className="text-gray-500">expected:</span> «{qaReason.expected}»
            </p>
          )}
        </div>
      )}

      {archived && (
        <div className="flex flex-wrap items-center gap-2" data-testid="archived-controls">
          {hasRecording ? (
            <button
              type="button"
              onClick={handlePlay}
              disabled={isPlaying}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-graphite-700 text-white font-medium hover:bg-graphite-600 disabled:opacity-50 transition-colors"
            >
              <Play className="w-4 h-4" />
              {isPlaying ? "Playing..." : "Play"}
            </button>
          ) : (
            <span className="inline-flex items-center gap-1 text-xs text-amber-400">
              <AlertTriangle className="w-3.5 h-3.5" /> no take in this browser — the bundle will lack it
            </span>
          )}
          <button
            type="button"
            onClick={() => onUnarchive?.(phrase.id)}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-graphite-700 text-gray-300 hover:bg-graphite-800 transition-colors"
          >
            <ArchiveRestore className="w-4 h-4" /> Sacar de archivadas
          </button>
        </div>
      )}

      {!archived && (<>
      {/* Pronunciation helper — hear the English before you record it */}
      <div className="flex flex-wrap items-center gap-2 mb-5">
        <button
          type="button"
          onClick={() => playPronunciation(phrase.id)}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-sky-500/15 border border-sky-500/40 text-sky-200 text-sm font-medium hover:bg-sky-500/25 transition-colors"
          title="Hear this line in the onyx voice"
        >
          <Volume2 className="w-4 h-4" /> Hear it
        </button>
        <button
          type="button"
          onClick={() => playPronunciation(phrase.id, { rate: 0.7 })}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-graphite-700 text-gray-300 text-sm hover:bg-graphite-800 transition-colors"
          title="Hear it slowly (clearer word-by-word)"
        >
          <Turtle className="w-4 h-4" /> Slow
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {!isRecording && !hasRecording && (
          <button
            type="button"
            onClick={recorder.start}
            disabled={recorder.starting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-500 text-white font-medium hover:bg-primary-400 disabled:opacity-50 transition-colors"
          >
            {recorder.starting ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Mic className="w-4 h-4" />
            )}
            {recorder.starting ? "Starting…" : "Record"}
          </button>
        )}

        {isRecording && (
          <button
            type="button"
            onClick={recorder.stop}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-500 text-white font-medium hover:bg-red-400 transition-colors animate-pulse"
          >
            <Square className="w-4 h-4" /> Stop ({formatTime(recorder.duration)})
          </button>
        )}

        {hasRecording && !isRecording && (
          <>
            <button
              type="button"
              onClick={handlePlay}
              disabled={isPlaying}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-graphite-700 text-white font-medium hover:bg-graphite-600 disabled:opacity-50 transition-colors"
            >
              <Play className="w-4 h-4" />
              {isPlaying ? "Playing..." : "Play"}
            </button>
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-graphite-700 text-gray-300 hover:bg-graphite-800 transition-colors"
            >
              <RotateCcw className="w-4 h-4" /> Re-record
            </button>
            <button
              type="button"
              onClick={handleDownloadSingle}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-graphite-700 text-gray-400 hover:text-primary-300 hover:border-primary-500/50 transition-colors"
              title="Download just this take"
              aria-label={`Download phrase ${phrase.id} audio`}
            >
              <Download className="w-4 h-4" />
            </button>
            {!approved && (
              <button
                type="button"
                onClick={handleApprove}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500 text-graphite-950 font-bold hover:bg-emerald-400 transition-colors"
              >
                <Check className="w-4 h-4" /> Approve
              </button>
            )}
          </>
        )}
      </div>

      </>)}

      {recorder.error && (
        <p className="mt-3 text-sm text-red-400">
          Mic error: {recorder.error.message ?? String(recorder.error)}
        </p>
      )}

      {previous && (
        <div
          data-testid="previous-take"
          className="mt-4 flex flex-wrap items-center gap-2 rounded-lg border border-graphite-700 bg-graphite-950/60 px-3 py-2 text-xs text-gray-400"
        >
          <span className="font-mono uppercase tracking-widest text-gray-300">take anterior</span>
          <span className="font-mono">
            {formatTime(previous.duration)}
            {previous.approved && " · approved"} · still in browser storage until a new take is saved
          </span>
          <button
            type="button"
            onClick={handlePlayPrevious}
            disabled={isPlaying}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-graphite-700 text-gray-300 hover:bg-graphite-800 disabled:opacity-50"
          >
            <Play className="w-3 h-3" /> Play
          </button>
          <button
            type="button"
            onClick={handleRestorePrevious}
            disabled={isRecording}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-primary-500/50 text-primary-200 hover:bg-primary-500/10 disabled:opacity-50"
          >
            <Undo2 className="w-3 h-3" /> Restore take anterior
          </button>
        </div>
      )}

      {hasRecording && (
        <p
          className={`mt-3 text-xs font-mono ${
            overBudget ? "text-amber-400" : "text-gray-500"
          }`}
        >
          recorded {formatTime(duration)}
          {overBudget && ` · over budget by ${(duration - budget).toFixed(1)}s`}
          {persist.status === "saving" && (
            <span className="text-gray-500"> · saving to browser storage…</span>
          )}
          {persist.status === "saved" && (
            <span className="text-gray-600"> · saved to browser storage</span>
          )}
        </p>
      )}

      {hasRecording && persist.status === "failed" && (
        <div
          role="alert"
          data-testid="save-failed"
          className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-red-500/60 bg-red-500/10 px-3 py-2 text-sm text-red-300"
        >
          <AlertTriangle className="w-4 h-4" />
          <span>
            NOT saved to browser storage ({persist.error}) — a refresh would lose this take.
          </span>
          <button
            type="button"
            onClick={handleRetrySave}
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-red-500 text-white text-xs font-bold hover:bg-red-400"
          >
            <RotateCcw className="w-3 h-3" /> Retry save
          </button>
        </div>
      )}
    </div>
  );
}
