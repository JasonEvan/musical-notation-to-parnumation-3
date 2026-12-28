export function showDownloads(id, image) {
  const dialog = document.querySelector('#formats');
  dialog.querySelector('.export-source').textContent = image;
  dialog.querySelector('.close-dialog').onclick = () => dialog.close();
  for (const link of dialog.querySelectorAll('[data-kind]')) {
    link.href = `/api/jobs/${id}/${link.dataset.kind}`;
  }
  dialog.showModal();
}
