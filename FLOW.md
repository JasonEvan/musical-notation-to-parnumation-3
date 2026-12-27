# Alur deteksi not angka dan lirik

**Tahap 1–5B sudah tersedia di notebook.** Angka dan lirik sudah memiliki posisi masing-masing. Tahap 6–9 masih berupa rencana.

Jalankan **Run All** berurutan dengan kernel `.venv` untuk tahap 1–4 dan **Python (notation OCR)** untuk 5A dan 5B. Jika parameter awal berubah, jalankan ulang tahap berikutnya dan verifikasi anotasi. Lihat [README](README.md) untuk penyiapan lingkungan.

## Peta alur

```mermaid
flowchart TD
    A[Gambar partitur] --> B[1. Preprocessing]
    B --> C[2. Segmentasi baris]
    C -->|Notasi| D[3. Deteksi garis]
    D -->|Salinan tanpa garis| E[4. Deteksi titik dan lokasi angka]
    E -->|Kandidat angka| F[5A. Pengenalan angka]
    C -->|Baris lirik| L[5B. Pengenalan lirik]
    L -.-> G
    D -.->|Kelompok ketukan dan birama| G[6. Penyelarasan not dan lirik]
    E -.->|Oktaf dan titik durasi| G
    F -.-> G
    G -.-> H[7. Interpretasi slur dan triplet]
    H -.-> I[8. Encoder Parnumation]
    I -.-> J[9. Pratinjau dan ekspor]
```

Panah penuh menunjukkan alur yang sudah berjalan. Panah putus-putus menunjukkan rencana. Lirik melewati tahap 3 dan 4 agar tanda hubung atau titik pada huruf tidak dianggap simbol musik.

## Step 1 — Preprocessing gambar

[01_preprocessing.ipynb](notebooks/01_preprocessing.ipynb) · **Masukan:** `data/sample/sampel*.png`

Tujuannya membuat mask biner untuk analisis bentuk tanpa kehilangan titik kecil dan garis tipis. Gambar asli tidak ditimpa.

```mermaid
flowchart TD
    A[PNG asli] --> B[Crop tepi atas sesuai anotasi]
    B --> C[Gabungkan transparansi dengan putih]
    C --> D[Grayscale resolusi asli setelah crop]
    D --> E[Resize bila diperlukan]
    E --> F[Otsu global]
    F --> G[Estimasi tinggi karakter]
    G --> H[Ukuran jendela adaptive]
    E --> I[Adaptive Gaussian]
    H --> I
    F --> J[Bandingkan hasil dan pilih metode]
    I --> J
    J --> K[Filter piksel tunggal bila diaktifkan]
    K --> L[Mask biner dan transformasi]
```

- **Crop sebelum threshold.** Potongan gambar sebelumnya di tepi atas bisa menyerupai titik musik. Batas ditentukan manual pada resolusi asli: sampel 1 dipotong 3 piksel, sampel 3 dan 5 masing-masing 8 piksel. Gambar tanpa entri `crop_top_px` tidak dipotong.
- **Dua metode threshold.** Otsu memilih satu ambang global. Adaptive Gaussian memakai lingkungan lokal dengan ukuran jendela sekitar dua kali tinggi karakter. Panel perbandingan membantu memilih metode; pemilihan tidak otomatis berdasarkan kualitas gambar.
- **Setelan awal:** skala 1, Otsu, filter piksel tunggal nonaktif. Tinta bernilai 255 (putih) dan latar 0 (hitam). Filter tidak diaktifkan secara global karena titik asli juga bisa kecil.

**Keluaran di `data/processed/`:** `*_gray.png` sebelum resize, `*_binary.png` untuk segmentasi, serta `transforms.json` yang menyimpan metode, `crop_top_px`, `sx`, dan `sy`.

**Periksa:** `data/debug/*_comparison.png`. Bandingkan dengan grayscale, terutama tepi atas, garis ganda sampel 2, garis tipis sampel 3, dan angka kecil triplet sampel 5.

## Step 2 — Memisahkan baris notasi dan lirik

[02_layout_segmentation.ipynb](notebooks/02_layout_segmentation.ipynb) · **Masukan:** mask biner dan `transforms.json` dari Step 1.

Tujuannya memisahkan baris pada sumbu Y tanpa mengubah posisi X. Setiap potongan tetap selebar gambar hasil preprocessing, termasuk baris pendek.

