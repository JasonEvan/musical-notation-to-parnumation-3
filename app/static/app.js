import { showDownloads } from './download.js';
import { addSelection, updateSelection } from './combine.js';

const $ = (selector) => document.querySelector(selector);
const form = $('#converter');
const stages = {
  input: 'Masukan',
  preprocessing: 'Praproses',
  detection: 'Deteksi',
  ocr: 'OCR',
  alignment: 'Penyelarasan',
  interpretation: 'Interpretasi',
  encoding: 'Pengodean',
  layout: 'Tata letak',
  pptx: 'Ekspor PPTX',
};
const jobs = new Map();
const selected = [];
const dateFormat = new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
let busy = false;
let timer;
let ids = [];
const editorKey = 'notara:editor';

function message(selector, text = '') {
  const element = $(selector);
  element.textContent = text;
  element.hidden = !text;
}

function selection() {
  $('#prompt').hidden = selected.length > 0;
  $('#selection').hidden = !selected.length;
  $('#browse span').textContent = selected.length ? 'Tambah gambar' : 'Pilih gambar';
  $('#browse').disabled = busy || selected.length >= 10;
  $('#selection').replaceChildren(
    ...selected.map(({ file, url }, index) => {
      const row = document.createElement('div');
      row.className = 'chosen';
      row.innerHTML =
        '<img alt=""><div><strong></strong><small></small></div><button type="button"><svg class="icon"><use href="#close"/></svg></button>';
      row.querySelector('img').src = url;
      row.querySelector('strong').textContent = file.name;
      row.querySelector('small').textContent = `${Math.ceil(file.size / 1024)} KB`;
      const remove = row.querySelector('button');
      remove.setAttribute('aria-label', `Hapus ${file.name}`);
      remove.disabled = busy;
      remove.onclick = () => {
        URL.revokeObjectURL(url);
        selected.splice(index, 1);
        message('#error');
        selection();
      };
      return row;
    }),
  );
}

function add(files) {
  if (busy) return;
  const all = [...selected.map((item) => item.file), ...files];
  if (all.length > 10 || all.reduce((n, file) => n + file.size, 0) > 50 * 1024 ** 2)
    return message('#error', 'Maksimal 10 gambar dan 50 MB per unggahan.');
  if (
    all.some(
      (file) => !/\.(png|jpe?g)$/i.test(file.name) || !file.size || file.size > 10 * 1024 ** 2,
    )
  )
    return message(
      '#error',
      'Pilih gambar PNG atau JPG yang tidak kosong, maksimal 10 MB per gambar.',
    );
  message('#error');
  for (const file of files) selected.push({ file, url: URL.createObjectURL(file) });
  selection();
}

$('#guide').onclick = () => $('#help').showModal();
$('#dismiss').onclick = () => $('#help').close();
$('#browse').onclick = () => $('#files').click();
$('#files').onchange = (event) => {
  add(event.target.files);
  event.target.value = '';
};
const drop = $('#drop');
drop.ondragover = (event) => {
  event.preventDefault();
  drop.classList.add('over');
};
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = (event) => {
  event.preventDefault();
  drop.classList.remove('over');
  add(event.dataTransfer.files);
};
form.onchange = () => {
  $('#crop').hidden = $('#px').disabled = form.elements.mode.value === 'auto';
};

