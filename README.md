# Deteksi not angka dan lirik

Tujuan proyek ini adalah mengubah gambar partitur not angka menjadi teks yang dapat diedit dan ditampilkan dengan font Parnumation, sambil mempertahankan posisi lirik di bawah not yang sesuai. Contoh teks masukan untuk font: `j5j 5`.

**Status:** tahap 12F — [Notara di Azure](https://notara.flow-app.my.id/) telah diuji dengan [beban ringan](#performa-azure-12f). Perhatikan [batas layanan publik](#batas-layanan-publik-12d). [Aplikasi web lokal](#aplikasi-web-lokal-11c), [terminal](#konversi-dari-terminal-11b) dan [API Python](#konversi-satu-gambar-11a) tetap tersedia.

Lihat [FLOW.md](FLOW.md) untuk diagram alur tiap tahap, hubungan antarfile, dan cara memetakan koordinat ke gambar asli.

## Menjalankan tahap 1

Semua tahap 1–10E memakai satu `.venv` Python 3.11 dan satu kernel **Python 3** (`python3`). Dari root proyek, buat environment sekali dan instal [requirements.txt](requirements.txt):

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
jupyter lab notebooks/01_preprocessing.ipynb
```

`opencv-contrib-python` sudah menyediakan `cv2` untuk OpenCV standar dan PaddleOCR. Jangan memasang varian OpenCV lain di environment yang sama. Jika memakai `.venv` lama yang berisi `opencv-python`, jalankan `python -m pip uninstall opencv-python` setelah aktivasi dan sebelum instalasi dependensi. Mulai ulang Jupyter setelah migrasi. Untuk sesi berikutnya cukup aktifkan `.venv` dan jalankan `jupyter lab`.

Pilih kernel dari `.venv` lalu **Run All**. [Notebook preprocessing](notebooks/01_preprocessing.ipynb) membandingkan Otsu dan adaptive Gaussian pada semua `data/sample/sampel*.png`. Periksa panel di `data/debug/` sebelum memilih metode per gambar. Mask akhir di `data/processed/` memakai tinta putih pada latar hitam. Kedua folder hasil diabaikan Git.

## Menjalankan tahap 2

Setelah tahap 1, buka [notebook segmentasi](notebooks/02_layout_segmentation.ipynb) dengan kernel yang sama dan pilih **Run All**. Periksa `data/debug/*_layout.png` (biru untuk notasi, jingga untuk lirik), `*_projection.png` dan `*_components.png`.

Setiap folder `data/segmented/<nama sampel>/` berisi potongan biner selebar gambar dan `layout.json`. Ikuti `lines` untuk memasangkan notasi dengan nol atau lebih baris lirik. `unpaired_lyrics` berisi lirik sebelum notasi pertama. `bbox` memakai koordinat mask, sedangkan `bbox_original` memakai koordinat gambar asli. `notation_score` positif menandakan notasi, bukan probabilitas. Periksa hasil secara visual, terutama jika tidak ada sela kosong antarbaris.

## Menjalankan tahap 3

Setelah segmentasi, pilih **Run All** di [notebook deteksi garis](notebooks/03_line_detection.ipynb). Bandingkan kandidat horizontal dan vertikal dengan `data/debug/line_detection/<sampel>/*_overlay.png`. Biru menunjukkan garis ketukan utama, hijau tingkat tambahan, jingga birama, merah penutup, dan ungu kandidat yang belum pasti.

Di `data/detected/<sampel>/<baris>/`, `lines.json` menyimpan kelompok garis, setiap batang birama, dan koordinat lokal (`bbox`), mask tahap 1 (`bbox_processed`), serta gambar asli (`bbox_original`). `beam_mask.png` dan `barline_mask.png` hanya berisi tinta garis tervalidasi. `combined_mask.png` menggabungkan keduanya. Gunakan `without_lines.png` untuk memeriksa titik dan angka tanpa mengubah sumber. Kandidat ambigu tetap ada di gambar tersebut.

## Menjalankan tahap 4

Setelah deteksi garis, pilih **Run All** di [notebook deteksi titik](notebooks/04_dot_detection.ipynb). Buka `data/debug/dot_detection/<sampel>/*_overlay.png`: biru untuk oktaf atas, hijau untuk oktaf bawah, jingga untuk durasi, dan merah untuk kandidat yang tidak dipakai. Periksa juga `*_attached.png` untuk membandingkan angka asli, batas titik yang menempel, dan hasil pemisahan.

Di `data/detected/<sampel>/<baris>/`, `dots.json` memuat kandidat angka (`value` masih kosong), titik, posisi, dan referensi ke beam tahap 3. `digit_id` menghubungkan oktaf ke angka; `previous_digit_id` menunjukkan angka sebelumnya untuk titik durasi dalam birama yang sama. `dot_mask.png` menggabungkan `octave_mask.png` dan `duration_mask.png`. Hanya titik yang diterima dihapus dari salinan `without_dots.png`; kandidat `noise` dan `unknown` tetap tersedia untuk diperiksa.

## Menjalankan tahap 5A — pengenalan angka

Sesudah menjalankan tahap 1–4, buka [05a_digit_recognition.ipynb](notebooks/05a_digit_recognition.ipynb) dan pilih **Run All** tanpa mengganti kernel. Model resmi `en_PP-OCRv5_mobile_rec` diunduh pada penggunaan pertama; inferensi memakai CPU lokal.

- `data/annotations/<sampel>.json` menyimpan label visual per baris dan ID kandidat. Periksa urutannya jika segmentasi berubah. Notebook 5A membangun ulang `assets/recognition/digits.npz` dari sampel acuan berlabel dan mengecualikan sumber yang diuji. API 11A hanya membaca bank tersimpan.
- `data/recognized/<sampel>/<baris>/digits.json` mempertahankan kotak, ID titik oktaf, dan beam dari tahap 4. `value: null` dan `needs_review: true` meminta pemeriksaan manual. `"0"` adalah nilai sah.
- `data/debug/recognition/digits/` berisi crop dan overlay. `data/debug/recognition/evaluation/` berisi `digits.png` (acuan / hasil), matriks kebingungan tiap metode, dan `metrics.json` dengan rincian per kelas serta per gambar.

## Menjalankan tahap 5B — pengenalan lirik

Setelah tahap 1–2, buka [05b_lyric_recognition.ipynb](notebooks/05b_lyric_recognition.ipynb), lalu **Run All**. Gunakan model `en_PP-OCRv5_mobile_rec` yang sama. Tidak perlu menjalankan pengenalan angka untuk membaca lirik.

- `data/recognized/<sampel>/lyrics_XX/lyrics.json` berisi teks pilihan, prediksi mentah, alasan pemeriksaan dan token dari kiri ke kanan. `center_x` lokal; gunakan `bbox_original` untuk membandingkan posisi dengan not. `line_id: null` berarti baris belum berpasangan.
- `data/debug/recognition/lyrics/<sampel>/lyrics_XX/overlay.png`: biru untuk segmen huruf, jingga tanda hubung, ungu tanda baca. Periksa judul merah dan `review_reasons`. Skor OCR berlaku untuk crop, bukan setiap huruf.
- `data/annotations/lyrics.json` berisi teks dan perkiraan pusat X lokal segmen huruf pada 17 baris acuan. Jika crop atau skala berubah, periksa ulang koordinatnya. Gambar tanpa label tetap diproses.
- `data/debug/recognition/evaluation/lyrics_metrics.json` membandingkan CER baris dan kelompok serta mencatat kesalahan segmen, tanda baca, jumlah tanda hubung, dan kecocokan posisi. Sembilan sampel ini untuk regresi, bukan uji independen.

## Menjalankan tahap 6 — penyelarasan not dan lirik

Setelah tahap 1–5B, buka [06_lyric_alignment.ipynb](notebooks/06_lyric_alignment.ipynb) dan pilih **Run All**. Tahap ini menggunakan hasil OCR yang sudah tersimpan.

- `data/aligned/<sampel>/alignment.json`: pilih `lines[]`, lalu `lyrics[]` per bait. Setiap entri `alignments[]` merujuk `digit_ids` pada baris notasi tersebut dan `lyric_id` pada bait tersebut. `source_x` adalah pusat segmen dan `target_x` adalah jangkar horizontal yang disarankan, keduanya dalam piksel gambar asli. `split_candidates` tidak mengubah teks.
- `data/debug/alignment/<sampel>/overlay.png`: hijau untuk pasangan tunggal, ungu untuk beberapa not, jingga untuk pemeriksaan, abu-abu untuk istirahat, merah untuk elemen tanpa pasangan. Periksa juga `ocr_review_reasons` per bait; peringatan OCR baris tidak otomatis berlaku pada semua pasangan.
- `data/annotations/alignment.json`: `groups` mengikuti urutan segmen huruf tanpa tanda baca. Setiap daftar berisi nomor digit dari kiri mulai 1, termasuk istirahat dalam penomoran. `rests` berisi nomor digit istirahat. `compound` berisi nomor segmen dengan beberapa suku kata tanpa pemisah, mulai 1. Periksa kembali label bila segmentasi berubah.
- `data/debug/alignment/evaluation/metrics.json`: presisi dan cakupan pasangan, kelompok yang tepat seluruhnya, pengecualian istirahat dan rincian kesalahan per baris. Akurasi melisma mengukur pasangan pada kelompok acuan, bukan pengenalan slur. Sampel tanpa anotasi tetap menghasilkan JSON dan overlay.

## Menjalankan tahap 7A — lengkungan di bawah not

Buka [07a_curve_detection.ipynb](notebooks/07a_curve_detection.ipynb) dengan kernel `.venv`, lalu **Run All**. Masukan berasal dari tahap 1–4 dan 5A. Notebook tidak menjalankan OCR ulang dan tidak mengubah hasil penyelarasan tahap 6.

- `data/interpreted/<sampel>/curves.json` menyimpan `lines[].curves[]`, termasuk daftar kosong untuk baris tanpa lengkungan. Gunakan `line_id`, `start_digit_id`, `end_digit_id` dan `digit_ids` untuk menelusuri rentang not. `crossed_barline_ids` mencatat birama yang dilewati.
- `data/debug/interpretation/curves/<sampel>/overlay.png`: hijau untuk kandidat slur, ungu untuk kandidat tie, jingga untuk bentuk yang belum bisa ditafsirkan, merah untuk celah yang didukung grayscale, biru untuk birama yang dilewati. Overlay diperbesar 2×. `notation_XX_residual.png` adalah mask bawah sebelum penggabungan fragmen.
- Periksa `needs_review` dan `review_reasons`. Nada sama termasuk oktaf hanya mendukung **dugaan** tie. Jangan menggabungkan durasi atau mengubah lirik berdasarkan dugaan ini.
- `data/annotations/curves.json` menyimpan kotak gambar asli, nomor digit awal dan akhir mulai 1, serta penanda lengkungan putus dan lintas birama. `[]` berarti baris negatif yang sudah diperiksa; kunci yang tidak ada berarti belum berlabel. Lihat `data/debug/interpretation/evaluation/curves_metrics.json` untuk hasil dan kesalahan per baris.

## Menjalankan tahap 7B — triplet

Setelah tahap 1–4 dan 5A, buka [07b_triplet_detection.ipynb](notebooks/07b_triplet_detection.ipynb) dan pilih **Run All**. Model `en_PP-OCRv5_mobile_rec` membaca angka penanda, bukan mengulang OCR not. Tahap ini tidak mengubah `digits.json`, `curves.json` atau alignment.

- `data/interpreted/<sampel>/triplets.json`: `lines[].triplets` berisi kelompok diterima. `digit_ids` dan `beam_ids` berlaku pada `line_id` yang sama. `duration_multiplier` menyimpan rasio 2/3 sebagai pembilang dan penyebut, bukan durasi absolut.
- `review_candidates` menyimpan kelompok meragukan beserta `review_reasons` tanpa rasio. `unpaired_markers` berisi bentuk tegak yang tidak mempunyai dua lengan pengapit yang cocok; bentuk ini belum dibaca OCR.
- `data/debug/interpretation/triplets/<sampel>/`: `overlay.png` menampilkan penanda hijau, pengapit dan anggota biru, beam ungu, serta kandidat review jingga. Periksa `*_upper.png` dan tiga potongan OCR per kandidat untuk menelusuri kesalahan.
- `data/annotations/triplets.json` memakai kotak penanda pada gambar asli, nilai penanda, dan nomor digit mulai 1 per baris. `[]` adalah baris negatif yang diperiksa. Hasil per baris dan ringkasan tersedia di `data/debug/interpretation/evaluation/triplets_metrics.json`.

## Menjalankan tahap 7C — penyempurnaan alignment

Setelah tahap 6, 7A dan 7B, buka [07c_alignment_refinement.ipynb](notebooks/07c_alignment_refinement.ipynb) dan pilih **Run All**. Tidak ada pelatihan atau OCR ulang. Tahap 6 dan 7C memakai [solver yang sama](src/notation_detection/alignment.py). Tahap 7C hanya membaca baseline `data/aligned/`.

- `data/interpreted/<sampel>/notation.json` menggabungkan digit, titik, beam, birama, kurva, triplet dan pasangan baru per bait. `changes` mencatat perubahan anggota berdasarkan `lyric_id`; `conflicts` menandai kurva yang terpecah atau tidak mendapat pasangan lengkap. `pending_curve_ids` berbeda dari peringatan pada lirik.
- `confirmed_ties` di notebook kosong secara default. Hanya setelah memeriksa gambar, tambahkan tuple `(nama_sampel, line_id, curve_id)` ke set tersebut. Hanya `tie_candidate` yang boleh dikonfirmasi. Periksa kembali ID jika deteksi berubah. Tanpa konfirmasi, nada sama tidak memaksa lirik digabung.
- Bandingkan `data/debug/alignment/<sampel>/overlay.png` dengan `data/debug/interpretation/refinement/<sampel>/overlay.png`. Warna pasangan mengikuti tahap 6. Kurva biru kehijauan menandakan bukti yang tidak tertunda, jingga perlu review, merah berkonflik dengan lirik. Kotak biru menunjukkan pengapit triplet diterima.
- `data/debug/interpretation/evaluation/refinement_metrics.json` membandingkan kedua hasil dengan anotasi `alignment.json` yang sama. Periksa `margin_changes`, relasi hilang atau berlebih, serta jumlah konflik. Pengali triplet disimpan per anggota, belum diterapkan pada durasi absolut.

## Menjalankan tahap 8A — analisis font 48 pt

Buka [08a_parnumation_analysis.ipynb](notebooks/08a_parnumation_analysis.ipynb) dengan kernel `.venv` dan pilih **Run All**. Tahap ini mandiri, tanpa OCR atau `notation.json`.

- Not memakai `assets/fonts/Parnumation3.0.ttf`. Lirik memakai Arial reguler dari `/System/Library/Fonts/Supplemental/Arial.ttf`. Untuk lokasi lain, jalankan `export ARIAL_TTF="/lokasi/Arial.ttf"` sebelum memulai Jupyter. Tidak ada substitusi font.
- Di `data/debug/parnumation/`, lihat `character_map.png`, `octave_experiments.png`, `beam_experiments.png` dan `legato_experiments.png`. Titik tengah pada **label** menandai spasi. Panel hanyalah simulasi 144 dpi.
- `font_metrics.json` memuat metrik kedua font dan pengukuran eksperimen. Baca [aturan karakter dan spasi](PARNUMATION.md) sebelum memakai hasilnya untuk layout.

## Menjalankan tahap 8B — kode Parnumation

Setelah 7C dan 8A, buka [08b_parnumation_encoding.ipynb](notebooks/08b_parnumation_encoding.ipynb) di `.venv` dan pilih **Run All**. Notebook membaca semua `data/interpreted/*/notation.json` dan metrik font tanpa mengulang OCR.

- `data/output/<sampel>/parnumation.txt` berisi satu baris kode per baris notasi. Buka sebagai UTF-8, gunakan font **Parnumation 3** dan pertahankan semua spasi. Ini versi padat, belum mengikuti posisi lirik.
- `data/output/<sampel>/parnumation.json` menyimpan kode, slot, lirik dan alignment. Periksa `encoding_review` serta peringatan sumber 7C sebelum menggunakan hasil.
- `data/debug/parnumation/encoding/<sampel>/preview.png` menampilkan not pada 48 pt; `data/debug/parnumation/encoding/metrics.json` merangkum cakupan dan alasan review. Lihat [aturan encoder](PARNUMATION.md) dan [metode 8B](FLOW.md#step-8b--encoding-parnumation).

## Menjalankan tahap 8C — tata letak slide 48 pt

Setelah 7C, 8A dan 8B, jalankan [08c_slide_layout.ipynb](notebooks/08c_slide_layout.ipynb) dengan kernel `.venv`. Gunakan file font yang sama dengan 8A, termasuk `ARIAL_TTF` jika diatur. Jalankan ulang 8B setelah mengubah hasil 7C.

- `data/output/<sampel>/layout.json` berisi `slides[].rows[]`. Gunakan `code` per fragmen, bukan TXT padat dari 8B. Koordinat `x` dan `baseline` dalam poin dari kiri atas slide. `lyrics[].runs[]` menyimpan posisi, teks dan ID tiap token lirik. Spasi antar kata dinyatakan oleh jarak, bukan karakter tambahan pada lirik.
- Periksa `data/debug/parnumation/layout/<sampel>/slide_01.png` dan slide berikutnya. Setiap sampel dimulai pada slide baru. Jika satu kelompok tidak muat, notebook berhenti tanpa mengecilkan huruf. Periksa pengelompokan 7C dan [aturan pemenggalan](FLOW.md#step-8c--tata-letak-slide-48-pt).
- `data/debug/parnumation/layout/metrics.json` merangkum jumlah baris sumber, fragmen, slide, slot kosong, token, jangkar dan relasi per sampel. Ini bukan validasi PowerPoint.

## Menjalankan tahap 8D — validasi render

Jalankan [08d_render_validation.ipynb](notebooks/08d_render_validation.ipynb) setelah 8C dengan `.venv` dan font yang sama. Diperlukan OpenCV, NumPy dan Pillow. Pertahankan gambar asli, `notation.json`, `font_metrics.json`, `layout.json` dan PNG slide 8C dari proses yang sama.

- Buka `data/debug/parnumation/validation/<sampel>/slide_NN_overlay.png`. Merah menandai masalah tinta, garis, batas atau benturan; jingga menandai perbedaan bentuk; hijau berarti tidak ada temuan untuk elemen itu.
- `slide_NN_comparison.png` memasangkan crop asli di kiri dan hasil render di kanan. Periksa baris dan ID yang ditandai sebelum mengubah aturan. Skor bentuk rendah tidak membuktikan OCR salah.
- `report.json` per sampel menyimpan lokasi, skor, alasan dan daftar simbol tanpa pasangan. `data/debug/parnumation/validation/metrics.json` merangkum seluruh sampel. Peringatan 7C–8C tetap berlaku. Lihat [metode 8D](FLOW.md#step-8d--validasi-render).

## Menjalankan tahap 9A — ekspor PowerPoint

Setelah 8C, periksa hasil 8D lalu buka [09a_pptx_export.ipynb](notebooks/09a_pptx_export.ipynb) dengan kernel `.venv` dan pilih **Run All**. Notebook memakai seluruh `data/output/*/layout.json` dan `font_metrics.json` dari 8A. Hasil ekspor sebelumnya ditimpa, jadi simpan salinan sebelum menyunting.

- `data/output/notation.pptx`: semua sampel dalam urutan numerik. `data/output/<sampel>/<sampel>.pptx`: presentasi terpisah per gambar.
- Pasang **Parnumation 3** dan **Arial reguler** pada perangkat yang membuka slide. Font tidak disematkan. Pilih kotak `Not` di Selection Pane untuk mengedit satu fragmen not. Tiap token lirik memiliki kotak tersendiri. Jangan hapus spasi di dalam kode not.
- `data/debug/parnumation/pptx/export_metrics.json`: hasil pembacaan ulang tiap berkas dan ringkasan peringatan 8D jika tersedia. [Metode dan batas validasi](FLOW.md#step-9a--ekspor-powerpoint).

## Menjalankan tahap 9B — validasi visual PowerPoint

Setelah 8C, 8D dan 9A, buka [09b_powerpoint_validation.ipynb](notebooks/09b_powerpoint_validation.ipynb) di `.venv` dan pilih **Run All**. Gunakan semua hasil dari proses yang sama.

- Di macOS, pasang kedua font dan Microsoft PowerPoint. Izinkan aplikasi yang menjalankan Jupyter mengontrol PowerPoint melalui **Privacy & Security → Automation** bila diminta. Notebook membuka salinan sementara `data/output/notation.pptx`, mengekspornya ke PDF dan hanya menutup salinan tersebut.
- Alternatif tanpa otomasi: ekspor presentasi gabungan dari PowerPoint sebagai PDF slide penuh, satu slide per halaman, tanpa margin cetak. Atur `POWERPOINT_PDF` ke jalur PDF sebelum memulai kernel. Hapus variabel untuk kembali ke ekspor otomatis. Asal PDF manual tidak dapat diverifikasi.
- Buka `data/debug/parnumation/pptx/validation/metrics.json`, periksa `summary.review_pages` lalu lihat `<sampel>/slide_NN.png` dan `slide_NN_diff.png` di folder yang sama. Merah = tinta 8C hilang, biru = tinta tambahan. Untuk temuan per simbol, `slide_NN_review.png` membandingkan crop 8C dan PowerPoint. Nomor halaman PDF bersifat global, nomor PNG lokal per sampel. Lihat [metode dan toleransi](FLOW.md#step-9b--validasi-visual-powerpoint).

## Menjalankan tahap 10A — profil template Mazmur

Letakkan `Mzm BPI 3 Januari 2027.pptx` di akar proyek, lalu jalankan [10a_template_analysis.ipynb](notebooks/10a_template_analysis.ipynb) di `.venv`. Tidak perlu menjalankan OCR, layout atau ekspor 9A terlebih dahulu.

- Default: PowerPoint macOS membuka salinan sementara dan mengekspor PDF. Instal Parnumation 3 dan Arial pada perangkat ekspor. Bila perlu, izinkan Automation seperti pada 9B. Alternatif: atur `TEMPLATE_PDF` sebelum menjalankan Jupyter ke **PDF lengkap** dari presentasi acuan yang sama, bukan PDF gabungan hasil 9B.
- [Profil Mazmur](assets/templates/mazmur.json) menyimpan gaya dan baseline dalam poin, tanpa teks lagu. `Run All` menulis ulang profil. Untuk acuan lain, ubah `reference`, `slide_number` (mulai 1) dan `profile_name` sekaligus.
- Periksa `data/debug/templates/mazmur/reference.png` dan `measurements.json`. Lihat [metode 10A](FLOW.md#step-10a--ekstraksi-gaya-template) untuk batas template yang didukung.

## Menjalankan tahap 10B — tata letak Mazmur

Dengan kernel `.venv`, jalankan [10b_template_layout.ipynb](notebooks/10b_template_layout.ipynb) setelah 7C, 8A dan 8B. Gunakan `assets/templates/mazmur.json` dari 10A. PowerPoint dan presentasi asli tidak dibutuhkan untuk tahap ini. Gunakan `ARIAL_TTF` seperti pada 8C.

- `data/output/templates/mazmur/<sampel>/layout.json` berisi kode not, token lirik, posisi absolut, gaya dan identitas baris asal.
- `data/debug/templates/mazmur/layout/<sampel>/slide_NN.png` adalah pratinjau; periksa `data/debug/templates/mazmur/layout/metrics.json` untuk jumlah pergeseran jangkar dan irisan tinta.
- Lihat [metode dan batas 10B](FLOW.md#step-10b--tata-letak-mazmur). Gunakan notebook 10C untuk ekspor layout ini.

## Menjalankan tahap 10C — PowerPoint Mazmur

Jalankan [10c_template_pptx.ipynb](notebooks/10c_template_pptx.ipynb) di `.venv` setelah 10B. Gunakan profil dan metrik font 8A yang sama. **Run All** menulis ulang keluaran bertema berikut:

- Gabungan: `data/output/templates/mazmur/notation.pptx`.
- Per gambar: `data/output/templates/mazmur/<sampel>/<sampel>.pptx`.
- [Audit struktur dan warna](FLOW.md#step-10c--ekspor-powerpoint-mazmur): `data/debug/templates/mazmur/pptx/export_metrics.json`.

Pasang Parnumation 3 dan Arial pada perangkat presentasi. Font tidak disematkan. Presentasi acuan hanya diperlukan untuk membuat ulang profil 10A.

## Menjalankan tahap 10D — validasi visual Mazmur

Jalankan [10d_template_validation.ipynb](notebooks/10d_template_validation.ipynb) di `.venv` setelah 10C. Gunakan font dan `ARIAL_TTF` seperti pada 10B. Di macOS, izinkan Automation PowerPoint seperti pada 9B dan biarkan Mac tidak terkunci selama ekspor agar AppleEvent tidak mengalami timeout. Untuk ekspor manual, atur `MAZMUR_PDF` sebelum menjalankan Jupyter ke PDF seluruh slide `data/output/templates/mazmur/notation.pptx` dari PowerPoint, bukan PDF acuan atau 9A.

Buka `data/debug/templates/mazmur/pptx/validation/metrics.json`. `summary.review_pages` berisi nomor halaman gabungan. Cari `sample` dan `slide` pada `pages` untuk membuka `<sampel>/slide_NN.png` di folder validasi. Lihat `_diff.png` untuk tinta hilang (merah) atau tambahan (biru), dan `_review.png` bila ada temuan per simbol. [Metode dan toleransi 10D](FLOW.md#step-10d--validasi-visual-mazmur).

## Menjalankan tahap 10E — koreksi tipografi PowerPoint

Setelah 10D, buka [10e_powerpoint_typography.ipynb](notebooks/10e_powerpoint_typography.ipynb) di `.venv`. Jalankan dengan font dan versi PowerPoint yang sama, Mac tidak terkunci. Tahap ini memerlukan PDF asli 10D, laporan dan PNG 10D, layout dan pratinjau 10B, serta metrik 8A. Ekspor 10C tidak ditimpa.

- PPTX gabungan: `data/output/templates/mazmur/calibrated/notation.pptx`. Per sampel: `calibrated/<sampel>/<sampel>.pptx` di bawah direktori Mazmur yang sama.
- Perbandingan sebelum dan sesudah: `data/debug/templates/mazmur/pptx/calibrated/metrics.json`. Panel kurva dalam subfolder sampel menampilkan 10B, 10D, lalu 10E dari atas ke bawah.
- Mode manual: `MAZMUR_PDF` menunjuk PDF asli 10C untuk kalibrasi. Jalankan sampai sel ekspor, ekspor **PPTX terkoreksi** menjadi PDF di PowerPoint, atur `os.environ['MAZMUR_CALIBRATED_PDF']` ke path PDF baru dalam kernel, lalu lanjutkan sel render dan audit. Jangan memakai PDF yang sama untuk keduanya.

Lihat [metode kalibrasi](FLOW.md#step-10e--koreksi-tipografi-powerpoint). Ulangi kalibrasi bila renderer atau font berubah.

## Aplikasi web lokal (11C)

Dari root proyek, pasang dependensi ke `.venv` yang sama, lalu jalankan server:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Buka [Notara](http://127.0.0.1:5050). Pilih atau seret 1–10 gambar PNG/JPG statis (maksimal 10 MB dan 12 megapiksel per gambar, 50 MB total). Periksa pratinjau, pilih potongan atas otomatis atau manual dalam piksel, lalu klik **Konversi ke PPTX**. Mode otomatis memakai crop acuan 11A, bukan deteksi kebocoran baru. Satu pengaturan berlaku untuk semua gambar yang dipilih.

Setiap gambar masuk antrean tersendiri. Pantau progres di **Hasil konversi**. **Perlu ditinjau** berarti PPTX sudah tersedia tetapi not atau lirik masih perlu diperiksa. Pasang Parnumation 3 dan Arial untuk membuka hasil.

**Aplikasi tidak menyimpan riwayat.** Unduh hasil sebelum memuat ulang, menutup halaman atau memulai konversi baru. **Hapus hasil** membuang seluruh unggahan aktif beserta revisinya. Berkas sementara yang ditinggalkan dibersihkan setelah 30 menit tanpa kontak dengan halaman. Berkas yang sudah diunduh tetap ada.

Server ini khusus satu pengguna di komputer lokal, tanpa autentikasi. Jangan mengekspos server ke jaringan. Web tidak membaca atau menulis `data/jobs/`. Hasil lama dan keluaran CLI di sana tidak dihapus. Lihat [metode 11C](FLOW.md#step-11c--aplikasi-flask-lokal).

## Editor partitur (11D)

1. Dari **Hasil konversi**, klik **Edit**. Pekerjaan yang gagal setelah partitur terbentuk juga bisa dibuka. Jika gagal sebelum tahap itu, perbaiki masukan dan unggah ulang.
2. Pilih kotak pada gambar asli atau baris yang ingin dikoreksi. Kotak kuning menandai hasil yang perlu diperiksa, bukan kepastian bahwa OCR salah. Matikan **Deteksi** untuk melihat gambar tanpa kotak.
3. **Not & tanda:** ganti angka `0–7` dan oktaf `−2` sampai `+2`. Nada istirahat `0` tidak memakai titik oktaf. Tambah atau hapus titik durasi dan garis birama. **Garis ketukan & triol:** pilih awal, akhir dan tingkat beam. Jika pengapit terpotong, periksa tiga not yang disarankan lalu pilih **Konfirmasi triol** hanya jika benar. Untuk rentang lain pilih tiga not berurutan dan klik **+ Tambah triol**. Klik **Hapus** untuk membatalkan kelompok. **Lirik:** perbaiki teks tiap suku kata atau kosongkan tanda baca dan tanda hubung yang keliru.
4. Klik **Perbarui** untuk melihat slide Mazmur tanpa menyimpan atau mengulang OCR. Gunakan panah untuk berpindah slide. Pilih **Simpan revisi**, lalu **Unduh**. Perubahan yang belum disimpan hilang jika halaman ditutup.

Revisi berada di folder sementara unggahan aktif. Pilih **Kembali ke hasil** untuk mengunduh revisi terakhir atau menggabungkannya dengan gambar lain. Pratinjau Pillow memakai metrik 10B, bukan render PowerPoint native. Jumlah digit dan suku kata mengikuti deteksi awal. [Metode dan batas 11D](FLOW.md#step-11d--editor-dan-pratinjau-slide).

## Ekspor dan unduhan (11E)

Klik **Unduh** di hasil konversi atau editor. Pilih **Slide PowerPoint** untuk PPTX Mazmur, **Teks Parnumation** untuk kode not ringkas per baris, **Kode Parnumation** untuk JSON berisi kode dan relasi lirik, atau **Partitur terstruktur** untuk JSON berisi simbol dan koordinat. Simpan koreksi di editor terlebih dahulu.

Untuk satu presentasi dari beberapa gambar, unggah semuanya sekaligus, centang 2–10 hasil selesai sesuai urutan yang diinginkan, lalu klik **Gabungkan PPTX**. Gunakan ↑ dan ↓ untuk mengubah urutan gambar, lalu klik **Unduh PPTX gabungan**. Setiap gambar menyertakan seluruh slide-nya. `Mazmur-gabungan.pptx` masuk ke lokasi unduhan browser, bukan folder pekerjaan. Pasang Arial dan Parnumation 3 di komputer presentasi. [Metode dan batas 11E](FLOW.md#step-11e--ekspor-dan-unduhan).

## Pengujian end-to-end (11F)

Jalankan dari akar proyek tanpa menyalakan server. Pengujian memakai model OCR asli dan folder pekerjaan sementara.

```bash
PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -p test_end_to_end.py -v
```

Untuk ikut membandingkan hasil dengan notebook, tambahkan `CHECK_NOTEBOOKS=1` di depan perintah. Siapkan `data/output/sampel1` sampai `sampel9` dari 8B serta PPTX individual dan gabungan di `data/output/templates/mazmur/calibrated/` dari 10E. Tanpa opsi ini hanya uji pembanding notebook yang dilewati. Dengan opsi aktif, acuan yang hilang membuat uji gagal.

Lihat [metode, hasil dan batas interpretasi](FLOW.md#step-11f--pengujian-end-to-end). Lulus uji ekspor tidak menggantikan pemeriksaan not dan lirik.

## Profil produksi (12A)

Notebook dan aplikasi lokal tetap memakai `.venv` serta `requirements.txt`. Untuk server, gunakan **lingkungan Python 3.11 bersih** dan [requirements-prod.txt](requirements-prod.txt). Jangan menumpuk kedua profil: masing-masing memasang penyedia `cv2` berbeda.

Siapkan folder model `en_PP-OCRv5_mobile_rec` berisi `inference.yml`, `inference.json` dan `inference.pdiparams` dari sumber tepercaya. Setelah konversi pertama pada profil notebook, salin seluruh folder dari `~/.paddlex/official_models/en_PP-OCRv5_mobile_rec` ke mesin tujuan. Profil produksi tidak mengunduh model. Siapkan Arial reguler dengan lisensi yang sesuai, serta aset proyek termasuk Parnumation 3, bank digit dan kalibrasi Mazmur.

```bash
# Dalam lingkungan produksi yang sudah diaktifkan, dari akar proyek
python -m pip install -r requirements-prod.txt
python -m pip check
export NOTARA_MODEL_DIR="$HOME/.paddlex/official_models/en_PP-OCRv5_mobile_rec"
export ARIAL_TTF="/lokasi/font/Arial.ttf"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
PYTHONPATH=src python -m notation_detection data/sample/sampel11.png
```

Sesuaikan kedua jalur dengan lokasi aktual. Untuk pengujian, jalankan `PYTHONPATH=src:. python -m unittest discover -s tests -v`. Tambahkan `CHECK_NOTEBOOKS=1` jika berkas pembanding 8B dan 10E tersedia. Untuk kembali ke profil notebook, gunakan `.venv` pengembangan tanpa `NOTARA_MODEL_DIR`.

[Metode dan pengukuran 12A](FLOW.md#step-12a--profil-produksi-hemat-memori) mencakup inferensi CPU, bukan deployment atau jaminan kecukupan RAM VPS. Jangan membuka server pengembangan Flask ke internet.

## Docker dan Gunicorn (12B)

Image Docker memakai **ONNX Runtime**, bukan PaddlePaddle. Gunakan Docker Buildx dari akar proyek. Ekspor model [12A](#profil-produksi-12a) satu kali di mesin build dan ulangi hanya jika bobot atau konfigurasi ekspor berubah. Gunakan dua folder berbeda untuk sumber dan hasil. Untuk VPS, transfer hanya `inference.onnx` dan `inference.yml` dari folder hasil, bukan cache konverter.

```bash
PADDLE_MODEL="$HOME/.paddlex/official_models/en_PP-OCRv5_mobile_rec"
ONNX_MODEL="$HOME/.local/share/notara/en_PP-OCRv5_mobile_rec"
docker buildx build --platform linux/amd64 --target model \
  --build-context "ocr=$PADDLE_MODEL" --output "type=local,dest=$ONNX_MODEL" .
```

Bangun image layanan secara terpisah. BuildKit melewati konverter. Perintah build dan run membaca tag dari [VERSION](VERSION). Untuk rilis baru, ubah nomor `MAJOR.MINOR.PATCH` di berkas itu sebelum build. Pasang folder hasil dan Arial reguler berlisensi hanya-baca untuk UID 10001. Sesuaikan jalur host (contoh macOS).

```bash
export ARIAL_TTF="/System/Library/Fonts/Supplemental/Arial.ttf"
docker buildx build --load --platform linux/amd64 -t "notara:$(cat VERSION)" .
docker run -d --rm --name notara --platform linux/amd64 \
  -p 127.0.0.1:8000:8000 --stop-timeout 40 \
  --mount "type=bind,src=$ONNX_MODEL,dst=/models/en_PP-OCRv5_mobile_rec,readonly" \
  --mount "type=bind,src=$ARIAL_TTF,dst=/fonts/Arial.ttf,readonly" \
  "notara:$(cat VERSION)"
docker inspect -f '{{.State.Health.Status}}' notara
docker logs notara
```

Buka `http://127.0.0.1:8000`, unggah satu gambar dan uji unduhan PPTX. Status `healthy` hanya menguji HTTP, bukan inferensi. Gunakan `docker stats --no-stream notara` saat konversi dan `docker stop notara` setelah mengunduh hasil. Unggahan tidak dipertahankan saat container dihapus.

Target Azure adalah `linux/amd64`. Untuk uji native Apple Silicon, gunakan `linux/arm64` saat membangun dan menjalankan image layanan; model hasil ekspor dapat dipakai lintas arsitektur. Jangan publikasikan port ke internet atau menambah worker/replika. [Metode dan ukuran image](FLOW.md#step-12b--docker-dan-gunicorn).

## Docker Compose dan Traefik (12C)

[Compose](compose.yaml) menjalankan satu container Notara di jaringan eksternal `proxy`. Tidak ada port host, Traefik kedua, volume riwayat, atau build otomatis di VPS. Siapkan image bertag sesuai [VERSION](VERSION), model ONNX dan Arial dari [12B](#docker-dan-gunicorn-12b) di mesin Docker.

```bash
cp -n .env.example .env
docker inspect -f '{{(index .NetworkSettings.Networks "proxy").IPAddress}}' traefik-traefik-1
```

Isi `.env` sesuai [contoh](.env.example): hostname DNS tanpa `https://`, IP internal Traefik dari perintah di atas, serta jalur absolut folder model dan font. Variabel shell mengalahkan `.env`; hapus ekspor lama jika berpindah mesin. Jalankan dari akar proyek:

```bash
export NOTARA_VERSION="$(cat VERSION)"
docker compose config --quiet
docker compose up -d --pull never
docker compose ps
docker compose logs --tail 50 notara
```

**Akses publik tanpa login.** Router pada contoh nonaktif secara default. Untuk membuka akses, arahkan DNS ke Traefik, set `TRAEFIK_ENABLE=true` dan jalankan ulang `docker compose up -d --pull never`. Gunakan image yang sudah dibangun ulang untuk 12D. Traefik harus menyediakan `websecure`, resolver `letsencrypt` dan redirect HTTP ke HTTPS. Jaringan `proxy` harus tepercaya karena container lain dapat menjangkau Gunicorn secara langsung. Jangan tambahkan `ports` ke layanan.

Periksa kembali `NOTARA_PROXY_IP` setelah Traefik dibuat ulang. Jika IP berubah, perbarui `.env` dan jalankan ulang Compose agar permintaan HTTPS dengan `Origin` yang benar tidak ditolak. Baca ulang `VERSION` saat berganti rilis. Unduh hasil sebelum mengganti container atau menjalankan `docker compose down`. Lihat [metode dan batas 12C](FLOW.md#step-12c--docker-compose-dan-traefik).

## Batas layanan publik (12D)

Tanpa akun atau riwayat. Jangan membagikan tautan editor atau unduhan: siapa pun yang memiliki ID pekerjaan dapat mengakses hasil selama masih aktif. Hindari mengunggah materi rahasia.

- **HTTP 429:** maksimal empat percobaan unggah per IP dalam 60 detik, termasuk unggahan tidak valid. Pengguna di Wi-Fi yang sama dapat berbagi kuota. Tunggu sesuai pesan sebelum mencoba lagi. Traefik juga membatasi lonjakan permintaan.
- **HTTP 503:** maksimal 16 gambar dalam antrean termasuk yang diproses, 32 gambar aktif termasuk hasil. Satu unggahan diterima atau ditolak seluruhnya. Pilihan gambar tetap tersedia jika ditolak. Tunggu atau kurangi jumlah gambar.
- **Editor:** maksimal 50 penyimpanan per pekerjaan publik. Unduh hasil sebelum menutup halaman. Pekerjaan kedaluwarsa setelah 30 menit tanpa akses atau maksimal dua jam sejak dibuat meskipun tab tetap terbuka. Gunakan **Hapus hasil** jika sudah selesai.

[Metode, batas proxy dan pengujian 12D](FLOW.md#step-12d--batas-layanan-publik).

## Deployment Azure (12E)

Layanan [Notara](https://notara.flow-app.my.id/) berjalan dari `/srv/notara` di VPS Linux AMD64. Image dibangun di luar VPS sesuai [12B](#docker-dan-gunicorn-12b). Gunakan tag baru di `VERSION` untuk setiap rilis agar versi sebelumnya tetap tersedia. Tetapkan `VPS` ke alias SSH tujuan. Dari akar proyek:

```bash
set -o pipefail
docker save "notara:$(cat VERSION)" | gzip -1 | ssh "$VPS" 'docker load'
```

Siapkan `compose.yaml`, `VERSION`, `.env` privat, folder model ONNX dan font berlisensi sesuai [12C](#docker-compose-dan-traefik-12c). Verifikasi checksum berkas setelah transfer. Jangan menyalin seluruh repositori, cache build, unggahan atau kunci SSH. Sebelum mengganti versi, simpan konfigurasi dan aset rilis lama di lokasi privat. Penggantian container memutus pekerjaan aktif.

Di VPS, setelah berkas rilis siap:

```bash
cd /srv/notara
export NOTARA_VERSION="$(cat VERSION)"
docker compose config --quiet
docker compose up -d --pull never --wait --wait-timeout 60
docker compose ps
curl -fsSI https://notara.flow-app.my.id/
```

Uji unggah, unduh dan hapus menggunakan gambar nonrahasia. Jika perlu menutup akses, jalankan `TRAEFIK_ENABLE=false docker compose up -d --pull never --wait` di shell yang sama. Untuk rollback, pulihkan `VERSION`, konfigurasi dan aset sebelumnya, lalu ulangi perintah dari `cd /srv/notara`. Jika belum ada rilis sebelumnya, gunakan `docker compose down` untuk menghentikan Notara tanpa menghentikan Traefik. [Metode dan verifikasi 12E](FLOW.md#step-12e--deployment-azure).

## Performa Azure (12F)

Empat konversi latihan pada rilis `0.0.1` berhasil melalui HTTPS. Saat dua gambar satu baris dikirim bersamaan, kedua unduhan selesai dalam 2,66 detik sejak pengiriman. OCR tetap berjalan bergantian. Halaman utama merespons dengan median 40 ms selama pengujian.

Pertahankan satu worker OCR dan batas container 512 MiB untuk beban ringan. Hasil ini bukan jaminan waktu proses, kapasitas 16 konversi serentak, ataupun keamanan memori untuk sepuluh gambar 12 MP. Lihat [metode, hasil per skenario dan batas pengukuran](FLOW.md#step-12f--performa-azure).

## Konversi dari terminal (11B)

Dari root proyek setelah memasang dependensi dan font seperti pada 11A:

```bash
PYTHONPATH=src .venv/bin/python -m notation_detection data/sample/sampel5.png
```

Tambahkan path gambar lain dipisahkan spasi untuk memprosesnya berurutan. `--crop-top 8` mengganti crop otomatis untuk semua gambar dalam perintah itu. `--jobs-dir folder` mengganti lokasi penyimpanan. Setiap gambar mendapat ID baru, termasuk ketika nama file sama.

- Buka `data/jobs/<id>/output/notation.pptx`. Di sebelahnya ada `parnumation.txt`, `parnumation.json` dan `layout.json`.
- Lihat `status.json` di folder pekerjaan untuk progres, tahap yang gagal, jumlah slide dan `needs_review`. Jika ada digit yang belum terbaca, periksa `interpreted/<nama-tanpa-ekstensi>/notation.json`. PPTX tidak diterbitkan jika encoding atau audit gagal.
- Perintah mencetak lokasi PPTX yang berhasil, melanjutkan gambar lain bila ada kegagalan, lalu keluar dengan kode 1 jika ada yang gagal. Folder pekerjaan menyimpan salinan sumber dan hasil antara secara lokal hingga dihapus sendiri.

Dari Python, `folder = pipeline.convert('input.png', on_progress=print)` menjalankan alur yang sama dan mengembalikan `Path` folder pekerjaan. Saat gagal, exception diteruskan setelah status tersimpan. Lihat [alur 11B](FLOW.md#step-11b--konversi-mandiri-per-pekerjaan).

## Konversi satu gambar (11A)

Dari root proyek dengan `.venv` aktif, jalankan `PYTHONPATH=src python` lalu:

```python
from notation_detection.pipeline import NotationPipeline

pipeline = NotationPipeline()
result = pipeline.process(image_path='data/sample/sampel5.png', template='mazmur')
print(result.notation['needs_review'])
result.export_pptx('data/output/mazmur.pptx')
```

Ganti `image_path` dengan lokasi gambar sendiri. Gunakan kembali `pipeline` untuk berkas berikutnya. Model PaddleOCR diunduh saat pertama kali dipakai. Siapkan Arial reguler (`ARIAL_TTF` bila tidak di lokasi standar macOS) dan Parnumation 3. Tidak perlu notebook, folder anotasi, presentasi acuan atau aplikasi PowerPoint saat konversi.

- Gambar baru memakai Otsu tanpa crop. Bila tepi atas bocor, impor `PreprocessConfig` dari `notation_detection.preprocessing` lalu berikan `config=PreprocessConfig(crop_top_px=8)` ke `process()` sesuai jumlah piksel yang perlu dibuang. Sampel acuan dikenali berdasarkan isi berkas, bukan namanya.
- `result.notation` berisi not, simbol, lirik, posisi dan relasi. `result.encode()` menghasilkan kode Parnumation dan `result.layout()` menghasilkan koordinat slide. Tinjau digit kosong sebelum ekspor; encoder tidak menebaknya.
- `export_pptx()` menulis ke lokasi yang diminta dan mengaudit objek slide. [Alur 11A](FLOW.md#step-11a--pipeline-python-untuk-satu-gambar) menjelaskan bank referensi, pemuatan OCR dan batas audit.

## Keputusan utama

- Gunakan OpenCV untuk bentuk dan tata letak, PaddleOCR untuk membaca angka dan lirik, lalu analisis hubungan antarelemen berdasarkan koordinat. Pengenalan simbol musik (OMR) membutuhkan konteks yang tidak diberikan OCR teks saja.
- Simpan hasil sebagai struktur data terlebih dahulu. Jangan langsung menyusun string Parnumation: setelah posisi dan hubungan simbol hilang, sulit membetulkan durasi atau menyelaraskan lirik.
- Aplikasi Flask, CLI dan notebook berbagi modul inferensi `src/notation_detection/`. Notebook menambahkan eksperimen, visualisasi dan evaluasi.

## Sebelas sampel acuan

Nomor mengikuti urutan analisis awal. Sampel 1–9 berasal dari tangkapan layar 2026-12-27, sampel 10–11 dari 2026-12-28. Waktu di setiap judul merujuk ke nama file asli.

### Sampel 1 — Notasi dasar (11.19.56)

![Dua baris not dan lirik dengan titik serta garis birama](data/sample/sampel1.png)

Angka relatif renggang, titik oktaf atas, titik durasi, garis ketukan tunggal, birama tunggal dan penutup. Mulai di sini: pisahkan dua pasangan baris not–lirik dan bedakan titik di atas angka dari titik di sampingnya.

### Sampel 2 — Ketukan bertingkat (11.20.22)

![Angka berdekatan dan garis ketukan bertingkat](data/sample/sampel2.png)

Ada titik oktaf bawah, angka rapat seperti `35` dan `56`, serta garis tunggal dan ganda dengan rentang berbeda. Satu garis dapat menaungi titik durasi dan angka sekaligus. Uji apakah `35` terbaca sebagai dua not dan apakah garis tingkat kedua hanya berlaku pada sebagian kelompok. Satu suku kata bisa mencakup beberapa not.

### Sampel 3 — Gambar berderau (11.21.05)

![Tiga pasangan baris dengan garis tipis dan jarak tidak seragam](data/sample/sampel3.png)

Garis tipis dan terputus, bintik noise, simbol berdekatan, jarak antarangka tidak seragam, serta tiga pasangan baris dengan baris terakhir pendek. Uji apakah filter mempertahankan titik asli dan apakah segmentasi menemukan baris pendek. Hindari ukuran kernel tetap dalam piksel.

### Sampel 4 — Lengkungan di bawah not (11.21.39)

![Garis lengkung pendek dan panjang di bawah angka](data/sample/sampel4.png)

Angka ramping dan beberapa lengkungan, termasuk satu yang melewati garis birama. Deteksi kurva terpisah dari garis lurus. Simpan kedua ujungnya dan not yang dihubungkan. Jangan memotong kurva saat membagi birama atau langsung menganggap semua lengkungan berarti hal yang sama (slur/tie).

### Sampel 5 — Triplet (11.23.17)

![Kelompok triplet dengan angka penanda di atas garis](data/sample/sampel5.png)

Triplet dan ketukan biasa bercampur dalam satu baris. Ada titik oktaf bawah dan dua pasangan baris not–lirik. Bedakan `3` kecil di atas garis kelompok dari not `3` di baris utama berdasarkan tinggi, posisi vertikal, dan bentuk di sekitarnya.

### Sampel 6 — Slur dekat lirik dan angka 0 (13.21.13)

![Notasi dengan tanda istirahat dan slur lintas birama](data/sample/sampel6.png)

Dua pasangan baris. Slur kedua bersentuhan dengan rentang Y lirik tanpa baris putih di antaranya. Periksa juga titik di atas angka `1`. Bagian slur pertama masih terputus pada mask Otsu; gunakan grayscale sebagai pembanding saat mendeteksi lengkungan.

### Sampel 7 — Batang tipis dan tanda tambahan (13.22.18)

![Angka ramping, garis bertingkat, dan tanda mirip apostrof](data/sample/sampel7.png)

Bedakan angka `1` dari garis birama tipis. Tanda mirip apostrof sebelum birama di baris kedua dipertahankan sebagai `breath_mark_candidate` (ungu), bukan titik musik. Maknanya belum dikonfirmasi.

### Sampel 8 — Garis bertingkat yang menyatu (13.25.03)

![Kelompok ketukan bertingkat, titik oktaf atas, dan angka 0](data/sample/sampel8.png)

Periksa bahwa tingkat kedua di atas tiga angka `6` hanya mencakup dua angka terakhir. Empat angka `1` di awal baris kedua memiliki titik oktaf atas. Tanda mirip apostrof di baris pertama juga dipertahankan.

### Sampel 9 — Lirik pendek dan angka 0 di bawah garis (13.26.38)

![Dua baris dengan lirik terakhir mi.](data/sample/sampel9.png)

Pada evaluasi terpisah pertama, titik huruf `i` dalam `mi.` memicu label notasi. Setelah perbaikan, gambar ini menjadi kasus regresi, bukan lagi data uji independen. Angka `0` perlu dipertahankan sebagai kandidat digit hingga OCR membaca nilainya.

### Sampel 10 — Digit berdempetan di bawah beam bertingkat (13.37.18)

![Angka 5 dan 6 menyatu pada kata lu](data/sample/sampel10.png)

[Step 11C.1](FLOW.md#step-11c1--pemisahan-digit-berdempetan) memisahkan `56` di atas `lu` menjadi dua not sebelum menentukan relasi titik dan lirik. Sampel ini menguji regresi, bukan tambahan bank digit. Jalankan `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_touching_digits.py` untuk menguji dengan OCR asli.

### Sampel 11 — Pengapit triol terpotong (21.56.59)

![Garis ketukan menempel pada not pertama kelompok 1 7 6](data/sample/sampel11.png)

Unggah ulang gambar jika hasil lama berhenti di `digit_016`. Periksa baris pertama di editor. Garis dipisahkan dari digit dan kedua fragmen lengkung dipertahankan. Tanpa angka penanda yang terbaca, ekspor awal tidak menambahkan triol. [Metode dan batas 11F.1](FLOW.md#step-11f1--triol-terpotong).

## Alur pemrosesan

Panah penuh menunjukkan tahap yang dapat dijalankan. Panah putus-putus menunjukkan rencana. [FLOW.md](FLOW.md) menjelaskan metode, parameter, keputusan, dan batas evaluasi tiap tahap.

```mermaid
flowchart TD
    A[1. Preprocessing] --> B[2. Segmentasi baris]
    B --> C[3. Garis ketukan dan birama]
    C --> D[4. Titik dan kandidat angka]
    D --> E[5A. OCR angka dan template]
    B --> F[5B. OCR lirik dan posisi token]
    C --> G[6. Penyelarasan not dan lirik]
    D --> G
    E --> G
    F --> G
    D --> H[7A. Lengkungan bawah]
    E --> H
    C --> T[7B. Triplet]
    D --> T
    E --> T
    G --> R[7C. Penyempurnaan alignment]
    H --> R
    T --> R
    Fonts[Parnumation 3 dan Arial] --> A8[8A. Analisis font 48 pt]
    A8 --> I[8B. Encoder Parnumation]
    R --> I
    I --> L8[8C. Tata letak dan spasi]
    R --> L8
    A8 --> L8
    L8 --> V8[8D. Validasi render]
    R --> V8
    A8 --> V8
    Original[Gambar asli] --> V8
    L8 --> J[9A. Ekspor PPTX]
    A8 --> J
    V8 --> Audit9[Ringkasan audit]
    J --> Audit9
    J --> V9[9B. Validasi visual PowerPoint]
    Audit9 --> V9
    L8 --> V9
    V8 --> V9
    Ref[Slide 2 acuan dan PDF PowerPoint] --> T10[10A. Profil template]
    T10 --> L10[10B. Tata letak sesuai template]
    I --> L10
    L10 --> E10[10C. Ekspor bertema]
    T10 --> E10
    E10 --> V10[10D. Validasi terhadap acuan]
    L10 --> V10
    T10 --> V10
    V10 --> C10[10E. Koreksi tipografi dan audit ulang]
    L10 --> C10
    C10 --> P11[11A. API gambar ke PPTX]
    P11 --> J11[11B. Konversi mandiri per pekerjaan]
    J11 --> W11[11C. Aplikasi Flask lokal]
    W11 --> S11[11C.1. Pemisahan digit berdempetan di 4 dan 5A]
    S11 --> E11[11D. Editor dan pratinjau slide]
    S11 --> X11[11E. Unduh hasil atau gabungkan PPTX]
    E11 -->|Simpan revisi| X11
    X11 --> T11[11F. Pengujian end-to-end]
    T11 --> F11[11F.1. Triol terpotong]
    F11 --> P12[12A. Profil produksi hemat memori]
    P12 --> G12[12B. Docker dan Gunicorn]
    G12 --> C12[12C. Docker Compose dan Traefik]
    C12 --> D12[12D. Batas layanan publik]
    D12 --> E12[12E. Deployment Azure]
    E12 --> F12[12F. Performa Azure]
```

### 1. Preprocessing dan segmentasi

Tahap 1 menyimpan grayscale setelah crop serta mask biner setelah resize. Transformasi yang dicatat hanya crop atas dan skala, tanpa koreksi kemiringan. Tahap 2 memakai komponen terhubung dan skor geometri, bukan OCR. Proyeksi horizontal membantu memeriksa cakupan tinta. Tahap 3–4 hanya memodifikasi salinan baris notasi; tahap 5B membaca baris lirik langsung dari tahap 2 dan grayscale tahap 1.

### 2. Deteksi dan pengenalan elemen

| Elemen | Metode awal | Keputusan berdasarkan posisi |
| --- | --- | --- |
| Angka 0–7 | PaddleOCR dan korelasi template lintas gambar | Kandidat yang diduga berisi beberapa digit ditahan untuk review, bukan dipaksa menjadi satu angka. |
| Lirik | PaddleOCR, posisi CTC dan proyeksi tinta | Pisahkan segmen huruf, tanda hubung, dan tanda baca; simpan kotak masing-masing. |
| Garis ketukan | Morfologi horizontal | Ukur tumpang tindih rentang X garis dengan angka dan titik durasi di bawahnya. Simpan setiap tingkat beserta rentangnya. |
| Garis birama | Morfologi vertikal | Kelompokkan garis yang berdampingan; bedakan penutup dari angka `1` berdasarkan tinggi, bentuk, dan konteks. |
| Titik oktaf | Komponen terhubung | Cari titik di atas atau bawah angka dengan pusat X yang berdekatan. |
| Titik durasi | Komponen terhubung | Cari titik di sisi angka, dekat bagian bawah baris angka. Jangan hitung sebagai suku kata baru. |
| Kandidat slur/tie | Kontur, penggabungan fragmen dan regresi kuadratik | Hubungkan ujung kurva dengan not terdekat, termasuk lintas birama. Bandingkan nilai dan oktaf. |
| Triplet | Geometri pengapit dan OCR penanda | Cocokkan tiga digit di bawah pengapit dengan anggota beam utama. |

Fungsi OpenCV yang relevan: `cv2.getStructuringElement()`, `cv2.morphologyEx()`, `cv2.findContours()`, dan `cv2.connectedComponentsWithStats()`. Saring kandidat titik berdasarkan luas dan rasio lebar terhadap tinggi, lalu tentukan maknanya dari posisi. Periksa juga kemungkinan tanda baca lirik dan noise.

Evaluasi pengenalan digit hanya mencakup kandidat beranotasi. Periksa juga overlay tahap 4: digit yang hilang atau menyatu tidak bisa dinilai dari akurasi OCR saja.

### 3. Koordinat dan hubungan simbol

Gunakan koordinat gambar asli dalam piksel. Titik asal di kiri atas, X bertambah ke kanan dan Y ke bawah. Setiap `bbox` berbentuk `[x, y, width, height]`. Pusatnya `(x + width/2, y + height/2)`. Petakan hasil deteksi pada potongan gambar kembali lewat invers transformasi preprocessing. Simpan juga poligon OCR bila diperlukan untuk teks miring.

Contoh data **ilustratif**, bukan hasil pengukuran sampel. Pisahkan bukti deteksi dari interpretasi musik sehingga hasil bisa dikoreksi tanpa mengulang OCR.

```json
{
  "line_id": "line_01",
  "symbols": [
    {"id": "digit_01", "type": "digit", "value": "5", "bbox": [120, 45, 18, 32], "center": [129, 61], "confidence": 0.98},
    {"id": "dot_01", "type": "dot", "bbox": [127, 80, 4, 4]},
    {"id": "beam_01", "type": "beam", "bbox": [119, 34, 21, 2]}
  ],
  "notes": [
    {"id": "note_01", "digit_id": "digit_01", "value": "5", "octave": -1, "octave_dot_id": "dot_01", "beam_level": 1, "beam_ids": ["beam_01"], "lyric_id": "lyric_01"}
  ],
  "lyrics": [
    {"id": "lyric_01", "text": "la", "bbox": [118, 100, 22, 24]}
  ]
}
```

Simpan ID unik, jenis, nilai bila ada, posisi dan skor keyakinan bila tersedia. Beberapa not dapat menunjuk `lyric_id` yang sama. Gunakan `null` jika belum ada pasangan. Simpan hubungan garis, titik, lengkungan, dan triplet lewat ID agar rentang tiap kelompok dapat ditelusuri.

### 4. Menempatkan suku kata di bawah not

Tahap 6 memakai **Monotonic Alignment dengan Dynamic Programming**. Setiap bait diproses dari kiri ke kanan. Satu segmen boleh berhubungan dengan beberapa not berturutan. Angka `0` memutus kelompok, sedangkan titik durasi dan garis birama tidak menerima lirik. Garis penghubung pada overlay memperlihatkan posisi yang terbaca dari gambar; `target_x` menyimpan saran posisi untuk render nanti.

Tahap 7C menambahkan bukti slur dan kendala tie terkonfirmasi. Triplet tidak menentukan jumlah suku kata. Tahap 8A mengukur lebar karakter; [tata letak 8C](src/notation_detection/layout.py) memeriksa jarak antarsegmen dan batas slide berdasarkan ukuran tersebut.

### 5. Encoder dan keluaran

[Encoder 8B](src/notation_detection/parnumation.py) menghasilkan JSON dan TXT. Tahap 8C menambahkan JSON tata letak dan pratinjau PNG. Tahap 9A menghasilkan PPTX. HTML, DOCX dan PDF masih berupa rencana.

| Format | Fungsi |
| --- | --- |
| JSON | Sumber data untuk deteksi, koordinat, hubungan simbol, dan koreksi. |
| PPTX | Target utama: teks not Parnumation 3 dan lirik Arial, keduanya 48 pt dan dapat diedit. |
| TXT | Kode Parnumation dan lirik untuk disalin. Spasi tidak menjamin kesejajaran jika lebar font berbeda. |
| HTML | Preview dengan CSS absolute positioning atau SVG. Gunakan font Parnumation untuk not dan font teks biasa untuk lirik. |
| DOCX | Dokumen yang dapat disunting; gunakan tab stop atau tabel tanpa border berdasarkan ukuran font. |
| PDF | Hasil cetak dengan posisi tetap setelah tata letak diverifikasi. |

## Struktur folder yang diusulkan

Ini rancangan, bukan daftar modul yang sudah tersedia. Buat modul sesuai kebutuhan tiap fase.

```text
notation_detection/
├── run.py               # Server lokal
├── app/
│   ├── templates/
│   ├── static/
│   ├── __init__.py       # Factory Flask dan worker
│   ├── editor.py         # Koreksi, pratinjau dan penyimpanan revisi
│   ├── uploads.py        # Masa aktif dan pembersihan unggahan sementara
│   └── routes.py         # Unggahan, status dan unduhan
├── data/
│   ├── jobs/            # Hasil persisten CLI, bukan penyimpanan web
│   ├── sample/          # Gambar asli untuk eksperimen
│   ├── processed/       # Gambar hasil preprocessing dan mask
│   ├── segmented/       # Potongan baris dan layout.json per gambar
│   ├── detected/        # Garis, titik, kandidat angka, mask, dan salinan per baris notasi
│   ├── annotations/     # Label visual per gambar untuk template dan evaluasi
│   ├── recognized/      # Prediksi angka dan lirik per baris
│   ├── aligned/         # Hubungan not dan lirik per gambar
│   ├── interpreted/     # Kurva, triplet dan partitur terstruktur
│   ├── debug/           # Overlay deteksi dan hubungan simbol
│   └── output/          # Hasil ekspor
├── src/notation_detection/
│   ├── __main__.py      # Konversi dari terminal
│   ├── jobs.py          # Progres dan status pekerjaan
│   ├── preprocessing.py # Grayscale, crop dan binarisasi
│   ├── segmentation.py  # Pemisahan dan pemasangan baris
│   ├── lines.py         # Beam dan birama
│   ├── dots.py          # Titik dan kandidat digit
│   ├── digits.py        # Bank dan pengenalan digit
│   ├── lyrics.py        # Pengenalan lirik dan posisi token
│   ├── ocr.py           # PaddleOCR bersama
│   ├── lyric_alignment.py # Penyelarasan awal
│   ├── curves.py        # Lengkungan
│   ├── triplets.py      # Triplet
│   ├── refinement.py    # Partitur terstruktur
│   ├── storage.py       # Baca dan tulis JSON
│   ├── fonts.py         # Metrik font lokal
│   ├── alignment.py     # Solver dan evaluasi bersama tahap 6 dan 7C
│   ├── parnumation.py   # Encoder karakter dan rentang simbol tahap 8B
│   ├── layout.py        # Spasi dan koordinat slide tahap 8C
│   ├── render_validation.py # Audit tinta dan bentuk tahap 8D
│   ├── pptx_export.py   # Ekspor teks PowerPoint 9A dan 10C
│   ├── pptx_audit.py    # Audit struktur, warna dan koordinat PPTX
│   ├── powerpoint_validation.py # Audit PDF dan raster PowerPoint tahap 9B
│   ├── template_style.py # Ekstraksi gaya dan baseline tahap 10A
│   ├── template_layout.py # Tata letak Mazmur tahap 10B
│   ├── preview.py        # Render Pillow 10B dan 11D
│   ├── editing.py        # Validasi dan penerapan koreksi 11D
│   ├── template_validation.py # Validasi render Mazmur 10D
│   ├── powerpoint_typography.py # Kalibrasi advance dan sambungan 10E
│   ├── analysis/        # spatial.py, notation.py
│   ├── exporters/       # json_exporter.py, text_exporter.py, html_exporter.py
│   ├── models/          # bounding_box.py, symbol.py, note.py, lyric.py, score.py
│   ├── visualization/   # overlay.py
│   └── pipeline.py      # API konversi satu gambar
├── tests/
│   ├── test_end_to_end.py     # Unggah, OCR, revisi, ekspor dan pembanding notebook
│   ├── test_segmentation.py   # Keutuhan tinta antarbaris dan pengapit
│   ├── test_triplet_editing.py # Koreksi dan validasi triol
│   └── test_touching_digits.py # Regresi digit berdempetan
├── notebooks/
├── .dockerignore
├── .env.example
├── compose.yaml
├── Dockerfile
├── VERSION              # Tag image Docker
├── gunicorn.conf.py
├── requirements-core.txt # Paket bersama
├── requirements-server.txt # Flask, Gunicorn dan OpenCV headless beserta paket inti
├── requirements-prod.txt # Profil Paddle Inference di luar Docker
└── requirements.txt      # Pengembangan dan notebook
```

Jika kelak melatih model, pisahkan data latih, validasi, dan uji ke `data/train/`, `data/val/`, dan `data/test/`. Gunakan gambar baru di luar sebelas sampel regresi untuk mengukur generalisasi.

## Urutan pengerjaan

1. **Preprocessing dan visualisasi.** Mulai dari `sampel1.png`. Tampilkan gambar asli, hasil biner, mask, dan overlay kotak berwarna per jenis elemen. Bandingkan perubahan pada seluruh sampel.
2. **Segmentasi baris.** Target pasangan not–lirik sampel 1–9 berturut-turut: 2, 1, 3, 1, 2, 2, 2, 2, 2. Pastikan baris pendek tetap ditemukan.
3. **Garis ketukan dan birama.** Periksa cakupan tiap tingkat garis pada sampel 2 serta garis tipis pada sampel 3.
4. **Titik.** Bedakan oktaf atas, oktaf bawah, durasi, tanda baca, dan noise.
5. **OCR angka dan lirik.** Tandai kesalahan pengenalan dan kesalahan segmentasi secara terpisah. Cek khusus digit rapat dan tanda hubung.
6. **Analisis spasial dan penyelarasan.** Gambar garis penghubung not–suku kata pada overlay. Periksa urutan dan hubungan banyak not ke satu suku kata.
7. **Simbol kompleks.** Periksa lengkungan lintas birama pada sampel 4, 6, 8 dan celah samar sampel 6 (7A), lalu triplet pada sampel 5 (7B). Bandingkan penyelarasan sebelum dan sesudah informasi simbol ditambahkan (7C).
8. **Parnumation.** Ukur kedua font (8A), susun kode (8B), tata letak (8C), lalu bandingkan dengan gambar sumber (8D).
9. **PowerPoint.** Buat PPTX yang dapat diedit (9A), lalu validasi tampilan di PowerPoint (9B).
10. **Template Mazmur.** Ekstrak profil (10A), sesuaikan tata letak (10B), ekspor bertema (10C), validasi render (10D), lalu koreksi tipografi dan ukur ulang (10E).
11. **Aplikasi.** Jalankan satu gambar tanpa notebook (11A), otomatisasi pekerjaan (11B), unggah dari Flask (11C), pisahkan digit berdempetan (11C.1), koreksi partitur melalui pratinjau (11D), unduh hasil atau gabungkan presentasi (11E), uji alur lengkap (11F) dan periksa triol terpotong (11F.1).
12. **Produksi.** Pisahkan dependensi dan batasi penggunaan memori inferensi CPU (12A), jalankan Flask dalam container dengan Gunicorn (12B), hubungkan ke Traefik melalui Compose (12C), batasi penggunaan layanan publik tanpa login (12D), terbitkan di Azure (12E) dan ukur performa pada beban ringan (12F).
