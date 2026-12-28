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
    if (location.hash === '#riwayat') addSelection(row, job);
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
  const history = location.hash === '#riwayat';
  form.hidden = $('#more').hidden = history;
  $('h1').textContent = history ? 'Riwayat konversi' : 'Konversi not angka';
  $('.heading p').textContent = history
    ? 'Pantau proses dan unduh hasil yang tersimpan di perangkat ini.'
    : 'Ubah gambar partitur menjadi slide PowerPoint yang bisa diedit.';
  document
    .querySelectorAll('nav a')
    .forEach((a) => a.classList.toggle('active', a.hash === (history ? '#riwayat' : '#konverter')));
  $('#list-title').textContent = history ? `Semua konversi (${jobs.size})` : 'Konversi terbaru';
  const sorted = [...jobs.values()].sort((a, b) => b.started_at.localeCompare(a.started_at));
  const visible = history ? sorted : sorted.filter((job, i) => i < 3 || active(job));
  $('#jobs').replaceChildren(...visible.map(renderJob));
  updateSelection();
  if (!visible.length)
    $('#jobs').innerHTML = '<p class="empty">Belum ada konversi. Hasil akan muncul di sini.</p>';
}

const active = (job) => ['queued', 'running'].includes(job.state);
function merge(list) {
  for (const job of list) {
    const old = jobs.get(job.id);
    if (!old || old.updated_at <= job.updated_at) jobs.set(job.id, job);
  }
  render();
}

async function refresh(full = false) {
  const pending = [...jobs.values()].filter(active);
  const query = full ? '' : '?' + new URLSearchParams(pending.map((job) => ['id', job.id]));
  try {
    const response = await fetch('/api/jobs' + query);
    if (!response.ok) throw new Error();
    merge((await response.json()).jobs);
    message('#network');
    clearTimeout(timer);
    if ([...jobs.values()].some(active)) timer = setTimeout(refresh, 1000);
  } catch {
    message('#network', 'Status belum tersedia. Mencoba terhubung kembali…');
    clearTimeout(timer);
    timer = setTimeout(() => refresh(true), 4000);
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
    const result = await response.json();
    if (!response.ok) return message('#error', result.error);
    selected.splice(0).forEach((item) => URL.revokeObjectURL(item.url));
    merge(result.jobs);
    refresh();
    $('#recent').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  } catch {
    message('#error', 'Unggahan gagal. Periksa koneksi ke server lokal dan riwayat konversi.');
  } finally {
    busy = $('#start').disabled = false;
    selection();
  }
};
window.addEventListener('pageshow', (event) => {
  if (event.persisted) refresh(true);
});
window.onhashchange = () => {
  render();
  refresh(true);
};
render();
refresh(true);
