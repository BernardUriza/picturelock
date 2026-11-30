/**
 * Audio helpers for the sfx recorder. Everything except `decodeTake` is
 * pure (typed arrays in, numbers / bytes out) so it runs under `node --test`.
 *
 * unborn wants WAV, so every take is converted in the browser right after it
 * is recorded: decoded at 48 kHz, downmixed to mono, written as 16-bit PCM.
 */

export const SFX_SAMPLE_RATE = 48000;
/** At or above this peak a take is flagged as clipped (≈ -0.3 dBFS). */
export const CLIP_THRESHOLD_DB = -0.3;
/** Below this peak a take is flagged as too quiet to be useful. */
export const QUIET_THRESHOLD_DB = -30;
/** Below this the take is digital silence (codec noise reads as ~-670 dBFS). */
export const SILENCE_DB = -120;

/** Highest absolute sample value across all channels (linear, 0..∞). */
export function peakLinear(channels) {
  let peak = 0;
  for (const ch of channels) {
    for (let i = 0; i < ch.length; i++) {
      const v = Math.abs(ch[i]);
      if (v > peak) peak = v;
    }
  }
  return peak;
}

/** Linear amplitude → dBFS. Silence is -Infinity (JSON-safe callers round it). */
export function toDbfs(linear) {
  return linear > 0 ? 20 * Math.log10(linear) : -Infinity;
}

/** Average N channels into one. One channel is returned as-is. */
export function mixToMono(channels) {
  if (channels.length === 1) return channels[0];
  const n = Math.min(...channels.map((c) => c.length));
  const out = new Float32Array(n);
  for (const ch of channels) {
    for (let i = 0; i < n; i++) out[i] += ch[i] / channels.length;
  }
  return out;
}

/** 16-bit PCM mono WAV bytes for `samples` (floats, clamped to -1..1). */
export function encodeWav(samples, sampleRate = SFX_SAMPLE_RATE) {
  const bytesPerSample = 2;
  const dataSize = samples.length * bytesPerSample;
  const buf = new ArrayBuffer(44 + dataSize);
  const v = new DataView(buf);
  const ascii = (off, s) => {
    for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i));
  };
  ascii(0, "RIFF");
  v.setUint32(4, 36 + dataSize, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  v.setUint32(16, 16, true); // fmt chunk size
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // mono
  v.setUint32(24, sampleRate, true);
  v.setUint32(28, sampleRate * bytesPerSample, true); // byte rate
  v.setUint16(32, bytesPerSample, true); // block align
  v.setUint16(34, 16, true); // bits per sample
  ascii(36, "data");
  v.setUint32(40, dataSize, true);
  let off = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(off, s < 0 ? Math.round(s * 0x8000) : Math.round(s * 0x7fff), true);
    off += 2;
  }
  return new Uint8Array(buf);
}

/** `buckets` max-abs values (0..1) for drawing a waveform. */
export function waveformPeaks(samples, buckets = 120) {
  const out = new Array(buckets).fill(0);
  if (!samples.length) return out;
  const size = samples.length / buckets;
  for (let b = 0; b < buckets; b++) {
    const from = Math.floor(b * size);
    const to = Math.max(from + 1, Math.floor((b + 1) * size));
    let peak = 0;
    for (let i = from; i < to && i < samples.length; i++) {
      const v = Math.abs(samples[i]);
      if (v > peak) peak = v;
    }
    out[b] = Math.min(1, peak);
  }
  return out;
}

/** What the card shows and the manifest records for one take. */
export function analyzeTake(channels, sampleRate = SFX_SAMPLE_RATE) {
  const peak = peakLinear(channels);
  const peakDb = toDbfs(peak);
  const mono = mixToMono(channels);
  return {
    mono,
    durationSeconds: mono.length / sampleRate,
    peakDbfs: peakDb > SILENCE_DB ? Math.round(peakDb * 10) / 10 : null,
    clipped: peakDb >= CLIP_THRESHOLD_DB,
    tooQuiet: !(peakDb > QUIET_THRESHOLD_DB),
    peaks: waveformPeaks(mono),
  };
}

/**
 * Browser only: decode a MediaRecorder blob (webm/ogg/mp4) and turn it into
 * a 48 kHz mono WAV plus its analysis. decodeAudioData on a 48 kHz
 * OfflineAudioContext resamples for us.
 */
export async function decodeTake(blob) {
  const ctx = new OfflineAudioContext(1, 1, SFX_SAMPLE_RATE);
  const audio = await ctx.decodeAudioData(await blob.arrayBuffer());
  const channels = Array.from({ length: audio.numberOfChannels }, (_, c) =>
    audio.getChannelData(c),
  );
  const { mono, ...analysis } = analyzeTake(channels, audio.sampleRate);
  const wav = new Blob([encodeWav(mono, audio.sampleRate)], { type: "audio/wav" });
  return { wav, ...analysis };
}
