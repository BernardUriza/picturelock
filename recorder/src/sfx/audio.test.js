import { test } from "node:test";
import assert from "node:assert/strict";

import { analyzeTake, encodeWav, mixToMono, peakLinear, toDbfs, waveformPeaks } from "./audio.js";

test("encodeWav writes a 48 kHz mono 16-bit PCM header and clamped samples", () => {
  const bytes = encodeWav(Float32Array.from([0, 1, -1, 2, 0.5]), 48000);
  const v = new DataView(bytes.buffer);
  const ascii = (o, n) => String.fromCharCode(...bytes.slice(o, o + n));
  assert.equal(ascii(0, 4), "RIFF");
  assert.equal(ascii(8, 4), "WAVE");
  assert.equal(ascii(36, 4), "data");
  assert.equal(v.getUint32(4, true), bytes.length - 8);
  assert.equal(v.getUint16(20, true), 1); // PCM
  assert.equal(v.getUint16(22, true), 1); // mono
  assert.equal(v.getUint32(24, true), 48000);
  assert.equal(v.getUint16(34, true), 16);
  assert.equal(v.getUint32(40, true), 5 * 2);
  const pcm = [0, 1, 2, 3, 4].map((i) => v.getInt16(44 + i * 2, true));
  assert.deepEqual(pcm, [0, 32767, -32768, 32767, 16384]);
});

test("peak and dBFS", () => {
  assert.equal(peakLinear([Float32Array.from([0.1, -0.5]), Float32Array.from([0.25])]), 0.5);
  assert.ok(Math.abs(toDbfs(0.5) - -6.0206) < 1e-3);
  assert.equal(toDbfs(0), -Infinity);
});

test("mixToMono averages channels", () => {
  const mono = mixToMono([Float32Array.from([1, 0]), Float32Array.from([0, 1])]);
  assert.deepEqual(Array.from(mono), [0.5, 0.5]);
});

test("waveformPeaks returns one 0..1 value per bucket", () => {
  const p = waveformPeaks(Float32Array.from([0, 0.2, 0, -0.9, 0, 0, 0, 0]), 4);
  assert.equal(p.length, 4);
  assert.ok(Math.abs(p[0] - 0.2) < 1e-6);
  assert.ok(Math.abs(p[1] - 0.9) < 1e-6);
  assert.equal(p[3], 0);
});

test("analyzeTake flags clipping and quiet takes", () => {
  const hot = analyzeTake([Float32Array.from([0, 0.999, 0])], 48000);
  assert.equal(hot.clipped, true);
  assert.equal(hot.tooQuiet, false);
  const quiet = analyzeTake([Float32Array.from([0, 0.01, 0])], 48000);
  assert.equal(quiet.clipped, false);
  assert.equal(quiet.tooQuiet, true);
  assert.equal(quiet.peakDbfs, -40);
  const silent = analyzeTake([new Float32Array(480)], 48000);
  assert.equal(silent.peakDbfs, null);
  assert.equal(silent.tooQuiet, true);
  assert.ok(Math.abs(silent.durationSeconds - 0.01) < 1e-9);
  assert.equal(analyzeTake([Float32Array.from([1e-34])], 48000).peakDbfs, null);
});
