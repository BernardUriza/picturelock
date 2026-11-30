import { CHROMEDEBUG } from "./script-chromedebug";
import { PA_01 } from "./script-pa-01";
import { PA_GPT_1 } from "./script-pa-gpt-1";
import { PA_GPT_2 } from "./script-pa-gpt-2";
import { PA_GPT_3 } from "./script-pa-gpt-3";

/**
 * Registry of voiceover scripts keyed by clipId. Used by VoiceoverRecorder
 * to render the correct phrase set based on the URL.
 *
 * Each entry is a product-agnostic example. Add your own clips here as you
 * script them — copy `script-chromedebug.js` as the template.
 */
export const SCRIPTS = {
  "chromedebug": CHROMEDEBUG,
  // Programación Aumentada · Ep. 01 — Bernard's own voice.
  "pa-01": PA_01,
  // Programación Aumentada · Eps. 02–04 — remakes of the «GPT personalizado»
  // series from his personal channel, in his own voice. Key order = index order.
  "pa-gpt-1": PA_GPT_1,
  "pa-gpt-2": PA_GPT_2,
  "pa-gpt-3": PA_GPT_3,
};

export const DEFAULT_CLIP = "chromedebug";
