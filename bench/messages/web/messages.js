/* Messages benchmark UI shared by the Electron and Tauri apps.
   State and layout follow examples/messages (Hemo): the timeline is a Fenwick-backed virtual
   list that starts every row at its estimated height and replaces that with the height layout
   measured, keeping the anchor row still and the tail pinned. */
(() => {
  'use strict';

  const D = window.MESSAGES_DATASET;
  const R = D.rules;
  const SEG = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
  const ENC = new TextEncoder();
  const isMac = /Mac/.test(navigator.platform || navigator.userAgent || '');

  // ---------- text helpers (mirror data.blood) ----------

  function graphemes(s) {
    const out = [];
    for (const g of SEG.segment(s)) out.push(g.segment);
    return out;
  }

  function graphemePrefix(s, limit) {
    let end = 0;
    let n = 0;
    for (const g of SEG.segment(s)) {
      if (n >= limit) break;
      end += g.segment.length;
      n += 1;
    }
    return { end, n };
  }

  function previewOf(text, limit) {
    const { end } = graphemePrefix(text, limit);
    return end < text.length ? text.slice(0, end) + '\u2026' : text;
  }

  const unitCache = new Map();
  function textUnits(body) {
    let u = unitCache.get(body);
    if (u !== undefined) return u;
    u = 0;
    for (const g of SEG.segment(body)) u += ENC.encode(g.segment).length >= 3 ? 2 : 1;
    unitCache.set(body, u);
    return u;
  }

  function wrapWidth(winW, wide) {
    const threadW = wide ? winW - 301 : winW;
    const inner = threadW - 60;
    if (inner < 80) return 80;
    if (inner > R.bubbleInnerMax) return R.bubbleInnerMax;
    return inner;
  }

  function lineCount(units, wrapW) {
    const per = Math.floor(wrapW / R.glyphWidth);
    if (per <= 0) return 1;
    if (units <= per) return 1;
    return Math.floor((units + per - 1) / per);
  }

  function estimateRowH(body, wrapW) {
    return R.rowBase + R.rowLine * lineCount(textUnits(body), wrapW);
  }

  function headerH(wide) {
    return (wide ? 12 : 30) + 40 + 12;
  }

  function timelineH(winH, wide) {
    const h = winH - headerH(wide) - 60 - 2;
    return h < 120 ? 120 : h;
  }

  function pad2(n) { return n < 10 ? '0' + n : '' + n; }
  function fmtTime(mins) { return pad2(Math.floor(mins / 60)) + ':' + pad2(mins % 60); }

  // ---------- Fenwick row heights ----------

  class Rows {
    constructor(heights) {
      let cap = 16;
      while (cap < heights.length + 8) cap *= 2;
      this.cap = cap;
      this.t = new Float64Array(cap + 1);
      this.n = heights.length;
      for (let i = 0; i < heights.length; i++) this._add(i, heights[i]);
    }
    _add(i, d) {
      for (let k = i + 1; k <= this.cap; k += k & -k) this.t[k] += d;
    }
    grow(i) {
      if (i < this.cap) return;
      let cap = this.cap;
      while (cap <= i) cap *= 2;
      const t = new Float64Array(cap + 1);
      for (let k = 1; k <= this.cap; k++) t[k] = this.t[k];
      this.cap = cap;
      this.t = t;
    }
    push(h) {
      this.grow(this.n);
      this._add(this.n, h);
      this.n += 1;
    }
    set(i, h) {
      const old = this.top(i + 1) - this.top(i);
      if (Math.abs(old - h) < 0.005) return false;
      this._add(i, h - old);
      return true;
    }
    top(i) {
      let s = 0;
      for (let k = i; k > 0; k -= k & -k) s += this.t[k];
      return s;
    }
    total() { return this.top(this.n); }
    // Largest row index whose top is <= y.
    seek(y) {
      let idx = 0;
      let sum = 0;
      let bit = 1;
      while (bit * 2 <= this.cap) bit *= 2;
      for (; bit > 0; bit >>= 1) {
        const nxt = idx + bit;
        if (nxt <= this.cap && sum + this.t[nxt] <= y) {
          idx = nxt;
          sum += this.t[nxt];
        }
      }
      if (idx >= this.n) idx = this.n - 1;
      if (idx < 0) idx = 0;
      return { row: idx, top: sum };
    }
    // First row index whose bottom is > y, plus one (VList.shown's end).
    seekUpper(y) {
      const s = this.seek(y);
      return s.row;
    }
  }

  // ---------- per-chat view ----------

  class View {
    constructor(chat, viewH, wrapW) {
      this.wrapW = wrapW;
      this.viewH = viewH;
      this.rows = null;
      this.heights = [];
      this.anchor = { row: 0, within: 0 };
      this.load(chat);
    }
    load(chat) {
      const step = chat.count > R.longThreshold ? R.longStepMinutes : R.shortStepMinutes;
      const endMin = chat.end[0] * 60 + chat.end[1];
      const msgs = [];
      const heights = [];
      for (let i = 0; i < chat.count; i++) {
        const fromMe = i % R.fromMeModulo === 0;
        const author = fromMe ? 'You'
          : (R.directAuthors[String(chat.id)] || R.groupAuthors[Math.floor(i / 2) % R.groupAuthors.length]);
        const back = (chat.count - 1 - i) * step;
        const mins = ((endMin + 1440 - (back % 1440)) % 1440 + 1440) % 1440;
        const body = chat.lines[i % chat.lines.length];
        msgs.push({ id: i + 1, fromMe, author, time: fmtTime(mins), body });
        heights.push(estimateRowH(body, this.wrapW));
      }
      this.msgs = msgs;
      this.heights = heights;
      this.rows = new Rows(heights);
      this.scrollTo(this.rows.total());
    }
    len() { return this.msgs.length; }
    offset() { return this.rows.top(this.anchor.row) + this.anchor.within; }
    maxOffset() { const m = this.rows.total() - this.viewH; return m < 0 ? 0 : m; }
    scrollTo(y) {
      const clamped = y > this.maxOffset() ? this.maxOffset() : y < 0 ? 0 : y;
      const s = this.rows.seek(clamped);
      this.anchor = { row: s.row, within: clamped - s.top };
    }
    atTail() { return this.len() > 0 && this.offset() + this.viewH >= this.rows.total() - 0.5; }
    resizeRow(i, h) {
      const changed = this.rows.set(i, h);
      if (changed) {
        this.heights[i] = h;
        const shrunkAnchor = i === this.anchor.row && this.anchor.within >= h;
        if (shrunkAnchor || this.offset() > this.maxOffset()) this.scrollTo(this.offset());
      }
      return changed;
    }
    push(chat, body, time) {
      const msg = { id: ++state.nextId, fromMe: true, author: 'You', time, body };
      this.msgs.push(msg);
      const h = estimateRowH(body, this.wrapW);
      this.heights.push(h);
      this.rows.push(h);
      this.scrollTo(this.rows.total());
      return msg;
    }
    reflow(chat, wrapW, viewH) {
      const atTail = this.len() === 0 || this.offset() + this.viewH >= this.rows.total() - 0.5;
      const anchor = this.anchor.row;
      const within = this.anchor.within;
      this.wrapW = wrapW;
      this.viewH = viewH;
      if (this.len() === 0) return;
      const heights = new Array(this.len());
      for (let i = 0; i < this.len(); i++) heights[i] = estimateRowH(this.msgs[i].body, wrapW);
      this.heights = heights;
      this.rows = new Rows(heights);
      this.scrollTo(this.rows.total());
      if (!atTail) this.scrollTo(this.rows.top(anchor) + within);
    }
    retune(viewH) {
      const atTail = this.len() > 0 && this.offset() + this.viewH >= this.rows.total() - 0.5;
      this.viewH = viewH;
      if (this.len() === 0) return;
      if (atTail) this.scrollTo(this.rows.total());
      else this.scrollTo(this.offset());
    }
    shown() {
      const off = this.offset();
      const first = this.rows.seek(Math.max(0, off - 240)).row;
      const end = this.len() === 0 ? 0 : this.rows.seek(off + this.viewH + 240).row + 1;
      return { first, end: Math.min(end, this.len()), anchor: this.anchor.row };
    }
  }

  // ---------- state ----------

  const state = {
    chats: D.chats.map((c) => ({
      id: c.id, name: c.name, initials: c.initials, accent: c.accent,
      unread: c.unread, time: c.time, count: c.count, preview: c.preview,
      end: c.end, lines: c.lines, draft: '', clockMin: 0, view: null,
    })),
    current: 0,
    browsing: false,
    query: '',
    matched: [],
    matchCount: 0,
    viewH: 474,
    wrapW: R.bubbleInnerMax,
    nextId: R.firstSentId,
    wide: true,
  };

  function chatMatches(chat, query) {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    if (chat.name.toLowerCase().includes(q)) return true;
    if (chat.preview.toLowerCase().includes(q)) return true;
    if (chat.view) {
      for (const m of chat.view.msgs) if (m.body.toLowerCase().includes(q)) return true;
    }
    return false;
  }

  function refilter() {
    state.matched = state.chats.map((c) => chatMatches(c, state.query));
    state.matchCount = state.matched.reduce((n, hit) => n + (hit ? 1 : 0), 0);
  }

  function ensureLoaded(chat) {
    if (!chat.view) chat.view = new View(chat, state.viewH, state.wrapW);
  }

  // ---------- DOM ----------

  const body = document.body;
  const chatList = document.getElementById('chat-list');
  const chatCount = document.getElementById('chat-count');
  const searchInput = document.getElementById('search');
  const thAvatar = document.getElementById('th-avatar');
  const thName = document.getElementById('th-name');
  const thSub = document.getElementById('th-sub');
  const timeline = document.getElementById('timeline');
  const spacer = document.getElementById('spacer');
  const rowsEl = document.getElementById('rows');
  const input = document.getElementById('input');
  const sendBtn = document.getElementById('send');
  const topBtn = document.getElementById('top-btn');
  const latestBtn = document.getElementById('latest-btn');
  const backBtn = document.getElementById('back');

  let mounted = new Map();
  let renderQueued = false;
  let resizing = false;

  function cur() {
    const c = state.chats[state.current];
    return c && c.view ? c.view : null;
  }

  function renderSidebar() {
    chatList.textContent = '';
    chatCount.textContent = String(state.chats.length);
    for (let i = 0; i < state.chats.length; i++) {
      if (!state.matched[i]) continue;
      const c = state.chats[i];
      const row = document.createElement('div');
      row.className = 'chat-row' + (i === state.current && state.wide ? ' selected' : '');
      row.setAttribute('role', 'listitem');
      row.dataset.id = String(c.id);
      const av = document.createElement('div');
      av.className = 'avatar';
      av.style.background = c.accent;
      av.textContent = c.initials;
      const meta = document.createElement('div');
      meta.className = 'chat-meta';
      const top = document.createElement('div');
      top.className = 'chat-top';
      const name = document.createElement('div');
      name.className = 'chat-name';
      name.textContent = c.name;
      const time = document.createElement('div');
      time.className = 'chat-time';
      time.textContent = c.time;
      top.append(name, time);
      const bottom = document.createElement('div');
      bottom.className = 'chat-bottom';
      const prev = document.createElement('div');
      prev.className = 'chat-preview';
      prev.textContent = c.preview;
      bottom.append(prev);
      if (c.unread > 0) {
        const badge = document.createElement('div');
        badge.className = 'unread';
        badge.textContent = String(c.unread);
        bottom.append(badge);
      }
      meta.append(top, bottom);
      row.append(av, meta);
      row.addEventListener('click', () => openChat(i));
      chatList.append(row);
    }
    if (state.matchCount === 0) {
      const empty = document.createElement('div');
      empty.className = 'chat-empty';
      empty.textContent = 'No matching chats';
      chatList.append(empty);
    }
  }

  function renderHeader() {
    const c = state.chats[state.current];
    thAvatar.style.background = c.accent;
    thAvatar.textContent = c.initials;
    thName.textContent = c.name;
    thSub.textContent = c.count === 1 ? '1 message' : c.count + ' messages';
    input.placeholder = 'Message ' + c.name;
    if (input.value !== c.draft) input.value = c.draft;
  }

  function renderModes() {
    body.classList.toggle('wide', state.wide);
    body.classList.toggle('narrow', !state.wide);
    body.classList.toggle('browsing', state.browsing);
    body.classList.toggle('mac', isMac);
  }

  function makeRow(m) {
    const node = document.createElement('div');
    node.className = 'msg-row ' + (m.fromMe ? 'me' : 'them');
    node.dataset.id = String(m.id);
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    const meta = document.createElement('div');
    meta.className = 'meta';
    if (!m.fromMe) {
      const author = document.createElement('span');
      author.className = 'author';
      author.textContent = m.author;
      meta.append(author);
    }
    const time = document.createElement('span');
    time.className = 'time';
    time.textContent = m.time;
    meta.append(time);
    const bodyEl = document.createElement('div');
    bodyEl.className = 'body';
    bodyEl.textContent = m.body;
    bubble.append(meta, bodyEl);
    node.append(bubble);
    return node;
  }

  function placeRows(v) {
    for (const [i, node] of mounted) node.style.top = v.rows.top(i) + 'px';
  }

  function syncMeasured(v) {
    const atTail = v.atTail();
    let changed = false;
    for (const [i, node] of mounted) {
      const h = node.getBoundingClientRect().height;
      if (v.resizeRow(i, h)) changed = true;
    }
    if (changed && atTail) v.scrollTo(v.rows.total());
    return changed;
  }

  function applyScroll(v) {
    spacer.style.height = v.rows.total() + 'px';
    if (timeline.clientHeight === 0) return;
    const want = v.offset();
    timeline.scrollTop = want;
    if (Math.abs(timeline.scrollTop - want) > 0.01) v.scrollTo(timeline.scrollTop);
  }

  function mountRange(v) {
    const { first, end } = v.shown();
    for (const [i, node] of mounted) {
      if (i < first || i >= end) {
        node.remove();
        mounted.delete(i);
      }
    }
    for (let i = first; i < end; i++) {
      let node = mounted.get(i);
      if (!node) {
        node = makeRow(v.msgs[i]);
        mounted.set(i, node);
        rowsEl.append(node);
      }
      node.style.top = v.rows.top(i) + 'px';
    }
  }

  function render() {
    renderQueued = false;
    const v = cur();
    if (!v) return;
    if (!state.wide && state.browsing) return;
    mountRange(v);
    let changed = syncMeasured(v);
    for (let pass = 0; pass < 3 && changed; pass++) {
      mountRange(v);
      changed = syncMeasured(v);
    }
    placeRows(v);
    applyScroll(v);
  }

  function scheduleRender() {
    if (renderQueued) return;
    renderQueued = true;
    requestAnimationFrame(render);
  }

  // ---------- actions ----------

  function openChat(idx) {
    if (idx < 0 || idx >= state.chats.length) return;
    if (state.current !== idx) {
      state.current = idx;
      input.value = state.chats[idx].draft;
    }
    state.chats[idx].unread = 0;
    ensureLoaded(state.chats[idx]);
    state.browsing = false;
    mounted.clear();
    rowsEl.textContent = '';
    renderModes();
    renderHeader();
    renderSidebar();
    render();
  }

  function sendMessage() {
    const text = input.value.trim();
    if (!text) return;
    const idx = state.current;
    const chat = state.chats[idx];
    ensureLoaded(chat);
    const v = chat.view;
    if (chat.clockMin === 0) chat.clockMin = chat.end[0] * 60 + chat.end[1];
    chat.clockMin = (chat.clockMin + 1) % 1440;
    const time = fmtTime(chat.clockMin);
    v.push(chat, text, time);
    chat.count = v.len();
    chat.time = time;
    chat.preview = previewOf(text, R.sendPreviewGraphemes);
    chat.draft = '';
    input.value = '';
    refilter();
    renderHeader();
    renderSidebar();
    render();
  }

  function onResize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    const wide = w >= 600;
    const viewH = timelineH(h, wide);
    const wrapW = wrapWidth(w, wide);
    const widthChanged = wrapW !== state.wrapW;
    const heightChanged = viewH !== state.viewH;
    state.wide = wide;
    if (!widthChanged && !heightChanged) {
      renderModes();
      return;
    }
    resizing = true;
    state.viewH = viewH;
    state.wrapW = wrapW;
    for (const chat of state.chats) {
      if (!chat.view) continue;
      if (widthChanged) chat.view.reflow(chat, wrapW, viewH);
      else if (heightChanged) chat.view.retune(viewH);
    }
    renderModes();
    renderSidebar();
    render();
    requestAnimationFrame(() => { resizing = false; });
  }

  // ---------- events ----------

  searchInput.addEventListener('input', () => {
    state.query = searchInput.value;
    refilter();
    renderSidebar();
  });
  input.addEventListener('input', () => {
    const c = state.chats[state.current];
    if (c) c.draft = input.value;
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      sendMessage();
    }
  });
  sendBtn.addEventListener('click', sendMessage);
  topBtn.addEventListener('click', () => {
    const v = cur();
    if (!v) return;
    v.scrollTo(0);
    render();
  });
  latestBtn.addEventListener('click', () => {
    const v = cur();
    if (!v) return;
    v.scrollTo(v.rows.total());
    render();
  });
  backBtn.addEventListener('click', () => {
    state.browsing = true;
    renderModes();
    renderSidebar();
  });
  timeline.addEventListener('scroll', () => {
    if (resizing) return;
    const v = cur();
    if (!v) return;
    if (Math.abs(timeline.scrollTop - v.offset()) > 0.01) {
      v.scrollTo(timeline.scrollTop);
      scheduleRender();
    }
  });
  // One wheel event is one 200 px jump (SPEC: 200 pt per step, no easing).
  // The runner sends one event per step on macOS/Windows and one X11 notch per
  // step on Linux; normalising here makes Electron and Tauri move identically
  // and jump instead of animating a notch over ~100-200 ms.
  timeline.addEventListener('wheel', (e) => {
    const v = cur();
    if (!v) return;
    e.preventDefault();
    const dir = e.deltaY > 0 ? 1 : (e.deltaY < 0 ? -1 : 0);
    if (!dir) return;
    v.scrollTo(v.offset() + dir * 200);
    render();
  }, { passive: false });
  window.addEventListener('resize', onResize);

  // ---------- init ----------

  ensureLoaded(state.chats[0]);
  refilter();
  renderModes();
  renderHeader();
  renderSidebar();
  onResize();
  render();

  window.__messages = { state, render };
})();
