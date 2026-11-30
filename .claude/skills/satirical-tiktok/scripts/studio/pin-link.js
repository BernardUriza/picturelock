async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const desc = (window.ytInitialPlayerResponse && window.ytInitialPlayerResponse.videoDetails && window.ytInitialPlayerResponse.videoDetails.shortDescription) || '';
  const m = desc.match(/▶[^\n]*youtu\.be\/[\w-]+/);
  if (!m) return { error: 'no ▶ line in description' };
  const line = m[0];
  const key = line.slice(2, 40);
  const v = document.querySelector('video'); if (v) v.pause();
  const c = document.querySelector('ytd-comments#comments'); c.scrollIntoView();
  await sleep(3500); if (v) v.pause();
  const threads = [...document.querySelectorAll('ytd-comment-thread-renderer')];
  if (threads.some(t => t.innerText.includes(key))) return { already: true, line };
  const pinned = threads.find(t => /Fijado por/.test(t.innerText) && /@PlusvalíaLeaks/.test(t.innerText));
  const menuItem = re => [...document.querySelectorAll('ytd-menu-service-item-renderer, tp-yt-paper-item')].filter(e => e.offsetParent !== null).find(e => re.test(e.innerText.trim()));
  if (pinned) {
    pinned.querySelector('ytd-menu-renderer button').click(); await sleep(1200);
    const ed = menuItem(/^Editar/i); if (!ed) return { error: 'no Editar' };
    ed.click(); await sleep(1500);
    const root = pinned.querySelector('ytd-commentbox #contenteditable-root'); if (!root) return { error: 'no edit root' };
    root.focus();
    const sel = window.getSelection(); const r = document.createRange(); r.setStart(root, 0); r.collapse(true); sel.removeAllRanges(); sel.addRange(r);
    document.execCommand('insertText', false, line + '\n\n'); await sleep(800);
    const save = [...pinned.querySelectorAll('ytd-commentbox button')].find(b => /^Guardar$/.test(b.innerText.trim()));
    if (!save) return { error: 'no Guardar' };
    save.click(); await sleep(3500); if (v) v.pause();
    return { edited: true, head: document.querySelector('ytd-comment-thread-renderer').innerText.replace(/\s+/g, ' ').slice(0, 120) };
  }
  const box = document.querySelector('ytd-comment-simplebox-renderer'); box.scrollIntoView();
  box.querySelector('#placeholder-area').click(); await sleep(1200);
  const ed = box.querySelector('#contenteditable-root'); ed.focus();
  document.execCommand('insertText', false, line); await sleep(800);
  const submit = [...box.querySelectorAll('button')].find(b => b.innerText.trim() === 'Comentar');
  if (!submit || submit.disabled) return { error: 'submit not ready' };
  submit.click(); await sleep(4000); if (v) v.pause();
  const t = [...document.querySelectorAll('ytd-comment-thread-renderer')].find(t => t.innerText.includes(key));
  if (!t) return { posted: false };
  t.querySelector('ytd-menu-renderer button').click(); await sleep(1200);
  const pin = menuItem(/^Fijar/i); if (!pin) return { posted: true, pinMenu: false };
  pin.click(); await sleep(1500);
  const dlg = [...document.querySelectorAll('yt-confirm-dialog-renderer, tp-yt-paper-dialog')].find(d => d.offsetParent !== null);
  const ok = dlg && [...dlg.querySelectorAll('button')].find(x => x.innerText.trim() === 'Fijar');
  if (ok) ok.click(); await sleep(3000); if (v) v.pause();
  return { posted: true, head: document.querySelector('ytd-comment-thread-renderer').innerText.replace(/\s+/g, ' ').slice(0, 110) };
}
