/**
 * Pronunciation helper — plays the onyx (Azure OpenAI TTS) renders of each
 * phrase, pre-generated into /public/pronounce/phrase-0N.mp3. Same voice the
 * product uses, so the reference matches the real thing.
 *
 * "Slow" uses HTML5 playbackRate with pitch preserved (clearer word-by-word).
 */

let current = null;

function url(id) {
  return `/pronounce/phrase-${String(id).padStart(2, "0")}.mp3`;
}

export function stopSpeaking() {
  if (current) {
    current.pause();
    current.onended = null;
    current = null;
  }
}

function playUrl(src, rate, onended) {
  stopSpeaking();
  const audio = new Audio(src);
  audio.playbackRate = rate;
  audio.preservesPitch = true;
  audio.mozPreservesPitch = true;
  audio.webkitPreservesPitch = true;
  audio.onended = () => {
    current = null;
    if (onended) onended();
  };
  audio.onerror = () => {
    current = null;
    if (onended) onended();
  };
  current = audio;
  audio.play().catch(() => {
    current = null;
  });
}

/** Play one phrase's onyx render. opts.rate: 1 = normal, 0.7 = slow. */
export function playPronunciation(id, opts = {}) {
  playUrl(url(id), opts.rate ?? 1);
}

/** Play several phrases back-to-back (ids in order). opts.rate as above. */
export function playFullScript(ids, opts = {}) {
  stopSpeaking();
  const rate = opts.rate ?? 1;
  const list = ids.map(url);
  let i = 0;
  const next = () => {
    if (i >= list.length) return;
    const src = list[i++];
    playUrl(src, rate, next);
  };
  next();
}
