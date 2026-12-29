import { showDownloads } from './download.js';

(() => {
  const $ = (id) => document.getElementById(id);
  const base = `/api/jobs/${encodeURIComponent(document.body.dataset.jobId)}`;
  // Keep the temporary batch available while the user is editing locally.
  const status = `/api/jobs?id=${encodeURIComponent(document.body.dataset.jobId)}`;
  setInterval(async () => {
    try {
      const response = await fetch(status);
      if (response.status === 404) showError('Hasil kedaluwarsa. Silakan konversi ulang gambar.');
    } catch {
      showError('Server tidak dapat dijangkau.');
    }
  }, 60000);
  let model,
    selectedLine = 0,
    selectedEvent = null,
    slides = [],
    page = 0;
  let changeVersion = 0,
    previewVersion = -1,
    savedVersion = 0,
    busy = false;
  const nextIds = new WeakMap();
  let section = 'notes';
  function switchSection(name) {
    section = name;
    for (const tab of $('sections').children)
      tab.setAttribute('aria-pressed', tab.dataset.section === name);
    for (const panel of $('line-editor').children) panel.hidden = panel.dataset.section !== name;
  }
  for (const tab of $('sections').children) tab.onclick = () => switchSection(tab.dataset.section);
  $('show-overlay').onchange = () => {
    $('overlay').hidden = !$('show-overlay').checked;
  };
  const el = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const button = (text, action, className = 'outline') => {
    const node = el('button', text, className);
    node.type = 'button';
    node.addEventListener('click', action);
    return node;
  };
  const label = (text, control) => {
    const node = el('label', text);
    node.append(control);
    return node;
  };
  const option = (value, text) => {
    const node = el('option', text);
    node.value = value;
    return node;
  };
  const select = (items, value, onChange) => {
    const node = el('select');
    items.forEach(([v, text]) => node.append(option(v, text)));
    node.value = value == null ? '' : String(value);
    if (onChange) node.addEventListener('change', () => onChange(node.value));
    return node;
  };
  function showError(text) {
    $('message').textContent = text;
    $('message').hidden = !text;
  }
  function updateStatus() {
    $('save-status').textContent = busy
      ? 'Memproses…'
      : changeVersion !== savedVersion
        ? 'Belum disimpan'
        : model.revision
          ? `Revisi ${model.revision} tersimpan`
          : 'Deteksi awal';
    $('save-status').classList.toggle('changed', changeVersion !== savedVersion);
    $('preview-state').textContent =
      previewVersion < 0
        ? 'Pratinjau belum tersedia.'
        : previewVersion !== changeVersion
          ? 'Pratinjau belum diperbarui.'
          : 'Pratinjau sesuai perubahan terkini.';
    $('preview-state').classList.toggle('stale', previewVersion !== changeVersion);
    $('save').disabled = busy || !model || changeVersion === savedVersion;
    $('workspace').disabled = busy || !model;
  }
  function changed() {
    changeVersion++;
    $('download').hidden = true;
    showError('');
    updateStatus();
  }
  async function request(path, options) {
    const response = await fetch(base + path, options);
    let data;
    try {
      data = await response.json();
    } catch (_) {
      if (response.status === 429) throw new Error('Terlalu banyak permintaan. Coba lagi sebentar.');
      throw new Error('Respons server tidak dapat dibaca.');
    }
    if (!response.ok) throw new Error(data.error || 'Permintaan gagal. Silakan coba lagi.');
    return data;
  }
  function renderSlide() {
    $('slide').hidden = !slides.length;
    $('preview-empty').hidden = !!slides.length;
    if (slides.length) $('slide').src = slides[page];
    $('page').textContent = slides.length ? `${page + 1} / ${slides.length}` : '0 / 0';
    $('prev').disabled = page <= 0;
    $('next').disabled = page >= slides.length - 1;
  }
  async function generate(save) {
    if (busy || !model) return;
    busy = true;
    updateStatus();
    showError('');
    try {
      const result = await request(save ? '/editor' : '/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lines: model.lines, revision: model.revision }),
      });
      model.revision = result.revision;
      slides = result.slides;
      page = Math.min(page, Math.max(0, slides.length - 1));
      previewVersion = changeVersion;
      $('codes').textContent = result.codes
        .map((code, index) => `${index + 1}. ${code}`)
        .join('\n');
      $('review-state').textContent = result.needs_review
        ? '● Masih ada hasil yang perlu diperiksa'
        : '✓ Pratinjau siap diperiksa';
      $('review-state').classList.toggle('stale', result.needs_review);
      if (save) {
        savedVersion = changeVersion;
        $('download').hidden = false;
        model.lines = result.lines;
        render();
      }
      renderSlide();
    } catch (error) {
      if (!save) {
        previewVersion = -1;
        slides = [];
        page = 0;
        renderSlide();
        $('review-state').textContent = '';
        $('codes').textContent = '';
        $('preview-empty').textContent = 'Periksa kembali not dan lirik, lalu perbarui pratinjau.';
      }
      showError(`${save ? 'Gagal menyimpan' : 'Pratinjau belum tersedia'}: ${error.message}`);
    } finally {
      busy = false;
      updateStatus();
    }
  }
  function renderOverlay() {
    const overlay = $('overlay');
    overlay.replaceChildren();
    const image = $('source-image');
    if (!image.naturalWidth || !model) return;
    model.lines.forEach((line, lineIndex) => {
      const boxes = line.events.map((event) => ({
        box: event.box,
        review: event.review,
        id: event.id,
        target: 'notes',
        title: describe(event),
      }));
      line.verses.flat().forEach((token, index) =>
        boxes.push({
          box: token.box,
          review: token.review,
          target: 'lyrics',
          index,
          title: `Lirik ${token.text}`,
        }),
      );
      line.beams.forEach((beam, index) =>
        boxes.push({ box: beam.box, target: 'beams', index, title: `Garis ketukan ${index + 1}` }),
      );
      boxes.forEach(({ box, review, id, target, index, title }) => {
        if (!box || box.length !== 4) return;
        const marker = button(
          '',
          () => {
            selectedLine = lineIndex;
            selectedEvent = id || null;
            section = target;
            render();
            const field =
              target === 'lyrics'
                ? document.querySelectorAll('.token input')[index]
                : target === 'beams'
                  ? document.querySelectorAll('.beam-row')[index].querySelector('select')
                  : document.querySelector('.control-row select, .control-row button');
            field?.focus();
          },
          'marker',
        );
        marker.title = title;
        marker.style.left = `${(box[0] / image.naturalWidth) * 100}%`;
        marker.style.top = `${(box[1] / image.naturalHeight) * 100}%`;
        marker.style.width = `${(box[2] / image.naturalWidth) * 100}%`;
        marker.style.height = `${(box[3] / image.naturalHeight) * 100}%`;
        marker.classList.toggle('selected', lineIndex === selectedLine);
        marker.classList.toggle('review', !!review);
        marker.classList.toggle('active', lineIndex === selectedLine && id && id === selectedEvent);
        marker.setAttribute(
          'aria-label',
          `Baris ${lineIndex + 1}, ${title}${review ? ', perlu diperiksa' : ''}`,
        );
        overlay.append(marker);
      });
    });
  }
  function nextId(line) {
    let n = nextIds.get(line);
    if (n === undefined) {
      n =
        line.events.reduce((max, event) => {
          const match = /^new_(\d+)$/.exec(event.id);
          return match ? Math.max(max, Number(match[1])) : max;
        }, 0) + 1;
    }
    nextIds.set(line, n + 1);
    return `new_${n}`;
  }
  function describe(event) {
    if (event.kind === 'note')
      return `Not ${event.value == null ? '?' : event.value}${event.octave ? ` (${event.octave > 0 ? '+' : ''}${event.octave})` : ''}`;
    if (event.kind === 'duration') return 'Titik durasi';
    return `Garis ${{ single: 'tunggal', double: 'ganda', final: 'akhir' }[event.value] || event.value}`;
  }
  function render() {
    const line = model.lines[selectedLine];
    const picker = $('line-select');
    picker.replaceChildren();
    model.lines.forEach((item, index) =>
      picker.append(
        option(
          index,
          `Baris ${index + 1}${item.triplet_review_candidates.length ? ' · periksa triol' : item.events.some((e) => e.review) || item.verses.some((v) => v.some((t) => t.review)) ? ' · perlu diperiksa' : ''}`,
        ),
      ),
    );
    picker.value = selectedLine;
    const root = $('line-editor');
    root.replaceChildren();
    if (!line) {
      root.append(el('p', 'Tidak ada baris yang dapat diedit.'));
      renderOverlay();
      return;
    }
    const eventSection = el('div', undefined, 'editor-section');
    eventSection.dataset.section = 'notes';
    if (!line.events.some((event) => event.id === selectedEvent))
      selectedEvent = line.events.find((event) => event.value === null)?.id || line.events[0]?.id;
    eventSection.append(
      el(
        'p',
        'Pilih not atau tanda untuk mengubahnya. Urutan mengikuti gambar dari kiri ke kanan.',
        'hint',
      ),
    );
    const strip = el('div', undefined, 'event-strip');
    line.events.forEach((event, index) => {
      const item = button(
        `${event.kind === 'note' ? (event.value == null ? '?' : event.value) : event.kind === 'duration' ? '•' : event.value === 'single' ? '|' : event.value === 'double' ? '‖' : '▏▌'}${event.kind === 'note' && event.octave ? ` ${event.octave > 0 ? '+' : ''}${event.octave}` : ''}`,
        () => {
          selectedEvent = event.id;
          render();
        },
        'event-chip',
      );
      item.title = `${index + 1}. ${describe(event)}${event.review ? ' — perlu diperiksa' : ''}`;
      item.setAttribute('aria-label', item.title);
      item.classList.toggle('active', selectedEvent === event.id);
      item.classList.toggle('uncertain', !!event.review);
      strip.append(item);
    });
    if (!line.events.length) strip.append(el('span', 'Belum ada not atau tanda.', 'hint'));
    eventSection.append(strip);
    const current = line.events.find((event) => event.id === selectedEvent);
    const controls = el('div', undefined, 'control-row');
    if (current) {
      controls.append(el('strong', describe(current)));
      if (current.review) controls.append(el('span', 'Perlu diperiksa', 'review-badge'));
      if (current.kind === 'note') {
        const pitches = Array.from({ length: 8 }, (_, i) => [String(i), String(i)]);
        if (current.value === null) pitches.unshift(['', 'Belum dikenali']);
        controls.append(
          label(
            'Angka',
            select(pitches, current.value, (value) => {
              current.value = value;
              if (value === '0') current.octave = 0;
              changed();
              render();
            }),
          ),
        );
        const octave = select(
          [-2, -1, 0, 1, 2].map((v) => [v, v > 0 ? `+${v}` : `${v}`]),
          current.octave,
          (value) => {
            current.octave = Number(value);
            changed();
            render();
          },
        );
        octave.disabled = current.value === '0';
        controls.append(label('Oktaf', octave));
      } else {
        if (current.kind === 'bar')
          controls.append(
            label(
              'Jenis garis',
              select(
                [
                  ['single', 'Tunggal'],
                  ['double', 'Ganda'],
                  ['final', 'Akhir'],
                ],
                current.value,
                (value) => {
                  current.value = value;
                  changed();
                  render();
                },
              ),
            ),
          );
        controls.append(
          button(
            'Hapus',
            () => {
              line.events.splice(line.events.indexOf(current), 1);
              line.beams = line.beams.filter(
                (beam) => beam.start !== current.id && beam.end !== current.id,
              );
              selectedEvent = null;
              changed();
              render();
            },
            'text-danger',
          ),
        );
      }
    } else controls.append(el('span', 'Pilih sebuah not atau tanda untuk mengedit.', 'hint'));
    eventSection.append(controls);
    const addRow = el('div', undefined, 'add-row');
    const position = select(
      [
        ['start', 'Di awal baris'],
        ...line.events.map((event, i) => [event.id, `Setelah ${i + 1}. ${describe(event)}`]),
      ],
      current ? current.id : line.events.at(-1)?.id || 'start',
    );
    addRow.append(label('Posisi tanda baru', position));
    const add = (kind) => {
      const event = { id: nextId(line), kind, box: null };
      if (kind === 'bar') event.value = 'single';
      const index =
        position.value === 'start' ? 0 : line.events.findIndex((e) => e.id === position.value) + 1;
      line.events.splice(index, 0, event);
      selectedEvent = event.id;
      changed();
      render();
    };
    const addDot = button('+ Titik durasi', () => add('duration'));
    position.onchange = () => {
      addDot.disabled =
        position.value === 'start' ||
        line.events.find((e) => e.id === position.value)?.kind === 'bar';
    };
    position.onchange();
    addRow.append(
      addDot,
      button('+ Garis birama', () => add('bar')),
    );
    eventSection.append(addRow);
    root.append(eventSection);
    const beamSection = el('div', undefined, 'editor-section');
    beamSection.dataset.section = 'beams';
    beamSection.append(
      el(
        'p',
        'Atur awal dan akhir garis ketukan (beam). Garis tidak boleh melewati birama.',
        'hint',
      ),
    );
    const eligible = line.events.filter(
      (event) => event.kind === 'note' || event.kind === 'duration',
    );
    const endpoints = line.events.flatMap((event, i) =>
      event.kind === 'bar' ? [] : [[event.id, `${i + 1}. ${describe(event)}`]],
    );
    const beamList = el('div', undefined, 'beam-list');
    line.beams.forEach((beam, index) => {
      const row = el('div', undefined, 'beam-row');
      const update = (key, value) => {
        beam[key] = key === 'level' ? Number(value) : value;
        changed();
      };
      row.append(
        el('span', `Garis ${index + 1}`, 'row-number'),
        label(
          'Dari',
          select(endpoints, beam.start, (v) => update('start', v)),
        ),
        label(
          'Sampai',
          select(endpoints, beam.end, (v) => update('end', v)),
        ),
        label(
          'Tingkat',
          select(
            [
              [1, '1'],
              [2, '2'],
              [3, '3'],
            ],
            beam.level,
            (v) => update('level', v),
          ),
        ),
        button(
          'Hapus',
          () => {
            line.beams.splice(index, 1);
            changed();
            render();
          },
          'text-danger',
        ),
      );
      beamList.append(row);
    });
    if (!line.beams.length) beamList.append(el('p', 'Belum ada garis ketukan.', 'hint'));
    beamSection.append(beamList);
    const tripletSection = el('div', undefined, 'triplet-section');
    tripletSection.append(
      el('h3', 'Triol'),
      el(
        'p',
        'Pilih tiga not berurutan tanpa garis birama atau titik durasi di antaranya. Triol tidak boleh tumpang tindih.',
        'hint',
      ),
    );
    const eventLabels = new Map(endpoints);
    const names = (ids) => ids.map((id) => eventLabels.get(id)).join(' – ');
    const addTriplet = (ids) => {
      line.triplets.push({ digit_ids: ids });
      changed();
      render();
    };
    const occupied = new Set(line.triplets.flatMap((triplet) => triplet.digit_ids));
    const choices = line.events.flatMap((event, index) => {
      const group = line.events.slice(index, index + 3);
      return group.length === 3 &&
        group.every((item) => item.kind === 'note' && !occupied.has(item.id))
        ? [group.map((item) => item.id)]
        : [];
    });
    line.triplets.forEach((triplet, index) => {
      const row = el('div', undefined, 'triplet-row');
      row.append(
        el('span', names(triplet.digit_ids)),
        button(
          'Hapus',
          () => {
            line.triplets.splice(index, 1);
            changed();
            render();
          },
          'text-danger',
        ),
      );
      tripletSection.append(row);
    });
    for (const candidate of line.triplet_review_candidates) {
      const choice = choices.find((ids) => ids.every((id, i) => id === candidate.digit_ids[i]));
      if (!choice) continue;
      const row = el('div', undefined, 'triplet-row');
      row.append(
        el('span', `Pengapit terpotong: ${names(choice)}`, 'review-badge'),
        button('Konfirmasi triol', () => addTriplet(choice)),
      );
      tripletSection.append(row);
    }
    if (choices.length) {
      const picker = select(
        choices.map((ids, i) => [i, names(ids)]),
        0,
      );
      const row = el('div', undefined, 'triplet-row');
      row.append(
        label('Tiga not', picker),
        button('+ Tambah triol', () => addTriplet(choices[Number(picker.value)])),
      );
      tripletSection.append(row);
    }
    const addBeam = button('+ Tambah garis ketukan', () => {
      const start = eligible.find((e) => e.id === selectedEvent) || eligible[0];
      line.beams.push({ start: start.id, end: start.id, level: 1, box: null });
      changed();
      render();
      document.querySelector('.beam-row:last-child select').focus();
    });
    addBeam.disabled = !eligible.length;
    beamSection.append(addBeam, tripletSection);
    root.append(beamSection);
    const lyricSection = el('div', undefined, 'editor-section');
    lyricSection.append(
      el('h3', 'Lirik'),
      el(
        'p',
        'Setiap kotak mewakili satu bagian lirik. Tanda hubung dan tanda baca boleh dikosongkan.',
        'hint',
      ),
    );
    lyricSection.dataset.section = 'lyrics';
    if (!line.verses.length)
      lyricSection.append(el('p', 'Tidak ada lirik pada baris ini.', 'hint'));
    line.verses.forEach((verse, verseIndex) => {
      const group = el('div', undefined, 'verse');
      group.append(el('strong', `Bait ${verseIndex + 1}`));
      const tokens = el('div', undefined, 'tokens');
      verse.forEach((token, tokenIndex) => {
        const wrapper = el('label', undefined, 'token');
        const name =
          token.kind === 'syllable'
            ? 'Suku kata'
            : token.kind === 'hyphen'
              ? 'Tanda hubung'
              : 'Tanda baca';
        wrapper.append(el('span', `${name} ${tokenIndex + 1}${token.review ? ' · periksa' : ''}`));
        const input = el('input');
        input.type = 'text';
        input.value = token.text;
        input.required = token.kind === 'syllable';
        input.classList.toggle('uncertain', !!token.review);
        input.addEventListener('input', () => {
          token.text = input.value;
          changed();
        });
        wrapper.append(input);
        tokens.append(wrapper);
      });
      group.append(tokens);
      lyricSection.append(group);
    });
    root.append(lyricSection);
    switchSection(section);
    renderOverlay();
  }
  $('line-select').addEventListener('change', (event) => {
    selectedLine = Number(event.target.value);
    selectedEvent = null;
    render();
  });
  $('refresh').addEventListener('click', () => generate(false));
  $('save').addEventListener('click', () => generate(true));
  $('prev').addEventListener('click', () => {
    if (page > 0) {
      page--;
      renderSlide();
    }
  });
  $('next').addEventListener('click', () => {
    if (page < slides.length - 1) {
      page++;
      renderSlide();
    }
  });
  $('source-image').addEventListener('load', renderOverlay);
  $('source-image').addEventListener('error', () => showError('Gambar sumber tidak dapat dimuat.'));
  window.addEventListener('beforeunload', (event) => {
    if (changeVersion !== savedVersion) {
      event.preventDefault();
      event.returnValue = '';
    }
  });
  (async () => {
    try {
      model = await request('/editor');
      $('image-name').textContent = model.image || '';
      $('source-image').src = `${base}/source`;
      $('download').onclick = () => showDownloads(document.body.dataset.jobId, model.image);
      $('download').hidden = !model.downloadable;
      render();
      updateStatus();
      await generate(false);
    } catch (error) {
      showError(`Editor tidak dapat dimuat: ${error.message}`);
      $('save-status').textContent = 'Gagal memuat';
    }
  })();
})();
