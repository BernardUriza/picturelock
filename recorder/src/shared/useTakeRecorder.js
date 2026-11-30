import { useCallback, useEffect, useRef, useState } from "react";
import { guardedStart } from "./startGuard";

/**
 * One-take-at-a-time MediaRecorder hook, shared by the voiceover recorder
 * (one take per phrase) and the sfx recorder (N takes per task). Each caller
 * gets its own record / stop / replay / re-record lifecycle.
 *
 *   const r = useTakeRecorder();
 *   r.start();   // begin capturing audio
 *   r.stop();    // finalize the blob
 *   r.play();    // play back the captured blob
 *   r.reset();   // discard and start over
 *
 * Options (all optional; the defaults are exactly the voiceover behaviour):
 *   audio      getUserMedia audio constraints (default `true`). Foley wants
 *              echoCancellation/noiseSuppression/autoGainControl OFF — those
 *              DSP stages eat transients.
 *   mimeTypes  preferred MediaRecorder types, first supported wins
 *              (default: the browser's choice).
 *   meter      when true, a live peak meter runs while recording.
 *
 * State:
 *   r.status   "idle" | "recording" | "ready" | "playing"
 *   r.starting boolean         (true while start() awaits the mic — disable Record)
 *   r.blob     Blob | null
 *   r.url      string | null   (object URL for the blob, audio src)
 *   r.error    Error | null
 *   r.duration number          (recording duration in seconds, updated live)
 *   r.level    number          (meter only: live peak, linear 0..1)
 *   r.hotPeak  number          (meter only: highest peak of the current take)
 */
