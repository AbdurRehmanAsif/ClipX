const $ = (s, r = document) => r.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  kids.forEach(k => n.append(k)); return n;
};
const api = async (path, opts) => {
  const r = await fetch('/api' + path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
};
let OPTS = { styles: [], aspects: [] };
const known = new Map(); // project id -> DOM

async function init() {
  OPTS = await api('/options');
  (await api('/projects')).forEach(p => upsert(p));
  setInterval(poll, 1500);
}

async function poll() {
  for (const [id, node] of known) {
    const busy = node.dataset.status === 'queued' || node.dataset.status === 'processing' || node.dataset.rendering === '1';
    if (busy) upsert(await api('/projects/' + id).catch(() => null));
  }
}

$('#urlForm').addEventListener('submit', async e => {
  e.preventDefault(); $('#intakeErr').textContent = '';
  try { upsert(await api('/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: $('#url').value }) })); $('#url').value = ''; }
  catch (err) { $('#intakeErr').textContent = err.message; }
});
$('#file').addEventListener('change', async e => {
  const f = e.target.files[0]; if (!f) return;
  const fd = new FormData(); fd.append('file', f); $('#intakeErr').textContent = '';
  try { upsert(await api('/projects/upload', { method: 'POST', body: fd })); }
  catch (err) { $('#intakeErr').textContent = err.message; }
  e.target.value = '';
});

function upsert(p) {
  if (!p) return;
  let node = known.get(p.id);
  if (!node) {
    node = el('section', { className: 'proj' }); known.set(p.id, node);
    $('#projects').prepend(node);
  }
  node.dataset.status = p.status;
  // don't rebuild clip cards while the user is editing them; just refresh renders
  if (node.dataset.built === p.status + p.clips.length) { p.clips.forEach(c => paintRenders(node, p, c)); return; }
  node.dataset.built = p.status + p.clips.length;
  node.replaceChildren();
  const head = el('div', { className: 'card' });
  head.append(el('h2', { textContent: p.title }));
  if (p.status === 'error') head.append(el('p', { className: 'err', textContent: p.error || 'Something went wrong' }));
  else if (p.status !== 'ready') {
    head.append(el('div', { className: 'muted', textContent: `${p.stage}… ${Math.round(p.progress * 100)}%` }));
    const bar = el('div', { className: 'bar' }, el('i')); bar.firstChild.style.width = p.progress * 100 + '%'; head.append(bar);
  } else head.append(el('div', { className: 'muted', textContent: `${p.clips.length} clips found` }));
  const del = el('button', { className: 'ghost', textContent: 'Remove' });
  del.onclick = async () => { await api('/projects/' + p.id, { method: 'DELETE' }); node.remove(); known.delete(p.id); };
  head.append(del); node.append(head);
  p.clips.forEach(c => node.append(clipCard(p, c)));
}

function clipCard(p, c) {
  const n = $('#clipTpl').content.firstElementChild.cloneNode(true);
  n.dataset.cid = c.id;
  $('.title', n).textContent = c.title; $('.reason', n).textContent = c.reason;
  $('.score', n).textContent = Math.round(c.score);
  const v = $('video', n); v.src = `/api/projects/${p.id}/source#t=${c.start},${c.end}`;
  const s = $('.start', n), e = $('.end', n); s.value = c.start; e.value = c.end;
  $('.preview', n).onclick = () => { v.currentTime = +s.value; v.play(); };
  v.addEventListener('timeupdate', () => { if (v.currentTime >= +e.value) v.pause(); });
  OPTS.styles.forEach(x => $('.style', n).append(new Option(x, x)));
  OPTS.aspects.forEach(x => $('.aspect', n).append(new Option(x, x)));
  $('.render', n).onclick = async ev => {
    const b = ev.target; b.disabled = true;
    try {
      await api(`/projects/${p.id}/clips/${c.id}/render`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ style: $('.style', n).value, aspect: $('.aspect', n).value, framing: $('.framing', n).value,
          captions: $('.caps', n).checked, start: +s.value, end: +e.value }) });
      known.get(p.id).dataset.rendering = '1'; upsert(await api('/projects/' + p.id));
    } catch (err) { alert(err.message); } finally { b.disabled = false; }
  };
  paintRenders(n, p, c);
  return n;
}

function paintRenders(root, p, c) {
  const card = root.matches?.('.clip') ? root : root.querySelector(`.clip[data-cid="${c.id}"]`);
  if (!card) return;
  const box = $('.renders', card); box.replaceChildren();
  let busy = false;
  for (const [rid, r] of Object.entries(c.render).reverse()) {
    const row = el('div', { className: 'rbox' });
    if (r.status === 'rendering') { busy = true; row.append(el('span', { className: 'muted', textContent: `Rendering ${r.aspect} (${r.style})…` })); }
    else if (r.status === 'error') row.append(el('span', { className: 'err', textContent: r.error }));
    else {
      const url = `/api/projects/${p.id}/clips/${c.id}/download/${rid}`;
      row.append(el('span', { className: 'tag', textContent: `${r.aspect} · ${r.style} captions · ${(r.end - r.start).toFixed(0)}s` }),
        el('a', { className: 'dl', href: url, textContent: '⬇ Download' }),
        el('a', { href: url + '?inline=true', target: '_blank', rel: 'noopener', textContent: 'Open' }));
      shareButtons(row, url, c.title);
    }
    box.append(row);
  }
  const node = known.get(p.id); if (node) node.dataset.rendering = busy ? '1' : '';
}

function shareButtons(row, url, title) {
  if (navigator.canShare) {
    const b = el('button', { textContent: '📤 Share…' });
    b.onclick = async () => {
      try {
        const blob = await (await fetch(url)).blob();
        const file = new File([blob], 'clip.mp4', { type: 'video/mp4' });
        if (navigator.canShare({ files: [file] })) await navigator.share({ files: [file], title, text: title });
        else alert('Your browser can’t share files. Download the clip and upload it manually.');
      } catch (e) { if (e.name !== 'AbortError') alert(e.message); }
    };
    row.append(b);
  }
  // Direct platform upload needs per-platform OAuth apps; these open each platform's own upload page.
  [['YouTube Shorts', 'https://studio.youtube.com/'], ['TikTok', 'https://www.tiktok.com/upload'],
   ['Instagram', 'https://www.instagram.com/'], ['X', 'https://x.com/compose/post']]
    .forEach(([n, u]) => row.append(el('a', { href: u, target: '_blank', rel: 'noopener', textContent: n })));
}

init();