```mermaid
flowchart TD
    A[Mask biner] --> B[Hitung piksel tinta per Y]
    A --> C[Ukur komponen terhubung]
    B --> D[Periksa cakupan tinta]
    C --> D
    C --> E[Estimasi tinggi karakter dan bentuk objek]
    D --> F[Pilih pita utama]
    E --> F
    F --> G[Gabungkan pita pendukung]
    G --> H[Hitung skor setiap baris]
    H --> I{Skor positif?}
    I -->|Ya| J[Buka kelompok notasi]
    I -->|Tidak| K[Hubungkan lirik ke notasi sebelumnya jika ada]
    J --> L[Potongan baris dan layout.json]
    K --> L
```

1. **Proyeksi horizontal** menghitung jumlah piksel putih per Y untuk visualisasi dan pemeriksaan cakupan. Kelompokkan kotak komponen dengan rentang Y yang bertumpang tindih. Pita dapat dipisahkan meskipun tidak ada baris putih di antaranya.
2. **Komponen terhubung** memberi posisi dan ukuran objek. Median tinggi objek menyerupai huruf atau angka menjadi skala acuan. Pita yang didominasi lengkungan triplet tidak langsung dianggap baris angka.
3. **Penggabungan pita** mempertimbangkan jarak dan bentuk. Garis ketukan tipis cenderung milik angka di bawahnya. Lengkungan seperti slur cenderung milik angka di atasnya, meskipun lebih dekat ke lirik.
4. **Klasifikasi** memakai garis atas, batang vertikal, jarak antarkomponen, dan titik. Huruf ramping serta tanda hubung ikut dihitung supaya jarak antarsuku kata tidak tampak terlalu lebar. `notation_score` adalah skor aturan, bukan probabilitas.
5. **Pasangan baris** tidak harus satu banding satu. Satu notasi dapat memiliki nol atau beberapa baris lirik. Lirik sebelum notasi pertama masuk `unpaired_lyrics`.

**Keluaran di `data/segmented/<sampel>/`:** `notation_01.png`, `lyrics_01.png`, dan seterusnya. Gunakan `layout.json` untuk mengetahui pasangan dan koordinat, bukan kesamaan nomor file.

**Periksa:** `data/debug/*_projection.png`, `*_components.png`, dan `*_layout.png`. Setiap piksel tinta harus masuk tepat satu potongan. Uji slur tipis lewat kepadatan kotak dan periksa bentuk pita atas: titik huruf bukan garis ketukan. Jika rentang Y komponen kedua baris benar-benar bertumpuk, pemisahan masih dapat gagal.

## Step 3 — Mendeteksi garis ketukan dan birama

[03_line_detection.ipynb](notebooks/03_line_detection.ipynb) · **Masukan:** potongan notasi yang tercantum dalam `layout.json` dan transformasi Step 1.

Tujuannya menyimpan struktur garis untuk interpretasi ritme, sekaligus menghasilkan salinan tanpa garis untuk memudahkan deteksi titik. Tahap ini belum menghitung durasi musikal.

```mermaid
flowchart TD
    A[Potongan notasi] --> B[Estimasi posisi dan tinggi badan angka]
    B --> C[Opening horizontal]
    B --> D[Opening vertikal]
    C --> E[Saring bentuk dan posisi di atas angka]
    E --> F[Gabungkan fragmen sejajar]
    F --> G[Tentukan tingkat dan induk beam]
    D --> H[Periksa tinggi, lebar, kepadatan dan posisi]
    H -->|Meyakinkan| I[Kelompokkan batang birama]
    H -->|Meragukan| J[Simpan kandidat tanpa menghapusnya]
    G --> K[Mask garis tervalidasi]
    I --> K
    K --> L[Kurangi mask dari salinan notasi]
    G --> M[lines.json]
    I --> M
    J --> M
```

### Garis horizontal — beam

- Ukuran kernel mengikuti tinggi angka. Notebook membandingkan jumlah piksel kandidat pada faktor 0,35, 0,5, dan 0,75; deteksi menggunakan faktor 0,5.
- Bentuk dan posisi menyaring bagian datar angka serta slur. Jika garis menyentuh angka penanda triplet, hanya bagian horizontal yang memenuhi kriteria yang dipakai.
- Fragmen sejajar yang dipisahkan celah kecil digabungkan. Sisa tinta di sela fragmen diambil hanya pada Y yang memiliki bukti garis.
- Jika dua tingkat menyatu, cari penyusutan lebar tinta yang bertahan beberapa baris. Abaikan tonjolan kecil induk ketika menentukan rentang X anak. Metode ini memerlukan perbedaan lebar yang terlihat.
- Garis diproses dari atas ke bawah. Tumpang tindih X dan jarak vertikal menentukan `level`, `group_id`, dan `parent_id`. Garis kedua dapat lebih pendek daripada induknya.

