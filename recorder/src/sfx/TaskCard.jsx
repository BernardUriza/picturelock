import { useEffect, useRef, useState } from "react";
import { Check, Mic, Play, Square, Trash2, X, AlertTriangle, Loader2 } from "lucide-react";

import useTakeRecorder from "../shared/useTakeRecorder";
import { decodeTake } from "./audio";
import { DEFAULT_TAKES } from "./sessions-registry";
import { saveTake, deleteTake } from "./storage";
import { LevelMeter, Waveform } from "./meters";

// Foley needs the raw mic: the browser's voice DSP (echo cancellation, noise
// suppression, auto gain) smears or swallows short transients.
const FOLEY_AUDIO = {
  echoCancellation: false,
  noiseSuppression: false,
  autoGainControl: false,
  channelCount: 1,
};
const FOLEY_MIME = ["audio/webm;codecs=opus", "audio/webm"];

export default function TaskCard({ sessionId, task, takes, onUpsert, onRemove }) {
  const recorder = useTakeRecorder({ audio: FOLEY_AUDIO, mimeTypes: FOLEY_MIME, meter: true });
  const [processing, setProcessing] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const handledBlob = useRef(null);

  const wanted = task.takes ?? DEFAULT_TAKES;
  const kept = takes.filter((t) => t.status === "keep").length;
  const done = kept >= wanted;
  const isRecording = recorder.status === "recording";
  const nextTake = takes.reduce((m, t) => Math.max(m, t.take), 0) + 1;

  // Auto-stop at the task's max length (hands are busy doing the sound).
  useEffect(() => {
    if (isRecording && task.maxSeconds && recorder.duration >= task.maxSeconds) recorder.stop();
  }, [isRecording, recorder, task.maxSeconds]);

  // A finished take: convert to WAV, persist immediately, hand to the page.
  useEffect(() => {
    if (recorder.status !== "ready" || !recorder.blob) return;
    if (handledBlob.current === recorder.blob) return;
    handledBlob.current = recorder.blob;
    const blob = recorder.blob;
    const base = {
      sessionId,
      taskId: task.id,
      take: nextTake,
      status: "pending",
      blob,
      mimeType: blob.type,
      livePeak: recorder.hotPeak,
    };
    setProcessing(true);
    setSaveError(null);
    decodeTake(blob)
      .then((analysis) => ({ ...base, ...analysis }))
      .catch((err) => ({ ...base, wav: null, decodeError: String(err?.message ?? err) }))
      .then(async (row) => {
        await saveTake(row);
        onUpsert(row);
      })
      .catch((err) => setSaveError(String(err?.message ?? err)))
      .finally(() => {
        setProcessing(false);
        recorder.reset();
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recorder.status, recorder.blob]);

  const setStatus = (row, status) => {
    const next = { ...row, status };
    onUpsert(next);
    saveTake(next).catch((err) => setSaveError(String(err?.message ?? err)));
  };

  const remove = (row) => {
    onRemove(row);
    deleteTake(sessionId, task.id, row.take).catch((err) => setSaveError(String(err?.message ?? err)));
  };

  return (
    <article
      data-testid={`task-${task.id}`}
      className={`rounded-2xl border p-6 transition-colors ${
        done ? "border-emerald-500/50 bg-emerald-500/5" : "border-graphite-700 bg-graphite-900/60"
      }`}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-3 mb-3">
        <div>
          <h2 className="text-xl font-bold text-white">{task.title}</h2>
          <code className="font-mono text-xs text-primary-300">{task.id}</code>
        </div>
        <div className="font-mono text-sm">
          <span className={done ? "text-emerald-300 font-bold" : "text-primary-300 font-bold"}>{kept}</span>
          <span className="text-graphite-400">/{wanted} conservadas</span>
        </div>
      </header>

      <ol className="list-decimal pl-5 space-y-1 text-graphite-200 mb-4">
        {task.instructions.map((line, i) => (
          <li key={i}>{line}</li>
        ))}
      </ol>
      {task.maxSeconds && (
        <p className="text-xs text-graphite-400 mb-4">
          La toma se detiene sola a los {task.maxSeconds} s.
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3 mb-4">
        {!isRecording ? (
          <button
            type="button"
            onClick={recorder.start}
            disabled={processing || recorder.starting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-500 text-white font-medium hover:bg-primary-400 disabled:opacity-50 transition-colors"
          >
            {processing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Mic className="w-4 h-4" />}
            {processing ? "Guardando…" : `Grabar toma ${String(nextTake).padStart(2, "0")}`}
          </button>
        ) : (
          <button
            type="button"
            onClick={recorder.stop}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-500 text-white font-medium hover:bg-red-400 animate-pulse transition-colors"
          >
            <Square className="w-4 h-4" /> Detener ({recorder.duration.toFixed(1)} s)
          </button>
        )}
        {done && !isRecording && (
          <span className="inline-flex items-center gap-1 text-xs font-mono uppercase tracking-widest text-emerald-300">
            <Check className="w-3.5 h-3.5" /> lista
          </span>
        )}
      </div>

      {isRecording && (
        <div className="mb-4">
          <LevelMeter level={recorder.level} hotPeak={recorder.hotPeak} />
        </div>
      )}

      {recorder.error && (
        <p className="mb-3 text-sm text-red-400">
          Error de micrófono: {recorder.error.message ?? String(recorder.error)}
        </p>
      )}
      {saveError && <p className="mb-3 text-sm text-red-400">No se pudo guardar: {saveError}</p>}

      {takes.length > 0 && (
        <ul className="space-y-2">
          {[...takes]
            .sort((a, b) => a.take - b.take)
            .map((row) => (
              <TakeRow key={row.take} row={row} onKeep={() => setStatus(row, "keep")} onDiscard={() => setStatus(row, "discard")} onDelete={() => remove(row)} />
            ))}
        </ul>
      )}
    </article>
  );
}

function TakeRow({ row, onKeep, onDiscard, onDelete }) {
  const [url, setUrl] = useState(null);
  const audioRef = useRef(null);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const src = row.wav || row.blob;
    if (!src) return undefined;
    const u = URL.createObjectURL(src);
    setUrl(u);
    return () => {
      if (audioRef.current) audioRef.current.pause();
      URL.revokeObjectURL(u);
    };
  }, [row.wav, row.blob]);

  const play = () => {
    if (!url) return;
    if (audioRef.current) audioRef.current.pause();
    const el = new Audio(url);
    audioRef.current = el;
    setPlaying(true);
    el.onended = () => setPlaying(false);
    el.onerror = () => setPlaying(false);
    el.play().catch(() => setPlaying(false));
  };

  const discarded = row.status === "discard";
  const kept = row.status === "keep";
  return (
    <li
      data-testid={`take-${row.taskId}-${row.take}`}
      data-status={row.status}
      className={`rounded-xl border px-3 py-2 ${
        kept ? "border-emerald-500/40 bg-emerald-500/5" : discarded ? "border-graphite-800 opacity-50" : "border-graphite-700"
      }`}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs font-mono text-graphite-300 mb-2">
        <span className="font-bold text-white">Toma {String(row.take).padStart(2, "0")}</span>
        {Number.isFinite(row.durationSeconds) && <span>{row.durationSeconds.toFixed(2)} s</span>}
        {row.peakDbfs != null && <span>pico {row.peakDbfs.toFixed(1)} dBFS</span>}
        {row.clipped && (
          <span className="inline-flex items-center gap-1 rounded bg-red-500/20 px-1.5 py-0.5 font-bold uppercase text-red-300">
            <AlertTriangle className="w-3 h-3" /> saturada
          </span>
        )}
        {row.wav && row.peakDbfs == null && <span>silencio</span>}
        {row.tooQuiet && !row.clipped && (
          <span className="rounded bg-amber-500/15 px-1.5 py-0.5 uppercase text-amber-300">muy baja</span>
        )}
        {row.decodeError && <span className="text-red-400">no se pudo convertir a WAV: {row.decodeError}</span>}
        <span className="ml-auto uppercase tracking-widest">
          {kept ? <span className="text-emerald-300">conservada</span> : discarded ? "descartada" : "sin revisar"}
        </span>
      </div>
      <Waveform peaks={row.peaks} clipped={row.clipped} />
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" onClick={play} disabled={!url || playing} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-graphite-700 text-white text-sm hover:bg-graphite-600 disabled:opacity-50">
          <Play className="w-3.5 h-3.5" /> {playing ? "Sonando…" : "Escuchar"}
        </button>
        {!kept && (
          <button type="button" onClick={onKeep} disabled={!row.wav} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500 text-graphite-950 text-sm font-bold hover:bg-emerald-400 disabled:opacity-40">
            <Check className="w-3.5 h-3.5" /> Conservar
          </button>
        )}
        {!discarded && (
          <button type="button" onClick={onDiscard} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-graphite-700 text-graphite-300 text-sm hover:bg-graphite-800">
            <X className="w-3.5 h-3.5" /> Descartar
          </button>
        )}
        {discarded && (
          <button type="button" onClick={onDelete} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-graphite-400 text-sm hover:text-red-400 hover:bg-red-500/5" title="Borrar esta toma del navegador">
            <Trash2 className="w-3.5 h-3.5" /> Borrar
          </button>
        )}
      </div>
    </li>
  );
}
