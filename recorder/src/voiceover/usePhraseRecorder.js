import useTakeRecorder from "../shared/useTakeRecorder";

/**
 * Per-phrase recorder hook. Each phrase has its own record / stop / replay /
 * re-record lifecycle. The MediaRecorder plumbing lives in
 * ../shared/useTakeRecorder.js (shared with the sfx recorder); with no
 * options it is exactly the original voiceover behaviour — plain
 * `getUserMedia({ audio: true })`, the browser's default container.
 *
 * State: status · blob · url · error · duration — see useTakeRecorder.
 */
export default function usePhraseRecorder() {
  return useTakeRecorder();
}