### Garis vertikal — barline

- Kernel vertikal memakai faktor 0,8 dari tinggi angka. Kandidat diperiksa pada komponen asli agar kepala angka `1` tidak diabaikan.
- Dua batang dekat dengan tinggi dan posisi serupa dapat membentuk `double`. Jika batang kanan lebih tebal dan berada di ujung isi musik, kelompok menjadi `final`. Batang terpisah menjadi `single`.
- Kandidat yang belum meyakinkan masuk `ambiguous_vertical` dan tetap ada di salinan. Setiap batang dalam kelompok tetap memiliki kotak sendiri.

**Keluaran di `data/detected/<sampel>/<baris>/`:** `lines.json`, `beam_mask.png`, `barline_mask.png`, `combined_mask.png`, dan `without_lines.png`.

**Periksa:** `data/debug/line_detection/<sampel>/*_horizontal.png`, `*_vertical.png`, dan `*_overlay.png`. Biru = beam utama, hijau = tingkat tambahan, jingga = birama, merah = penutup, ungu = ambigu. Pastikan titik, angka `1`, slur, dan penanda triplet tidak ikut terhapus.

## Step 4 — Mendeteksi titik dan lokasi angka

[04_dot_detection.ipynb](notebooks/04_dot_detection.ipynb) · **Masukan:** `without_lines.png`, `lines.json`, dan posisi potongan dari `layout.json`.

Tujuannya menentukan apakah titik menunjukkan oktaf, durasi, atau bukan simbol yang cukup meyakinkan. Kandidat angka sudah memiliki lokasi, tetapi `value` masih `null` sampai OCR dijalankan.

```mermaid
flowchart TD
    A[Notasi tanpa garis] --> B[Ukur komponen dan perhalus zona angka]
    B --> C[Komponen kecil terpisah]
    B --> D[Komponen yang melintasi badan angka]
    C --> E[Ukur bentuk dan posisi relatif]
    D --> F[Periksa tonjolan di atas atau bawah]
    F --> G[Uji penyempitan dan tinggi badan tersisa]
    G --> H[Kotak kandidat angka]
    H --> E
    G --> I[Gabungkan kandidat titik]
    E --> I
    I --> J{Jenis titik}
    J -->|Oktaf| K[Hubungkan ke angka induk]
    J -->|Durasi| L[Cari angka sebelumnya dalam birama]
    J -->|Noise atau unknown| M[Pertahankan piksel]
    K --> N[Mask titik tervalidasi]
    L --> N
    N --> O[Salinan tanpa garis dan titik musik]
    I --> P[Simpan hubungan dengan beam dan koordinat]
    M --> P
    P --> Q[dots.json]
```

### Dua jalur deteksi

- **Titik terpisah:** ukur luas, rasio lebar terhadap tinggi, kepadatan, ukuran relatif, dan kebulatan kontur. Kebulatan bukan syarat mutlak karena titik resolusi rendah hanya terdiri dari beberapa piksel.
- **Titik menempel:** bandingkan tinggi komponen dengan angka di sekitar. Hitung proyeksi lokal dari ujung tonjolan menuju badan angka, lalu cari batas sempit dekat perkiraan tinggi normal. Terima pemisahan hanya jika bentuk titik, posisi horizontal, dan tinggi badan yang tersisa masuk akal. Tidak ada erosi global.

### Cara membaca hubungan simbol

| Jenis | Aturan dan referensi |
|---|---|
| `octave_up` / `octave_down` | Posisinya di atas atau bawah dan sejajar dengan angka. `digit_id` mengarah ke induk; `octave_dot_ids` menyimpan hubungan balik. |
| `duration` | Berada dekat bagian bawah badan angka dan tidak sejajar sebagai oktaf. `previous_digit_id` menunjuk angka di kiri dalam birama yang sama, atau `null` jika belum ada. |
| `noise` / `unknown` | Tidak masuk mask penghapusan. Kandidat dan pikselnya tetap tersedia untuk ditinjau. |
| `breath_mark_candidate` | Tanda ramping mirip apostrof di dekat birama. Ditandai ungu pada overlay dan tidak dihapus; ini belum konfirmasi makna musikal. |