export default function useTakeRecorder({ audio = true, mimeTypes = [], meter = false } = {}) {
  const [status, setStatus] = useState("idle");
  const [blob, setBlob] = useState(null);
  const [url, setUrl] = useState(null);
  const [error, setError] = useState(null);
  const [duration, setDuration] = useState(0);
  const [level, setLevel] = useState(0);
  const [hotPeak, setHotPeak] = useState(0);
  const [starting, setStarting] = useState(false);

  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const startedAtRef = useRef(0);
  const tickerRef = useRef(null);
  const audioRef = useRef(null);
  const streamRef = useRef(null);
  const urlRef = useRef(null);
  const meterRef = useRef(null);
  // MediaRecorder instances whose onstop already ran. The stop() fallback
  // checks THIS take's recorder, not the shared status — otherwise a fallback
  // timer left over from the previous take fires while the NEXT take is
  // recording and kills its stream (a fast re-record within 600 ms).
  const finalizedRef = useRef(new WeakSet());
  // start() is async (getUserMedia) and status only becomes "recording" after
  // the await, so a double click used to open two streams and leak the first
  // (mic left on). This ref makes start() single-flight.
  const isStartingRef = useRef(false);
  const mountedRef = useRef(true);

  // Mirror `url` into a ref so the unmount cleanup can revoke the latest
  // object URL without listing `url` as an effect dependency — otherwise the
  // teardown (which stops the recorder) would re-run on every new take.
  useEffect(() => {
    urlRef.current = url;
  }, [url]);

  const stopTicker = useCallback(() => {
    if (tickerRef.current) {
      clearInterval(tickerRef.current);
      tickerRef.current = null;
    }
  }, []);

  const stopMeter = useCallback(() => {
    const m = meterRef.current;
    if (!m) return;
    cancelAnimationFrame(m.raf);
    m.ctx.close().catch(() => {});
    meterRef.current = null;
    setLevel(0);
  }, []);

  // Release the mic. MUST be called on every finalize path (onstop, the stop()
  // fallback, unmount) — leaving a track live keeps the OS mic indicator on
  // and holds the device. The stream lives in a ref so all paths can reach it.
  const stopStream = useCallback(() => {
    stopMeter();
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, [stopMeter]);

  useEffect(() => {
    // Re-set on (re)mount: StrictMode runs mount → cleanup → mount in dev.
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      stopTicker();
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        try {
          recorderRef.current.stop();
        } catch (_) { /* noop */ }
      }
      stopStream();
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    };
  }, [stopTicker, stopStream]);

  const startMeter = useCallback((stream) => {
    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const m = { ctx, raf: 0, hot: 0 };
    const tick = () => {
      analyser.getFloatTimeDomainData(buf);
      let peak = 0;
      for (let i = 0; i < buf.length; i++) {
        const v = Math.abs(buf[i]);
        if (v > peak) peak = v;
      }
      setLevel(peak);
      if (peak > m.hot) {
        m.hot = peak;
        setHotPeak(peak);
      }
      m.raf = requestAnimationFrame(tick);
    };
    m.raf = requestAnimationFrame(tick);
    meterRef.current = m;
  }, []);

  const start = useCallback(
    () =>
      guardedStart(
        isStartingRef,
        async () => {
          // Already capturing: a second start() must not open another stream.
          if (recorderRef.current && recorderRef.current.state === "recording") return;
          setError(null);
          let stream = null;
          try {
            stream = await navigator.mediaDevices.getUserMedia({ audio });
            // Unmounted while the permission prompt was open: release and bail.
            if (!mountedRef.current) {
              stream.getTracks().forEach((t) => t.stop());
              return;
            }
            // Defensive: never orphan a previous stream by overwriting the ref.
            if (streamRef.current && streamRef.current !== stream) stopStream();
            streamRef.current = stream;
            const mimeType = mimeTypes.find(
              (t) => typeof MediaRecorder.isTypeSupported === "function" && MediaRecorder.isTypeSupported(t),
            );
            const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
            chunksRef.current = [];

            recorder.ondataavailable = (e) => {
              if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
            };
            recorder.onstop = () => {
              finalizedRef.current.add(recorder);
              const finalBlob = new Blob(chunksRef.current, {
                type: recorder.mimeType || "audio/webm",
              });
              setBlob(finalBlob);
              setUrl((prev) => {
                if (prev) URL.revokeObjectURL(prev);
                return URL.createObjectURL(finalBlob);
              });
              setStatus("ready");
              stopStream();
              stopTicker();
            };

            recorderRef.current = recorder;
            startedAtRef.current = performance.now();
            setDuration(0);
            setHotPeak(0);
            tickerRef.current = setInterval(() => {
              setDuration((performance.now() - startedAtRef.current) / 1000);
            }, 100);

            if (meter) startMeter(stream);
            recorder.start();
            setStatus("recording");
          } catch (err) {
            stopTicker();
            stopStream();
            // A stream obtained but not yet in the ref (should not happen) still gets released.
            if (stream) stream.getTracks().forEach((t) => t.stop());
            setError(err);
            setStatus("idle");
          }
        },
        (v) => {
          if (mountedRef.current) setStarting(v);
        },
      ),
    // `audio`/`mimeTypes` are read at call time; callers pass stable literals.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [stopTicker, stopStream, startMeter, meter],
  );

  const stop = useCallback(() => {
    stopTicker();

    const rec = recorderRef.current;
    if (!rec) {
      setStatus("idle");
      return;
    }

    if (rec.state === "recording") {
      try {
        rec.stop();
      } catch (err) {
        console.warn("[useTakeRecorder] rec.stop() threw:", err);
      }
    }

    // Fallback in case onstop doesn't fire within 600ms — force the UI
    // out of "recording" and rebuild the blob from whatever chunks we have.
    // onstop is also where the mic normally gets released, so if it never
    // fired we MUST release the stream here too or the mic stays live.
    setTimeout(() => {
      if (recorderRef.current !== rec || finalizedRef.current.has(rec)) return;
      setStatus((current) => {
        if (current !== "recording") return current;
        stopStream();
        const finalBlob = new Blob(chunksRef.current, { type: "audio/webm" });
        if (finalBlob.size > 0) {
          setBlob(finalBlob);
          setUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return URL.createObjectURL(finalBlob);
          });
          return "ready";
        }
        return "idle";
      });
    }, 600);
  }, [stopTicker, stopStream]);

  const play = useCallback(() => {
    if (!url) return;
    if (audioRef.current) audioRef.current.pause();
    const el = new Audio(url);
    audioRef.current = el;
    setStatus("playing");
    el.onended = () => setStatus("ready");
    el.onerror = () => setStatus("ready");
    el.play().catch(() => setStatus("ready"));
  }, [url]);

  const reset = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (url) URL.revokeObjectURL(url);
    setBlob(null);
    setUrl(null);
    setDuration(0);
    setHotPeak(0);
    setStatus("idle");
  }, [url]);

  return { status, starting, blob, url, error, duration, level, hotPeak, start, stop, play, reset };
}