function renderJob(job) {
  const row = $('#item').content.firstElementChild.cloneNode(true);
  row.className = job.state;
  row.querySelector('strong').textContent = job.image;
  const time = dateFormat.format(new Date(job.started_at));
  row.querySelector('small').textContent = job.slides ? `${time} · ${job.slides} slide` : time;
  if (job.revision) row.querySelector('small').textContent += ` · Revisi ${job.revision}`;
  if (job.editable) {
    const edit = document.createElement('a');
    edit.href = `/jobs/${job.id}/edit`;
    edit.onclick = (event) => {
      if (!event.metaKey && !event.ctrlKey && !event.shiftKey)
        sessionStorage.setItem(editorKey, JSON.stringify(ids));
    };
    edit.textContent = 'Edit';
    edit.setAttribute('aria-label', `Edit ${job.image}`);
    row.querySelector('.action').append(edit);
  }
  const label = row.querySelector('.progress span');
  const bar = row.querySelector('progress');
  bar.hidden = job.state !== 'running';
  if (job.state === 'running') {
    label.textContent = `${stages[job.stage]} · ${job.percent}%`;
    bar.value = job.percent;
    bar.setAttribute('aria-label', job.image);
  } else if (job.state === 'completed') {
    label.textContent = job.needs_review ? 'Perlu ditinjau' : 'Selesai';
    row.classList.toggle('review', job.needs_review);
    addSelection(row, job);
    const download = document.createElement('button');
    download.className = 'outline';
    download.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#down"/></svg>Unduh';
    download.setAttribute('aria-label', `Unduh ${job.image}`);
    download.onclick = () => showDownloads(job.id, job.image);
    row.querySelector('.action').append(download);
  } else if (job.state === 'failed') {
    label.textContent = 'Gagal';
    const issue = row.querySelector('.issue');
    issue.hidden = false;
    issue.textContent = `${stages[job.stage]}: ${job.error.message}`;
  } else label.textContent = 'Dalam antrean';
  return row;
}

function render() {
  $('#results').hidden = !jobs.size;
  $('#jobs').replaceChildren(...Array.from(jobs.values(), renderJob));
  updateSelection();
}

function reset() {
  clearTimeout(timer);
  ids = [];
  jobs.clear();
  message('#network');
  render();
}

function discard() {
  if (ids.length) navigator.sendBeacon(`/api/jobs/${ids[0]}/discard`);
  reset();
}
$('#discard').onclick = discard;

async function refresh() {
  const current = ids;
  if (!current.length) return;
  clearTimeout(timer);
  const query = new URLSearchParams(current.map((id) => ['id', id]));
  try {
    const response = await fetch('/api/jobs?' + query);
    if (current !== ids) return;
    if (response.status === 404) {
      reset();
      return message('#network', 'Hasil sudah tidak tersedia. Silakan konversi ulang gambar.');
    }
    if (!response.ok) throw new Error();
    const result = await response.json();
    if (current !== ids) return;
    for (const job of result.jobs) jobs.set(job.id, job);
    render();
    message('#network');
    const running = result.jobs.some((job) => ['queued', 'running'].includes(job.state));
    timer = setTimeout(refresh, running ? 1000 : 60000);
  } catch {
    if (current !== ids) return;
    message('#network', 'Status belum tersedia. Mencoba terhubung kembali…');
    timer = setTimeout(refresh, 4000);
  }
}

form.onsubmit = async (event) => {
  event.preventDefault();
  if (!selected.length) return message('#error', 'Pilih gambar partitur terlebih dahulu.');
  const data = new FormData();
  for (const { file } of selected) data.append('images', file);
  if (!$('#px').disabled) data.append('crop_top', $('#px').value);
  busy = $('#start').disabled = true;
  selection();
  message('#error');
  try {
    const response = await fetch('/api/jobs', { method: 'POST', body: data });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const fallback = response.status === 429
        ? 'Terlalu banyak permintaan. Coba lagi sebentar.'
        : 'Unggahan gagal. Silakan coba lagi.';
      return message('#error', result.error || fallback);
    }
    selected.splice(0).forEach((item) => URL.revokeObjectURL(item.url));
    discard();
    ids = result.jobs.map((job) => job.id);
    for (const job of result.jobs) jobs.set(job.id, job);
    render();
    refresh();
    $('#results').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  } catch {
    message('#error', 'Unggahan gagal. Periksa koneksi ke server.');
  } finally {
    busy = $('#start').disabled = false;
    selection();
  }
};
// Only hand off the current IDs when navigating to the editor in this tab.
window.addEventListener('pagehide', () => {
  if (sessionStorage.getItem(editorKey)) reset();
  else discard();
});
window.addEventListener('pageshow', () => {
  const returning = sessionStorage.getItem(editorKey);
  if (!returning) return;
  sessionStorage.removeItem(editorKey);
  ids = JSON.parse(returning);
  refresh();
});