Pada `5 . . 6`, kedua titik durasi tetap objek terpisah dan merujuk ke `5`, bukan ke angka yang paling dekat. `beam_ids` berisi semua garis yang menaungi pusat X kandidat. `attached` dan `split_y` membantu memeriksa pemisahan. Kandidat terlalu lebar diberi `is_group`; ini belum membuktikan berapa angka yang menyatu.

**Keluaran di folder yang sama dengan Step 3:** `dots.json`, `octave_mask.png`, `duration_mask.png`, `dot_mask.png`, dan `without_dots.png`. Salinan terakhir masih dapat berisi slur, triplet, dan noise; gunakan kotak kandidat saat menyiapkan OCR.

**Periksa:** `data/debug/dot_detection/<sampel>/`. `*_overlay.png` menunjukkan oktaf atas (biru), oktaf bawah (hijau), durasi (jingga), serta noise atau kandidat meragukan (merah). `*_candidates.png` menunjukkan badan angka, `*_zones.png` menunjukkan batas vertikal, dan `*_attached.png` membandingkan sumber, usulan titik ungu, serta hasil pemisahan.

## Menelusuri koordinat dari potongan ke gambar asli

Format kotak adalah `[x, y, lebar, tinggi]`, dari sudut kiri atas. X bertambah ke kanan, Y ke bawah. Koordinat tidak diambil dari gambar debug karena visualisasi dapat memiliki margin dan label.

| Ruang koordinat | Sumber |
|---|---|
| Lokal | `bbox` di `lines.json` dan `dots.json`, relatif terhadap potongan notasi. |
| Setelah preprocessing | `bbox_processed` untuk simbol. Untuk baris, `bbox` di `layout.json` sudah berada di ruang ini. |
| Gambar asli | `bbox_original`, setelah mengembalikan skala dan offset crop. |

```text
x_processed = x_local + x_baris
y_processed = y_local + y_baris
x_asli = x_processed / sx
y_asli = y_processed / sy + crop_top_px
lebar_asli = lebar / sx
tinggi_asli = tinggi / sy
```

Contoh: baris pertama sampel 5 dimulai pada Y = 1 di mask. Dengan skala 1 dan crop atas 8 piksel, Y lokal 20 menjadi Y asli 29. Jangan menambahkan offset crop lagi jika menggunakan `bbox_original`.

ID simbol berlaku **di dalam satu baris**. Untuk menggabungkan data, cocokkan gambar dan `line_id` dahulu, lalu cocokkan ID simbol. Gunakan daftar `lines` pada `layout.json` untuk menemukan lirik yang benar.

## Regresi awal dan evaluasi sampel baru

Pada sampel 6–8, perbandingan sebelum perbaikan memakai Otsu dan adaptive Gaussian pada skala 1× dan 2×. Tidak ada konfigurasi yang menyelesaikan seluruh masalah. Semua konfigurasi gagal memisahkan baris kedua sampel 6 dengan benar. Adaptive membantu segmentasi sampel 7 tetapi kehilangan garis tipis. Pertahankan Otsu 1× untuk menjaga koordinat dan memperbaiki pemisahan berdasarkan bentuk, bukan aturan per nama file.

Sampel 9 tidak dipakai saat menyetel algoritma pada sampel 6–8. Pada pengujian pertama `mi.` salah dibaca sebagai baris notasi sehingga tahap 3 berhenti. Setelah memperbaiki aturan pita atas, hasilnya dihitung sebagai regresi. Gunakan gambar baru untuk uji independen berikutnya.

### Acuan awal sampel 1–5

| Tahap | Hasil eksperimen |
|---|---|
| 1 | 5 gambar diproses; mask hanya berisi nilai 0 dan 255. |
| 2 | 9 pasangan notasi–lirik, 18 potongan selebar mask. |
| 3 | 41 beam utama, 4 beam tingkat kedua, 26 birama tunggal, 5 penutup. |
| 4 | 110 kandidat angka, 7 titik oktaf atas, 8 oktaf bawah, 23 durasi, dan 1 kandidat noise. Dari 38 titik musik, 8 menempel pada angka. |

