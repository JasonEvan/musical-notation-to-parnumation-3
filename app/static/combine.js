const toolbar = document.querySelector('#batch');
const arrange = document.querySelector('#arrange');
const dialog = document.querySelector('#combine');
const order = document.querySelector('#order');
const submit = document.querySelector('#export-pptx');
const error = document.querySelector('#export-error');
const date = new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium', timeStyle: 'medium' });
const chosen = new Map();

export function addSelection(row, job) {
  if (chosen.has(job.id)) chosen.set(job.id, job);
  const check = document.createElement('input');
  check.type = 'checkbox';
  check.value = job.id;
  check.setAttribute('aria-label', `Pilih ${job.image} untuk digabungkan`);
  check.onchange = () => {
    if (check.checked) chosen.set(job.id, job);
    else chosen.delete(job.id);
    updateSelection();
  };
  row.querySelector('.file-icon').replaceWith(check);
}

export function updateSelection() {
  const checks = document.querySelectorAll('#jobs input[type=checkbox]');
  toolbar.hidden = checks.length < 2;
  if (!checks.length) chosen.clear();
  for (const check of checks) {
    check.style.visibility = toolbar.hidden ? 'hidden' : 'visible';
    check.checked = chosen.has(check.value);
    check.disabled = !check.checked && chosen.size >= 10;
    check.closest('article').classList.toggle('picked', check.checked);
  }
  document.querySelector('#count').textContent = chosen.size
    ? `${chosen.size} dipilih`
    : 'Pilih 2–10 gambar untuk satu presentasi.';
  document.querySelector('#clear').hidden = chosen.size === 0;
  arrange.disabled = chosen.size < 2;
}

document.querySelector('#clear').onclick = () => {
  chosen.clear();
  updateSelection();
};

dialog.querySelector('.close-dialog').onclick = () => dialog.close();
arrange.onclick = () => {
  error.textContent = '';
  const entries = [...chosen.values()];
  const pages = entries.reduce((n, job) => n + job.slides, 0);
  document.querySelector('#summary').textContent =
    `${entries.length} gambar · ${pages} slide · Mazmur`;
  order.replaceChildren(
    ...entries.map((job) => {
      const row = document.createElement('li');
      row.dataset.id = job.id;
      const name = document.createElement('div');
      name.textContent = job.image;
      const info = document.createElement('small');
      info.textContent = `${date.format(new Date(job.started_at))} · ${job.slides} slide${job.revision ? ` · Revisi ${job.revision}` : ''}`;
      name.append(info);
      row.append(name);
      for (const up of [true, false]) {
        const move = document.createElement('button');
        move.type = 'button';
        move.textContent = up ? '↑' : '↓';
        move.setAttribute('aria-label', `${up ? 'Naikkan' : 'Turunkan'} ${job.image}`);
        move.onclick = () => {
          if (up) row.previousElementSibling.before(row);
          else row.nextElementSibling.after(row);
          updateOrder();
          move.focus();
        };
        row.append(move);
      }
      return row;
    }),
  );
  updateOrder();
  dialog.showModal();
};

function updateOrder() {
  for (const row of order.children) {
    const [up, down] = row.querySelectorAll('button');
    up.disabled = submit.disabled || !row.previousElementSibling;
    down.disabled = submit.disabled || !row.nextElementSibling;
  }
}

submit.onclick = async () => {
  error.textContent = '';
  submit.disabled = true;
  updateOrder();
  dialog.querySelector('.close-dialog').disabled = true;
  dialog.oncancel = (event) => event.preventDefault();
  submit.textContent = 'Menyiapkan PPTX…';
  try {
    const response = await fetch('/api/exports/pptx', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids: Array.from(order.children, (row) => row.dataset.id) }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      error.textContent =
        data.error || (response.status === 429
          ? 'Terlalu banyak permintaan. Coba lagi sebentar.'
          : 'Hasil tidak tersedia. Silakan konversi ulang gambar.');
      return;
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await response.blob());
    link.download = 'Mazmur-gabungan.pptx';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    dialog.close();
  } catch {
    error.textContent = 'Tidak dapat mengunduh. Periksa koneksi ke server.';
  } finally {
    submit.disabled = false;
    dialog.querySelector('.close-dialog').disabled = false;
    dialog.oncancel = null;
    updateOrder();
    submit.textContent = 'Unduh PPTX gabungan';
  }
};
