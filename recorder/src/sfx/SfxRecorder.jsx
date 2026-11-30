import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import JSZip from "jszip";
import { Download, Trash2 } from "lucide-react";

import { SESSIONS, DEFAULT_SESSION, DEFAULT_TAKES } from "./sessions-registry";
import { clearSession, listTakes } from "./storage";
import { buildBundle } from "./bundle";
import TaskCard from "./TaskCard";

export default function SfxRecorder() {
  const { sessionId } = useParams();
  const resolvedId = sessionId && SESSIONS[sessionId] ? sessionId : DEFAULT_SESSION;
  const SESSION = SESSIONS[resolvedId];
  const [rows, setRows] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoaded(false);
    listTakes(SESSION.id)
      .then((all) => {
        if (!cancelled) setRows(all);
      })
      .catch((err) => console.warn("[SfxRecorder] restore failed:", err))
      .finally(() => !cancelled && setLoaded(true));
    return () => {
      cancelled = true;
    };
  }, [SESSION.id]);

  const sameTake = (a, b) => a.taskId === b.taskId && a.take === b.take;
  const onUpsert = useCallback((row) => {
    setRows((prev) => [...prev.filter((r) => !sameTake(r, row)), row]);
  }, []);
  const onRemove = useCallback((row) => {
    setRows((prev) => prev.filter((r) => !sameTake(r, row)));
  }, []);

  const totals = useMemo(() => {
    let wanted = 0;
    let kept = 0;
    for (const t of SESSION.tasks) {
      const w = t.takes ?? DEFAULT_TAKES;
      wanted += w;
      kept += Math.min(w, rows.filter((r) => r.taskId === t.id && r.status === "keep").length);
    }
    return { wanted, kept, exportable: rows.filter((r) => r.status !== "discard" && r.wav).length };
  }, [rows, SESSION]);

  const handleDownload = async () => {
    setExporting(true);
    try {
      const { zipName, files, manifest } = buildBundle(SESSION, rows);
      const zip = new JSZip();
      for (const { path, row } of files) zip.file(path, await row.wav.arrayBuffer());
      zip.file("manifest.json", JSON.stringify(manifest, null, 2));
      const blob = await zip.generateAsync({ type: "blob" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = zipName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } finally {
      setExporting(false);
    }
  };

  const allDone = totals.kept === totals.wanted;

  return (
    <div className="min-h-screen bg-gradient-to-br from-graphite-950 via-graphite-900 to-graphite-950 text-white">
      <header className="sticky top-0 z-30 border-b border-graphite-800 bg-graphite-950/80 backdrop-blur">
        <div className="max-w-4xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-primary-400 animate-pulse" />
            <span className="text-sm font-mono text-graphite-300">grabadora de efectos · {SESSION.id}</span>
          </div>
          <Link to="/" className="text-sm text-graphite-300 hover:text-white transition-colors">
            ← Inicio
          </Link>
        </div>
      </header>

      <section className="max-w-4xl mx-auto px-6 pt-14 pb-8">
        <span className="inline-block text-xs font-mono uppercase tracking-widest text-primary-400 mb-3">
          Foley casero · tomas para unborn
        </span>
        <h1 className="text-4xl md:text-5xl font-bold leading-tight mb-4">{SESSION.title}</h1>
        <p className="text-lg text-graphite-300 max-w-2xl">{SESSION.purpose}</p>

        <div className="mt-6 rounded-xl border border-primary-500/30 bg-primary-500/5 px-5 py-4">
          <h2 className="text-sm font-bold uppercase tracking-widest text-primary-300 mb-2">Antes de grabar</h2>
          <ul className="list-disc pl-5 space-y-1 text-sm text-graphite-200">
            {SESSION.tips.map((tip, i) => (
              <li key={i}>{tip}</li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-graphite-400">
            Cada toma se guarda sola en este navegador en cuanto la detienes. Recargar la página no
            pierde nada.
          </p>
        </div>

        <div className="mt-8 flex flex-wrap items-center gap-4 text-sm">
          <div className="font-mono">
            <span className="text-primary-300 font-bold text-2xl">{totals.kept}</span>
            <span className="text-graphite-400">/{totals.wanted} tomas conservadas</span>
          </div>
          <div className="flex-1 h-2 rounded-full bg-graphite-800 overflow-hidden max-w-md">
            <div className="h-full bg-primary-500 transition-all" style={{ width: `${(totals.kept / totals.wanted) * 100}%` }} />
          </div>
          <button
            type="button"
            onClick={handleDownload}
            disabled={!totals.exportable || exporting}
            className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-lg font-bold transition-colors ${
              !totals.exportable
                ? "bg-graphite-800 text-graphite-500 cursor-not-allowed"
                : allDone
                ? "bg-emerald-500 text-graphite-950 hover:bg-emerald-400"
                : "bg-primary-500 text-white hover:bg-primary-400"
            }`}
            title="Descarga las tomas no descartadas como WAV 48 kHz mono + manifest.json"
          >
            <Download className="w-4 h-4" />
            {exporting ? "Empaquetando…" : `Descargar sfx-${SESSION.id}.zip (${totals.exportable})`}
          </button>
          <button
            type="button"
            onClick={async () => {
              if (!window.confirm("¿Borrar todas las tomas de esta sesión? No se puede deshacer.")) return;
              await clearSession(SESSION.id);
              window.location.reload();
            }}
            className="inline-flex items-center gap-2 px-3 py-2.5 rounded-lg text-graphite-400 hover:text-red-400 hover:bg-red-500/5 transition-colors"
            title="Borrar todas las tomas de esta sesión"
            aria-label="Borrar todas las tomas de esta sesión"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </section>

      <section className="max-w-4xl mx-auto px-6 pb-24 space-y-5">
        {!loaded ? (
          <p className="text-graphite-400">Cargando tomas guardadas…</p>
        ) : (
          SESSION.tasks.map((task) => (
            <TaskCard
              key={task.id}
              sessionId={SESSION.id}
              task={task}
              takes={rows.filter((r) => r.taskId === task.id)}
              onUpsert={onUpsert}
              onRemove={onRemove}
            />
          ))
        )}
      </section>

      <footer className="border-t border-graphite-800">
        <div className="max-w-4xl mx-auto px-6 py-10 text-sm text-graphite-400">
          <p className="mb-2">
            <strong className="text-graphite-200">Siguiente paso:</strong> importa el zip en unborn. Las
            tomas conservadas quedan en <code className="text-primary-300 font-mono">samples/&lt;id&gt;/</code>{" "}
            y cada efecto se usa en un spec como <code className="text-primary-300 font-mono">"voice": "sample:&lt;id&gt;"</code>{" "}
            (una toma distinta en cada golpe, en rotación).
          </p>
          <pre className="bg-graphite-900 border border-graphite-700 rounded-lg p-3 font-mono text-xs text-emerald-200 overflow-x-auto">
{`cd ~/Documents/unborn-songmaker
python cli.py import-sfx ~/Downloads/sfx-${SESSION.id}.zip`}
          </pre>
        </div>
      </footer>
    </div>
  );
}