Dua pemeriksaan untuk setiap baris biner: `without_lines OR combined_mask` harus merekonstruksi potongan notasi, dan `without_dots OR dot_mask` harus merekonstruksi `without_lines`. Ini memeriksa apakah piksel dapat dipulihkan, bukan apakah setiap klasifikasi benar. Jumlah di atas adalah acuan regresi untuk lima gambar, bukan ukuran akurasi pada partitur baru.

### Acuan regresi setelah perluasan

| Sampel | Pasangan | Kandidat angka | Beam utama / tambahan | Oktaf atas / bawah | Titik durasi |
|---|---:|---:|---:|---:|---:|
| 1–5 | 9 | 110 | 41 / 4 | 7 / 8 | 23 |
| 6–8 | 6 | 85 | 23 / 5 | 10 / 0 | 17 |
| 9 | 2 | 19 | 7 / 0 | 0 / 2 | 3 |
| Total | 17 | 214 | 71 / 9 | 17 / 10 | 43 |

Dua kandidat tanda napas dan satu bintik noise tidak termasuk 70 titik musik. Jumlah kandidat angka belum mengukur akurasi OCR. Untuk tahap berikutnya, periksa angka `0` di sampel 6, 8, dan 9, termasuk `0` di bawah beam pada baris terakhir sampel 9.

## Step 5A — Pengenalan angka

[05a_digit_recognition.ipynb](notebooks/05a_digit_recognition.ipynb) · **Masukan:** kandidat `dots.json`, `without_dots.png`, grayscale tahap 1, dan anotasi visual `data/annotations/`.

```mermaid
flowchart TD
    A[Kotak kandidat Step 4] --> B[Crop grayscale dan biner]
    B --> C[Padding dan normalisasi proporsional]
    C --> D[PaddleOCR pada tiga representasi]
    C --> E[Korelasi template 48 x 48]
    F[Label dari gambar lain] --> E
    D --> G[Validasi 0 sampai 7 dan konsensus]
    E --> H[Skor terbaik dan margin antarkelas]
    G --> I[Keputusan atau review]
    H --> I
    I --> J[digits.json]
    I --> K[Evaluasi]
    D --> K
    E --> K
    L[Label gambar uji] --> K
```

1. **Ekstraksi.** Gunakan kotak lokal untuk mask dan kotak asli dikurangi offset crop untuk grayscale. Pertahankan proporsi saat memasukkan digit ke kanvas putih.
2. **Template lintas sampel.** Setiap gambar bergantian menjadi gambar uji. Semua baris gambar tersebut dikeluarkan dari bank template. Korelasi piksel ternormalisasi menentukan kandidat terbaik per kelas dan margin antara dua kelas teratas.
3. **PaddleOCR.** Gunakan model `en_PP-OCRv5_mobile_rec` melalui `TextRecognition` pada CPU. Model diunduh otomatis saat pertama kali digunakan. Karena kotak digit sudah tersedia dari tahap 4, model hanya membaca setiap potongan tanpa mendeteksi ulang teks. Bandingkan tiga masukan: grayscale, biner asli, dan biner ternormalisasi. Simpan teks mentah serta confidence. Huruf dan keluaran di luar 0–7 tidak dipaksa menjadi angka.
4. **Keputusan.** Pertimbangkan konsensus OCR, skor kecocokan dan margin template secara terpisah. Jika bukti lemah, terjadi konflik kuat, atau kotaknya berisi kelompok, hasil perlu diperiksa. Label uji tidak digunakan untuk mengambil keputusan.
5. **Evaluasi.** Lihat `data/debug/recognition/evaluation/metrics.json`. Akurasi keseluruhan menyertakan keluaran kosong dalam penyebut, sedangkan `accepted_accuracy` hanya mengukur prediksi yang diterima. Matriks memakai baris acuan dan kolom prediksi, termasuk `?`. Pengukuran ini tidak menghitung angka yang hilang saat deteksi atau membuktikan akurasi pada font baru.

**Keluaran:** `data/recognized/<sampel>/<baris>/digits.json` menyimpan keputusan, prediksi masing-masing metode, dan metadata digit tahap 4. Periksa `data/debug/recognition/evaluation/digits.png` untuk membandingkan hasil dengan acuan.

## Step 5B — Pengenalan lirik

