/**
 * Script data for clip chromedebug — "Connecting Chrome DevTools (and why it
 * silently fails)" dev tip. Sourced from the hard-won cross-project rule in
 * the global CLAUDE.md (Chrome 136+ --remote-debugging-port rejection).
 *
 * Total runtime: 82s
 * Visual plan (silent screen capture):
 *   0-15   Terminal: launch Chrome with --remote-debugging-port=9222, then an
 *          empty `lsof -iTCP:9222` — the flag is there, the port is not.
 *   15-40  The three diagnostics running side by side (lsof, curl, ls DevToolsActivePort).
 *   40-70  Split: Path A (chrome://inspect toggle + --autoConnect arg) /
 *          Path B (separate profile launch + --browserUrl config).
 *   70-82  Close on the argv line showing the flag present-but-rejected.
 * Pace target: ~2.5 words/sec (comfortable voiceover).
 */
export const CHROMEDEBUG = {
  id: "chromedebug",
  videoFile: "chromedebug-demo.mp4",
  videoDuration: 82,
  phrases: [
    {
      id: 1,
      start: 0,
      end: 15,
      cue: "Terminal — launch Chrome with --remote-debugging-port=9222, then an empty lsof on :9222. Flag present, port silent.",
      text:
        "You add remote-debugging-port nine-two-two-two to Chrome. No error. No warning. And the port never opens. Welcome to Chrome one-thirty-six and up, where the most common way to connect DevTools fails completely silently.",
    },
    {
      id: 2,
      start: 15,
      end: 40,
      cue: "Three diagnostics on screen: lsof -iTCP:9222, curl to /json/version (200 vs 404), ls of DevToolsActivePort.",
      text:
        "Rule number one: diagnose before you kill anything. Don't pkill Chrome, don't relaunch blind. Run three checks. Is anything listening on port nine-two-two-two? Does curl to the json version endpoint return two hundred, or four-oh-four for stale? And is the DevToolsActivePort file fresh? Those three answers tell you whether Chrome bound the port or refused it.",
    },
    {
      id: 3,
      start: 40,
      end: 70,
      cue: "Split screen — Path A: chrome://inspect/#remote-debugging toggle + --autoConnect. Path B: separate Chrome launch with --user-data-dir + --browserUrl config.",
      text:
        "Now, two ways out. Path A keeps your cookies: flip the toggle in chrome-inspect remote-debugging, make sure your MCP server runs with autoConnect, restart, and click Allow on the permission dialog. Path B is scriptable but cookie-free: launch a separate Chrome with the debugging port and a dedicated user-data-dir, then point your MCP config at browser-URL one-twenty-seven dot zero dot zero dot one. Pick by whether you need the logged-in session.",
    },
    {
      id: 4,
      start: 70,
      end: 82,
      cue: "Close — argv listing showing the flag present, with a caption: 'present in argv, rejected at runtime — by design.'",
      text:
        "The key insight: the flag shows up in argv, but Chrome rejected it at runtime, by design. It's security hardening after App-Bound Encryption. Not your bug. Stop retrying variations.",
    },
  ],
};
