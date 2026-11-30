import { toDbfs } from "./audio";

const FLOOR_DB = -60;

function dbToFraction(db) {
  if (!Number.isFinite(db)) return 0;
  return Math.max(0, Math.min(1, (db - FLOOR_DB) / -FLOOR_DB));
}

/** Live input meter while recording: peak bar on a -60..0 dBFS scale. */
export function LevelMeter({ level, hotPeak }) {
  const db = toDbfs(level);
  const hotDb = toDbfs(hotPeak);
  const hot = hotDb >= -1;
  const color = db >= -1 ? "bg-red-500" : db >= -12 ? "bg-amber-400" : "bg-emerald-400";
  return (
    <div className="w-full" data-testid="level-meter">
      <div className="relative h-3 rounded-full bg-graphite-800 overflow-hidden">
        <div className={`h-full ${color} transition-[width] duration-75`} style={{ width: `${dbToFraction(db) * 100}%` }} />
        <div
          className={`absolute top-0 h-full w-0.5 ${hot ? "bg-red-400" : "bg-white/70"}`}
          style={{ left: `${dbToFraction(hotDb) * 100}%` }}
        />
      </div>
      <div className="mt-1 flex justify-between font-mono text-[10px] text-graphite-400">
        <span>-60</span>
        <span>-24</span>
        <span>-12</span>
        <span>-6</span>
        <span>0 dBFS</span>
      </div>
      {hot && (
        <p className="mt-1 text-xs font-bold uppercase tracking-widest text-red-400">
          Saturación: aléjate o hazlo más suave
        </p>
      )}
    </div>
  );
}

/** Static waveform of a finished take from its precomputed peaks (0..1). */
export function Waveform({ peaks, clipped }) {
  const n = peaks?.length || 0;
  if (!n) return <div className="h-12 rounded bg-graphite-800/60" />;
  return (
    <svg
      viewBox={`0 0 ${n} 100`}
      preserveAspectRatio="none"
      className="h-12 w-full rounded bg-graphite-950/70"
      role="img"
      aria-label="forma de onda"
    >
      {peaks.map((p, i) => {
        const h = Math.max(1, p * 96);
        return (
          <rect
            key={i}
            x={i + 0.1}
            width={0.8}
            y={50 - h / 2}
            height={h}
            className={p >= 0.97 ? "fill-red-500" : clipped ? "fill-amber-400" : "fill-primary-400"}
          />
        );
      })}
    </svg>
  );
}