[Notebook 05B](notebooks/05b_lyric_recognition.ipynb) menggunakan **PaddleOCR `en_PP-OCRv5_mobile_rec`** melalui `TextRecognition` pada CPU. Deteksi teks tidak diulang karena tahap 2 sudah menentukan area lirik.

```mermaid
flowchart TD
    A[Layout dan crop lirik] --> B[Grayscale dan biner]
    B --> C[Baris utuh]
    B --> D[Kelompok berdasarkan celah tinta]
    C --> E[PaddleOCR: teks, skor dan posisi karakter CTC]
    D --> E
    E --> F[Pilih berdasarkan kesepakatan dan skor]
    F --> G[Token huruf, tanda hubung dan tanda baca]
    G --> H[Perbaiki batas dengan proyeksi tinta]
    H --> I[JSON dan overlay]
    I --> J[Evaluasi teks dan posisi]
    K[Anotasi visual] --> J
```

1. **Masukan.** Ambil semua baris lirik termasuk `unpaired_lyrics`. Abaikan bintik kecil yang terisolasi di atas baris saat mencari batas. Celah lebih dari 80% tinggi baris memisahkan kelompok. Jika hanya ada satu kelompok, pakai hasil baris tanpa inferensi ulang.
2. **Pemilihan.** Jika semua skor di bawah 0,90, baca juga kedua versi baris dengan lebar 1,5 kali untuk huruf sempit. Rapikan spasi di sekitar tanda hubung dan tanda baca tanpa mengubah kapitalisasi atau memperbaiki ejaan. Pilih teks nonkosong dengan suara terbanyak, lalu skor OCR tertinggi. Skor kelompok dirata-ratakan menurut panjang teks. Perbedaan prediksi, crop lemah, dan kotak bermasalah ditandai untuk diperiksa.
3. **Lokalisasi.** `return_word_box=True` memberikan indeks waktu karakter, bukan kotak presisi. Petakan ke X lokal dengan memperhitungkan padding dan pelebaran. Gunakan goresan pendek di tengah tinggi baris sebagai batas tanda hubung. Untuk batas lain, cari pemisah dengan sedikit tinta di antara karakter bersebelahan, lalu rapatkan kotak ke tinta. Simpan `bbox`, `bbox_processed`, `bbox_original` dan `center_x` lokal. `syllable` berarti segmen visual: `Engkau` tetap satu segmen bila tidak ada pemisah. Belum ada hubungan ke digit.
4. **Evaluasi.** Bandingkan teks dengan `data/annotations/lyrics.json` sesudah prediksi. CER menghitung total substitusi, sisipan, dan penghapusan dibagi panjang acuan. Ukur kecocokan pusat X secara berurutan dalam toleransi ¼ tinggi baris tanpa mensyaratkan ejaan benar. `missing` dan `unscored` tidak masuk CER.

**Keluaran:** `data/recognized/<sampel>/lyrics_XX/lyrics.json`, `data/debug/recognition/lyrics/<sampel>/lyrics_XX/overlay.png` dan `data/debug/recognition/evaluation/lyrics_metrics.json`.

## Rencana berikutnya — belum diimplementasikan

### Step 6 — Penyelarasan not dan lirik

Urutkan kandidat berdasarkan X, lalu cocokkan suku kata dengan not tanpa menukar urutan. Izinkan satu suku kata menaungi beberapa not. Titik durasi dan garis birama tidak mendapat suku kata baru.

### Step 7 — Slur dan triplet

Gunakan potongan notasi lengkap untuk menelusuri lengkungan dan kedua ujungnya, termasuk lintas birama. Bedakan angka `3` penanda triplet dari not `3`. Gunakan hasilnya untuk memperbaiki kelompok ritme dan penyelarasan lirik.

### Step 8 — Encoder Parnumation

Terjemahkan struktur musik menjadi kode font setelah aturan diverifikasi dengan contoh gambar dan teks acuan. Contoh `j5j 5` saja belum cukup untuk menentukan seluruh aturan oktaf, durasi, garis bertingkat, dan triplet.

### Step 9 — Pratinjau dan ekspor

Prioritaskan JSON untuk struktur, TXT untuk kode yang dapat disalin, serta HTML untuk posisi not dan lirik yang presisi. Spasi TXT tidak menjamin kesejajaran ketika lebar font berbeda. Evaluasi DOCX, PDF, dan antarmuka koreksi setelah hasil pengenalan stabil.
