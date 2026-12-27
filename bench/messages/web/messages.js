/* Messages benchmark UI shared by the Electron and Tauri apps.
   Dataset rules and layout geometry mirror examples/messages (Hemo). */
(() => {
  'use strict';

  const D = window.MESSAGES_DATASET;
  const RULES = D.rules;

  const graphemes = (() => {
    try {
      const seg = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
      return (s) => Array.from(seg.segment(s), (x) => x.segment);
    } catch (_) {
      return (s) => Array.from(s);
    }
  })();

  const pad2 = (n) => (n < 10 ? '0' + n : '' + n);
  const fmtMins = (mins) => {
    const m = ((mins % 1440) + 1440) % 1440;
    return pad2(Math.floor(m / 60)) + ':' + pad2(m % 60);
  };
  function msgTime(i, count, end) {
    const step = count > RULES.longThreshold ? RULES.longStepMinutes : RULES.shortStepMinutes;
    const back = (count - 1 - i) * step;
    return fmtMins(end[0] * 60 + end[1] + 1440 - (back % 1440));
  }
  function bodyOf(chat, i) {
    if (chat.id === 1) return D.engineering[i % D.engineering.length];
    return chat.script[i % chat.script.length];
  }
  function authorOf(chat, i) {
    if (i % RULES.fromMeModulo === 0) return 'You';
    if (chat.direct) return chat.direct;
    return RULES.groupAuthors[Math.floor(i / 2) % RULES.groupAuthors.length];
  }
  function previewOf(text, limit) {
    const g = graphemes(text);
    if (g.length > limit) return g.slice(0, limit).join('') + '…';
    return text;
  }

  const ROW_BASE_H = 43;
  const ROW_LINE_H = 20;
  const GLYPH_W = 6.8;
  const BUBBLE_INNER_MAX = 452;
  const OVERSCAN = 3;

  function wrapWidth() {
    const winW = window.innerWidth;
    const wide = winW >= 600;
    const threadW = wide ? winW - 301 : winW;
    return Math.max(80, Math.min(BUBBLE_INNER_MAX, threadW - 60));
  }
  function estimateRowH(text, wrapW) {
    const n = graphemes(text).length;
    const per = Math.floor(wrapW / GLYPH_W);
    const lines = per <= 0 ? 1 : Math.max(1, Math.ceil(n / per));
    return ROW_BASE_H + ROW_LINE_H * lines;
  }

  class Fenwick {
    constructor(heights) {
      this.n = heights.length;
      this.t = new Float64Array(this.n + 1);
      for (let i = 1; i <= this.n; i++) {
        this.t[i] += heights[i - 1];
        const j = i + (i & -i);
        if (j <= this.n) this.t[j] += this.t[i];
      }
    }
    add(i, delta) {
      for (let k = i + 1; k <= this.n; k += k & -k) this.t[k] += delta;
    }
    prefix(i) {
      let s = 0;
      for (let k = i; k > 0; k -= k & -k) s += this.t[k];
      return s;
    }
    total() { return this.prefix(this.n); }
    lowerBound(target) {
      let idx = 0;
      let bit = 1;
      while ((bit << 1) <= this.n) bit <<= 1;
      let sum = 0;
      for (; bit > 0; bit >>= 1) {
        const next = idx + bit;
        if (next <= this.n && sum + this.t[next] <= target) { idx = next; sum += this.t[next]; }
      }
      return Math.min(idx, this.n - 1);
    }
  }

  const state = {
    chats: D.chats.map((c) => ({
      ...c,
      unread: c.unread,
      preview: c.preview,
      time: c.time,
      lastMinutes: c.end[0] * 60 + c.end[1],
      loaded: null,
      sent: [],
    })),
    current: 0,
    browsing: false,
    query: '',
    nextId: 20000,
  };

  function loadChat(chat) {
    if (chat.loaded) return chat.loaded;
    const msgs = new Array(chat.count);
    for (let i = 0; i < chat.count; i++) {
      msgs[i] = {
        id: i + 1,
        fromMe: i % RULES.fromMeModulo === 0,
        author: authorOf(chat, i),
        time: msgTime(i, chat.count, chat.end),
        body: bodyOf(chat, i),
      };
    }
    chat.loaded = msgs;
    return msgs;
  }

  const el = {
    sidebar: document.getElementById('sidebar'),
    count: document.getElementById('chat-count'),
    search: document.getElementById('search'),
    list: document.getElementById('chat-list'),
    back: document.getElementById('back'),
    thAvatar: document.getElementById('th-avatar'),
    thName: document.getElementById('th-name'),
    thSub: document.getElementById('th-sub'),
    topBtn: document.getElementById('top-btn'),
    latestBtn: document.getElementById('latest-btn'),
    timeline: document.getElementById('timeline'),
    rows: document.getElementById('rows'),
    input: document.getElementById('input'),
    send: document.getElementById('send'),
  };

  const view = { msgs: [], heights: [], fen: null, wrapW: 452, mounted: new Map(), total: 0 };
  let pinBottom = true;

  function makeRow(m) {
    const row = document.createElement('div');
    row.className = 'msg-row ' + (m.fromMe ? 'me' : 'them');
    row.dataset.msgId = String(m.id);
    row.setAttribute('role', 'listitem');
    row.setAttribute('aria-label', (m.fromMe ? 'You' : m.author) + ' ' + m.time + ' ' + m.body);
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    const meta = document.createElement('div');
    meta.className = 'meta';
    if (!m.fromMe) {
      const a = document.createElement('span');
      a.className = 'author';
      a.textContent = m.author;
      meta.appendChild(a);
    }
    const t = document.createElement('span');
    t.className = 'time';
    t.textContent = m.time;
    meta.appendChild(t);
    const body = document.createElement('div');
    body.className = 'body';
    body.textContent = m.body;
    bubble.appendChild(meta);
    bubble.appendChild(body);
    row.appendChild(bubble);
    return row;
  }

  function anchorBottom() {
    if (!pinBottom) return;
    void el.timeline.scrollHeight;
    const target = Math.max(0, view.total - (el.timeline.clientHeight || 1));
    if (Math.abs(el.timeline.scrollTop - target) > 0.5) el.timeline.scrollTop = target;
  }

  function renderSlice() {
    const msgs = view.msgs;
    if (!msgs.length || !view.fen) return;
    const viewH = el.timeline.clientHeight || 1;
    let resized = false;
    for (let pass = 0; pass < 2; pass++) {
      const top = el.timeline.scrollTop;
      const start = Math.max(0, view.fen.lowerBound(top) - OVERSCAN);
      const end = Math.min(msgs.length - 1, view.fen.lowerBound(top + viewH) + OVERSCAN);
      for (const [i, node] of view.mounted) {
        if (i < start || i > end) { node.remove(); view.mounted.delete(i); }
      }
      let changed = false;
      for (let i = start; i <= end; i++) {
        let node = view.mounted.get(i);
        if (!node) {
          node = makeRow(msgs[i]);
          node.style.top = view.fen.prefix(i) + 'px';
          el.rows.appendChild(node);
          view.mounted.set(i, node);
          const h = node.getBoundingClientRect().height;
          if (h > 0 && Math.abs(h - view.heights[i]) > 0.5) {
            const delta = h - view.heights[i];
            view.heights[i] = h;
            view.fen.add(i, delta);
            view.total = view.fen.total();
            el.rows.style.height = view.total + 'px';
            if (!pinBottom && view.fen.prefix(i) < top) el.timeline.scrollTop = Math.max(0, top + delta);
            changed = true;
            resized = true;
          }
        }
      }
      for (const [i, node] of view.mounted) node.style.top = view.fen.prefix(i) + 'px';
      if (!changed) break;
    }
    if (resized) anchorBottom();
  }

  function rebuildLayout(anchorBottom, keepOffset) {
    view.wrapW = wrapWidth();
    pinBottom = anchorBottom;
    const msgs = view.msgs;
    const hs = new Array(msgs.length);
    for (let i = 0; i < msgs.length; i++) hs[i] = estimateRowH(msgs[i].body, view.wrapW);
    view.heights = hs;
    view.fen = new Fenwick(hs);
    view.total = view.fen.total();
    el.rows.style.height = view.total + 'px';
    for (const node of view.mounted.values()) node.remove();
    view.mounted.clear();
    void el.timeline.scrollHeight;
    const viewH = el.timeline.clientHeight || 1;
    if (anchorBottom) el.timeline.scrollTop = Math.max(0, view.total - viewH);
    else el.timeline.scrollTop = Math.min(keepOffset || 0, Math.max(0, view.total - viewH));
    renderSlice();
  }

  let scrollPending = false;
  el.timeline.addEventListener('scroll', () => {
    pinBottom = el.timeline.scrollTop + (el.timeline.clientHeight || 1) >= view.total - 1.5;
    if (scrollPending) return;
    scrollPending = true;
    requestAnimationFrame(() => {
      scrollPending = false;
      renderSlice();
    });
  }, { passive: true });

  function updateNarrow() {
    const narrow = window.innerWidth < 600;
    document.body.classList.toggle('narrow', narrow);
    document.body.classList.toggle('browsing', state.browsing);
  }

  function updateHeader() {
    const chat = state.chats[state.current];
    el.thAvatar.style.background = chat.accent;
    el.thAvatar.textContent = chat.initials;
    el.thName.textContent = chat.name;
    el.thSub.textContent = chat.count === 1 ? '1 message' : chat.count + ' messages';
    el.input.placeholder = 'Message ' + chat.name;
    el.input.setAttribute('aria-label', 'Message ' + chat.name);
  }

  function renderSidebar() {
    const wide = window.innerWidth >= 600;
    el.count.textContent = String(state.chats.length);
    const frag = document.createDocumentFragment();
    let matches = 0;
    state.chats.forEach((chat, idx) => {
      if (!chatMatches(chat, state.query)) return;
      matches += 1;
      const row = document.createElement('div');
      row.className = 'chat-row' + (idx === state.current && wide ? ' selected' : '');
      row.setAttribute('role', 'listitem');
      row.setAttribute('aria-label', chat.name);
      row.dataset.chatId = String(chat.id);
      row.dataset.chatIndex = String(idx);
      const av = document.createElement('div');
      av.className = 'avatar';
      av.style.background = chat.accent;
      av.textContent = chat.initials;
      const meta = document.createElement('div');
      meta.className = 'chat-meta';
      const top = document.createElement('div');
      top.className = 'chat-top';
      const name = document.createElement('div');
      name.className = 'chat-name';
      name.textContent = chat.name;
      const time = document.createElement('div');
      time.className = 'chat-time';
      time.textContent = chat.time;
      top.appendChild(name);
      top.appendChild(time);
      const bottom = document.createElement('div');
      bottom.className = 'chat-bottom';
      const prev = document.createElement('div');
      prev.className = 'chat-preview';
      prev.textContent = chat.preview;
      bottom.appendChild(prev);
      if (chat.unread > 0) {
        const badge = document.createElement('div');
        badge.className = 'unread';
        badge.textContent = String(chat.unread);
        bottom.appendChild(badge);
      }
      meta.appendChild(top);
      meta.appendChild(bottom);
      row.appendChild(av);
      row.appendChild(meta);
      row.addEventListener('click', () => openChat(idx));
      frag.appendChild(row);
    });
    if (matches === 0) {
      const empty = document.createElement('div');
      empty.className = 'chat-empty';
      empty.textContent = 'No matching chats';
      frag.appendChild(empty);
    }
    el.list.replaceChildren(frag);
  }

  function chatMatches(chat, rawQuery) {
    const q = rawQuery.trim();
    if (!q) return true;
    if (q.length > 1 && q[0] === '#') {
      const s = q.slice(1);
      if (/^[0-9]+$/.test(s)) {
        const n = parseInt(s, 10);
        if (n >= 1 && n <= chat.count) return true;
      }
    }
    const lq = q.toLowerCase();
    if (chat.name.toLowerCase().includes(lq)) return true;
    if (chat.preview.toLowerCase().includes(lq)) return true;
    const script = chat.id === 1 ? D.engineering : chat.script;
    if (script.some((t) => t.toLowerCase().includes(lq))) return true;
    if (chat.sent.some((t) => t.toLowerCase().includes(lq))) return true;
    return false;
  }

  function openChat(idx) {
    state.current = idx;
    const chat = state.chats[idx];
    chat.unread = 0;
    state.browsing = true;
    view.msgs = loadChat(chat);
    updateNarrow();
    updateHeader();
    renderSidebar();
    rebuildLayout(true, 0);
  }

  function sendMessage() {
    const text = el.input.value.trim();
    if (!text) return;
    const chat = state.chats[state.current];
    const msgs = loadChat(chat);
    chat.lastMinutes += 3;
    const time = fmtMins(chat.lastMinutes);
    const m = { id: ++state.nextId, fromMe: true, author: 'You', time, body: text };
    msgs.push(m);
    chat.count = msgs.length;
    chat.sent.push(text);
    chat.preview = previewOf(text, 42);
    chat.time = time;
    el.input.value = '';
    updateHeader();
    renderSidebar();
    rebuildLayout(true, 0);
  }

  el.search.addEventListener('input', () => {
    state.query = el.search.value;
    renderSidebar();
  });
  el.back.addEventListener('click', () => {
    state.browsing = false;
    updateNarrow();
    renderSidebar();
  });
  el.topBtn.addEventListener('click', () => {
    pinBottom = false;
    el.timeline.scrollTop = 0;
    renderSlice();
  });
  el.latestBtn.addEventListener('click', () => {
    pinBottom = true;
    anchorBottom();
    renderSlice();
  });
  el.send.addEventListener('click', sendMessage);
  el.input.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') {
      ev.preventDefault();
      sendMessage();
    }
  });

  let lastWrapW = wrapWidth();
  window.addEventListener('resize', () => {
    updateNarrow();
    const w = wrapWidth();
    const atTail = pinBottom || el.timeline.scrollTop + (el.timeline.clientHeight || 1) >= view.total - 1.5;
    if (w !== lastWrapW) {
      lastWrapW = w;
      rebuildLayout(atTail, el.timeline.scrollTop);
    } else {
      if (atTail) { pinBottom = true; anchorBottom(); }
      renderSlice();
    }
    renderSidebar();
  });

  if (/Mac/.test(navigator.platform || navigator.userAgent)) document.body.classList.add('mac');
  document.title = 'Messages';
  updateNarrow();
  renderSidebar();
  view.msgs = loadChat(state.chats[state.current]);
  updateHeader();
  rebuildLayout(true, 0);

  window.__messages = { state, view, openChat, sendMessage, renderSlice };
})();
