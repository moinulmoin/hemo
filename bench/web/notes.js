const store = window.storage || {
  load: () => window.__TAURI__.core.invoke('load'),
  save: data => window.__TAURI__.core.invoke('save', { data })
};
const $ = selector => document.querySelector(selector);
const search = $('input'), note = $('textarea'), statusText = $('output');
let notes, current = 0;
const title = i => notes[i].split('\n', 1)[0].trim() || `Note ${String(i+1).padStart(4, '0')}`;

function list() {
  const query = search.value.toLowerCase();
  const fragment = document.createDocumentFragment();
  notes.forEach((body, i) => {
    const label = title(i);
    if (!label.toLowerCase().includes(query) && !body.toLowerCase().includes(query)) return;
    const row = document.createElement('button');
    row.textContent = label;
    row.setAttribute('aria-current', String(i === current));
    row.onclick = () => select(i);
    fragment.append(row);
  });
  $('nav').replaceChildren(fragment);
}

function select(i) {
  current = i;
  note.value = notes[i];
  $('strong').textContent = title(i);
  document.body.classList.remove('list');
  list();
}

$('#back').onclick = () => document.body.classList.add('list');
search.oninput = list;
note.oninput = () => {
  notes[current] = note.value;
  $('strong').textContent = title(current);
  statusText.textContent = 'Edited';
  list();
};
$('#save').onclick = async () => {
  $('#save').disabled = true;
  const data = JSON.stringify(notes);
  statusText.textContent = 'Saving';
  try {
    await store.save(data);
    statusText.textContent = data === JSON.stringify(notes) ? 'Saved' : 'Edited';
  } catch { statusText.textContent = 'Save failed'; }
  finally { $('#save').disabled = false; }
};
store.load().then(data => {
  notes = data === null ? Array(1000).fill('') : JSON.parse(data);
  if (!Array.isArray(notes) || notes.length !== 1000 || notes.some(n => typeof n !== 'string'))
    throw Error('Invalid document');
  select(0);
  statusText.textContent = 'Ready';
  search.disabled = note.disabled = $('#save').disabled = false;
}).catch(() => { statusText.textContent = 'Load failed'; });
