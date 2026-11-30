import { Routes, Route, Navigate, Link } from 'react-router-dom';
import VoiceoverRecorder from './voiceover/VoiceoverRecorder';
import { SCRIPTS, DEFAULT_CLIP } from './voiceover/scripts-registry';
import SfxRecorder from './sfx/SfxRecorder';
import { SESSIONS, DEFAULT_SESSION } from './sfx/sessions-registry';
import StorageWarning from './shared/StorageWarning';

function ClipIndex() {
  return (
    <div className="min-h-screen bg-graphite-950 text-white">
      <div className="max-w-3xl mx-auto px-6 py-16">
        <h1 className="text-4xl font-bold mb-2">videopipe</h1>
        <p className="text-gray-400 mb-8">
          Per-phrase voiceover recorder. Pick a clip to record against, or jump to
          the default.
        </p>
        <ul className="space-y-2">
          {Object.entries(SCRIPTS).map(([id, s]) => (
            <li key={id}>
              <Link
                to={`/voiceover/record/${id}`}
                className="block rounded-lg border border-graphite-700 hover:border-primary-500 px-4 py-3 transition-colors"
              >
                <div className="font-mono text-primary-300">
                  {id}
                  {s.title && <span className="ml-2 font-sans text-gray-200">{s.title}</span>}
                </div>
                <div className="text-sm text-gray-400">
                  {s.phrases.length} phrases · video {s.videoFile} ({s.videoDuration}s)
                </div>
              </Link>
            </li>
          ))}
        </ul>

        <h2 className="text-2xl font-bold mt-12 mb-2">Efectos (foley)</h2>
        <p className="text-gray-400 mb-4">
          Tareas de sonido para grabar en casa; las tomas conservadas se vuelven samples de unborn.
        </p>
        <ul className="space-y-2">
          {Object.entries(SESSIONS).map(([id, s]) => (
            <li key={id}>
              <Link
                to={`/sfx/record/${id}`}
                className="block rounded-lg border border-graphite-700 hover:border-primary-500 px-4 py-3 transition-colors"
              >
                <div className="font-mono text-primary-300">{id}</div>
                <div className="text-sm text-gray-400">
                  {s.title} · {s.tasks.length} efectos
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <>
      <StorageWarning />
      <Routes>
        <Route path="/" element={<ClipIndex />} />
        <Route path="/showcases" element={<Navigate to="/" replace />} />
        <Route path="/voiceover/record" element={<VoiceoverRecorder />} />
        <Route path="/voiceover/record/:clipId" element={<VoiceoverRecorder />} />
        <Route path="/sfx" element={<Navigate to={`/sfx/record/${DEFAULT_SESSION}`} replace />} />
        <Route path="/sfx/record" element={<SfxRecorder />} />
        <Route path="/sfx/record/:sessionId" element={<SfxRecorder />} />
        <Route path="*" element={<Navigate to={`/voiceover/record/${DEFAULT_CLIP}`} replace />} />
      </Routes>
    </>
  );
}
