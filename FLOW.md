# Alur deteksi not angka dan lirik

**Tahap 12F: [performa Azure](README.md#performa-azure-12f).** [Terminal](README.md#konversi-dari-terminal-11b) dan [Python](src/notation_detection/pipeline.py) tetap tersedia. Notebook 1–10E dipakai untuk eksperimen, evaluasi dan kalibrasi.

Jalankan **Run All** berurutan dengan satu kernel Python 3 dari `.venv`, termasuk ketika menjalankan PaddleOCR di 5A, 5B dan 7B. Jika parameter awal berubah, jalankan ulang tahap berikutnya dan verifikasi anotasi. Lihat [README](README.md) untuk penyiapan lingkungan.

## Peta alur

```mermaid
flowchart TD
    A[Gambar partitur] --> B[1. Preprocessing]
    B --> C[2. Segmentasi baris]
    C -->|Notasi| D[3. Deteksi garis]
    D -->|Salinan tanpa garis| E[4. Deteksi titik dan lokasi angka]
    E -->|Kandidat angka| F[5A. Pengenalan angka]
    C -->|Baris lirik| L[5B. Pengenalan lirik]
    L --> G
    D -->|Garis birama| G[6. Penyelarasan not dan lirik]
    E -->|Titik durasi| G
    F --> G
    B -->|Grayscale| H[7A. Lengkungan bawah]
    D -->|Birama| H
    E -->|Tinta residual dan oktaf| H
    F -->|Nilai digit| H
    B -->|Grayscale| T[7B. Triplet]
    D -->|Beam dan birama| T
    E -->|Zona atas dan titik| T
    F -->|Digit anggota| T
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

Panah penuh menunjukkan alur yang sudah berjalan. Panah putus-putus menunjukkan rencana. Lirik melewati tahap 3 dan 4 agar tanda hubung atau titik pada huruf tidak dianggap simbol musik.

### Cara membaca metode dan parameter

`w` dan `h` adalah lebar dan tinggi kotak komponen. `H` adalah tinggi acuan yang **dihitung ulang** pada masing-masing tahap, bukan konstanta seluruh gambar. Kepadatan tinta adalah jumlah piksel tinta dibagi `w × h`. Ambang geometri dan skor keputusan di bawah adalah heuristik untuk sampel yang tersedia, bukan aturan baku notasi atau probabilitas.

| Tahap | Metode utama | Keputusan yang perlu diperiksa |
|---|---|---|
| 1 | Otsu dan Adaptive Gaussian Thresholding | Apakah titik dan garis tipis bertahan? |
| 2 | Connected Component Analysis, proyeksi horizontal, dan klasifikasi berbobot | Ke baris mana tanda kecil ikut? |
| 3 | Morphological Opening terarah dan pengelompokan geometri | Apakah garis terpisah dari angka dan lengkungan? |
| 4 | Analisis bentuk dan proyeksi lokal | Apakah titik terpisah dari badan angka dan terhubung ke induk yang benar? |
| 5A | PaddleOCR dan korelasi template ternormalisasi | Apakah bukti cukup untuk menerima satu digit? |
| 5B | PaddleOCR, posisi karakter CTC, dan proyeksi tinta | Apakah teks serta posisi setiap segmen cocok? |
| 6 | Monotonic Alignment dengan Dynamic Programming | Apakah urutan dan rentang not tiap segmen benar? |
| 7A | Analisis kontur, fragment linking, regresi kuadratik dan asosiasi ujung | Adakah bukti kurva, dan digit mana yang dihubungkan? |
| 7B | Komponen zona atas, pengelompokan geometris, OCR penanda dan asosiasi triplet | Apakah angka yang diapit benar-benar `3` dan menaungi tiga anggota beam yang sama? |
| 7C | Constrained Dynamic Programming dan perbandingan berpasangan | Apakah simbol mendukung hubungan lirik tanpa mengubah pasangan yang benar? |
| 8A | Metrik TrueType, rasterisasi FreeType dan profil proyeksi | Apakah spasi menggeser not tanpa memutus beam? |
| 8B | Pengurutan spasial, pemetaan karakter dan pelapisan rentang | Apakah setiap simbol berada di slot dan kelompok yang benar? |
| 8C | Interpolasi jangkar, batas jarak dan pemenggalan dengan dynamic programming | Apakah teks muat di slide tanpa memutus kelompok atau menggeser pasangan? |
| 8D | Pencocokan ID, perbandingan mask dan profil proyeksi | Apakah tinta pratinjau utuh dan bentuknya sesuai dengan sumber? |
| 9A | Penempatan absolut DrawingML dan audit round-trip | Apakah teks, font dan koordinat tetap utuh setelah PPTX disimpan? |
| 9B | Transformasi matriks PDF, perbandingan mask toleran dan proyeksi garis | Apakah PowerPoint mempertahankan font, posisi, pemenggalan dan tinta 8C? |
| 10A | Pewarisan DrawingML dan pengukuran baseline PDF | Gaya mana yang berasal dari slide, layout, master dan tema? Bagaimana posisi aktualnya? |
| 10B | Penataan ulang lintas baris, optimasi jalur DAG dan mask tinta | Apakah pasangan muat pada baseline acuan tanpa memutus kelompok musik? |
| 10C | Pemetaan gaya RGB, penempatan absolut DrawingML dan audit round-trip | Apakah teks, warna, urutan dan koordinat Mazmur tersimpan tanpa perubahan? |
| 10D | Transformasi PDF, pemeriksaan RGB, mask luminans dan proyeksi garis | Apakah render asli mempertahankan gaya 10A dan tinta 10B? |
| 10E | Median advance PDF, tracking DrawingML dan kompensasi sambungan | Apakah pergeseran glyph dan celah kurva berkurang pada ambang 10D yang sama? |
| 11A | Orkestrasi per gambar, bank referensi tersimpan, identifikasi SHA-256, model bersama dan audit PPTX | Bisakah satu berkas dikonversi tanpa notebook, anotasi atau PowerPoint? |
| 11B | Isolasi UUID, progres berbasis tahap, penulisan atomik dan audit sebelum publikasi | Di tahap mana konversi berhenti dan apakah PPTX siap dibuka? |
| 11C | Flask, validasi Pillow, antrean satu worker dan polling HTTP | Apakah unggahan sah, bagaimana progresnya, dan hasil mana yang bisa diunduh? |
| 11C.1 | OCR-guided segmentation, vertical projection profile dan pengenalan ulang digit | Apakah satu komponen benar-benar memuat beberapa not? |
| 11D | Overlay koordinat asli, koreksi terstruktur, render Pillow dan revisi berversi | Bisakah not, simbol dan lirik dikoreksi tanpa OCR ulang atau kehilangan sumber? |
| 11E | Pemilihan revisi, komposisi layout berurutan dan audit PPTX | Apakah hasil yang diunduh mempertahankan koreksi, urutan slide dan kalibrasi 10E? |
| 11F | Klien Flask paralel, OCR nyata, pembandingan kode dan XML, waktu dan RSS | Apakah antrean terisolasi, kesalahan tertangani, dan ekspor sesuai acuan? |
| 11F.1 | Pemisahan berdasarkan komponen, ekstraksi beam yang menempel, konfirmasi manual | Apakah digit tetap terbaca tanpa menebak angka penanda yang hilang? |
| 12A | Paddle Inference CPU, batch terbatas, dekode CTC dan komposit per pita | Berapa puncak memori, dan apakah kode serta slide tetap sesuai acuan? |
| 12B | Build multi-stage, ekspor ONNX, mount hanya-baca, Gunicorn gthread dan pemeriksaan HTTP | Berapa ukuran image dan apakah kode serta slide tetap sesuai? |
| 12C | Compose, router TLS, validasi Host dan Origin, kepercayaan IP proxy | Apakah unggahan lewat HTTPS diterima tanpa membuka port aplikasi? |
| 12D | Token bucket, jendela bergulir, reservasi atomik dan kedaluwarsa absolut | Apakah konversi dibatasi tanpa menghalangi pengambilan hasil? |
| 12E | Transfer SSH, verifikasi artefak, aktivasi bertahap dan uji HTTPS | Dapatkah pengguna mengunduh presentasi valid melalui domain publik? |
| 12F | Unggahan HTTPS bersamaan, pemeriksaan PPTX dan pengukuran cgroup v2 | Apakah antrean tetap responsif dan penggunaan memori terkendali pada beban ringan? |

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
- **Resize.** Setelah transparansi digabungkan dengan putih, simpan grayscale sebelum resize. Pembesaran memakai interpolasi kubik, pengecilan memakai `INTER_AREA`. `sx` dan `sy` dihitung dari ukuran piksel aktual setelah pembulatan. Tidak ada rotasi atau koreksi kemiringan.
- **Otsu** memilih ambang global yang memaksimalkan pemisahan dua kelas intensitas. Cocok sebagai awal untuk latar seragam. Pada mask Otsu, ambil median tinggi komponen dengan `h ≥ 5 px` dan `0,2 ≤ w/h ≤ 1,6`, lalu bulatkan ke bawah. Jika tidak ada, gunakan sepersepuluh tinggi gambar, dibulatkan ke bawah, minimum 1 px.
- **Adaptive Gaussian** membandingkan setiap piksel dengan rata-rata berbobot Gaussian di jendela `2H + 1` dikurangi `adaptive_offset` (9). Ini membantu saat pencahayaan tidak merata, tetapi bisa menghilangkan garis tipis. Kedua metode memakai ambang terbalik agar tinta menjadi foreground.
- **Pemilihan manual.** `overrides` per nama sampel mengalahkan `method` global. Panel hanya membandingkan hasil. `remove_specks=True` membuang komponen berluas tepat satu piksel setelah pemilihan, dengan delapan arah ketetanggaan. Notebook menolak crop di luar gambar serta mask kosong atau penuh.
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

### Metode: pemilihan batas dan skor berbobot

Gunakan komponen terhubung 8 arah pada mask terpilih. `H` adalah median tinggi dengan kriteria ukuran Step 1, tanpa pembulatan atau nilai pengganti. Jika tidak ada karakter acuan atau pita utama, tahap ini berhenti. Urutkan kotak menurut Y atas. Mulai pita baru saat kotak berikutnya tidak lagi bertumpang tindih dengan rentang sebelumnya. **Proyeksi bukan penentu batas tunggal**: dua pita bisa bersentuhan tanpa ada baris kosong.

Pita utama harus memiliki lebih banyak komponen tegak (`h ≥ 0,55H`, `w < 2,2h`) daripada bentang panjang (`w ≥ H`, `w ≥ 3h`). Di antara dua pita utama, coba semua posisi batas dengan menjumlahkan selisih biaya atas dan bawah secara kumulatif. Pilih biaya total terendah agar urutan pita tetap utuh. Biaya dasar adalah jarak vertikal dibagi `H`. Untuk bentuk lebar (`w > 0,6H`, `w ≥ 3h`), tambahkan penalti 0,5 ke sisi atas jika median tinggi `< 0,26H` dan median kepadatan `≥ 0,45`; selain itu penalti diberikan ke sisi bawah.

`notation_score` dimulai dari **−2**. Setiap bukti di bawah hanya menambah skor sekali, berapa pun jumlah objeknya. Skor akhir **> 0** berarti notasi; selain itu lirik. Tidak ada OCR pada tahap ini.

| Bukti | Syarat | Tambahan |
|---|---|---:|
| Garis atas | `w ≥ 0,65H` dan `w ≥ 3h` pada pita pendukung atas atau mulai dalam 0,3H pertama pita utama | +2,5 |
| Batang birama | `h ≥ 1,2H` dan `w ≤ 0,27H` | +1,5 |
| Jarak renggang | Ada sela, median sela `> 0,32H` dan kurang dari 35% sela `≤ 0,15H` | +2,5 |
| Titik kecil | `w` dan `h` masing-masing `≤ 0,32H` di pita utama | +0,25 |

Sela dihitung antara tepi kotak berturut-turut pada sumbu X, untuk karakter setinggi minimal `0,55H` atau tanda hubung (`w > 0,32H`, `w ≥ 1,5h`, bukan garis atas). Contoh: satu batang dan satu titik hanya menghasilkan `−2 + 1,5 + 0,25 = −0,25`. Bentuk ramping saja tidak cukup untuk memberi label notasi.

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

### Metode: Morphological Opening terarah

Estimasi batas atas dan `H` dari median Y atas dan tinggi komponen dengan `h ≥ 26%` tinggi potongan dan `0,30 ≤ w/h ≤ 0,95`. Tanpa kandidat ini, estimasi berhenti. **Opening** melakukan erosi lalu dilasi dengan kernel persegi panjang searah garis. Kernel setebal satu piksel, panjangnya dibulatkan lalu dibuat ganjil, minimum 3 px. Padding hitam mencegah garis memanjang di tepi potongan. Hasil opening hanya menunjuk kandidat; validasi dan pemulihan tinta menggunakan komponen sumber.

### Garis horizontal — beam

- Ukuran kernel mengikuti tinggi angka. Notebook membandingkan jumlah piksel kandidat pada faktor 0,35, 0,5, dan 0,75; deteksi menggunakan faktor 0,5.
- Bentuk dan posisi menyaring bagian datar angka serta slur. Jika garis menyentuh angka penanda triplet, hanya bagian horizontal yang memenuhi kriteria yang dipakai.
- Fragmen sejajar yang dipisahkan celah kecil digabungkan. Sisa tinta di sela fragmen diambil hanya pada Y yang memiliki bukti garis.
- Jika dua tingkat menyatu, cari penyusutan lebar tinta yang bertahan beberapa baris. Abaikan tonjolan kecil induk ketika menentukan rentang X anak. Metode ini memerlukan perbedaan lebar yang terlihat.
- Garis diproses dari atas ke bawah. Tumpang tindih X dan jarak vertikal menentukan `level`, `group_id`, dan `parent_id`. Garis kedua dapat lebih pendek daripada induknya.

**Ambang utama.** Komponen utuh harus berakhir di atas badan angka, `h ≤ 0,38H`, `w ≥ 3h`, dan kepadatan `≥ 0,35`. Jika lebih tebal dari `0,25H`, jaraknya ke badan angka tidak boleh melebihi `0,6H`. Untuk bentuk bertangga, median lebar bagian atas harus minimal 75% lebar kotak; median bagian bawah minimal `0,5H` dan maksimal 72% median atas. Jika bukti pemisahan tidak cukup, komponen tebal tidak otomatis dianggap dua beam.

Fragmen digabung bila rentang Y bertumpang tindih, celah X `0–0,20H`, dan beda pusat Y `≤ 0,09H`. Setelah penggabungan, lebar minimal `0,5H` dan jarak ke badan angka maksimal `H`. Anak harus lebih rendah, dengan selisih Y atas `> 0` hingga `0,35H` dan tumpang tindih minimal 75% lebar garis yang lebih pendek.

### Garis vertikal — barline

- Kernel vertikal memakai faktor 0,8 dari tinggi angka. Kandidat diperiksa pada komponen asli agar kepala angka `1` tidak diabaikan.
- Dua batang dekat dengan tinggi dan posisi serupa dapat membentuk `double`. Jika batang kanan lebih tebal dan berada di ujung isi musik, kelompok menjadi `final`. Batang terpisah menjadi `single`.
- Kandidat yang belum meyakinkan masuk `ambiguous_vertical` dan tetap ada di salinan. Setiap batang dalam kelompok tetap memiliki kotak sendiri.

**Ambang utama.** Batang selebar maksimal `0,32H` harus meliputi zona dari 15% sampai 85% tinggi badan angka. Terima jika `h ≥ 1,14H`, menonjol lebih dari `0,07H` di atas atau bawah badan, dan kepadatan `≥ 0,60`. Pengecualian kepadatan berlaku untuk batang tipis dengan `h ≥ 1,35H`, `w ≤ 0,22H`, dan luas tinta minimal `h`. Kandidat yang lolos pemeriksaan zona tetapi belum diterima disimpan sebagai ambigu jika `h ≥ 0,95H` dan kepadatan `≥ 0,50`.

Pasangkan batang dengan celah hingga `0,35H`, beda Y atas hingga `0,15H`, dan beda tinggi hingga `0,20H`. Penutup memerlukan ketebalan kanan minimal 1,18 kali kiri dan jarak ke ujung isi maksimal `0,25H`. Ketebalan = luas tinta dibagi tinggi; ujung isi dihitung dari komponen setinggi minimal `0,5H`, bukan tepi gambar. `confidence` adalah kepadatan tinta, dikalikan 0,5 untuk batang ambigu; pasangan memakai nilai terendah dari dua batang.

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
    J -->|Noise, unknown atau kandidat tanda napas| M[Pertahankan piksel]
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

### Metode: penyaringan bentuk dan pencarian leher

1. **Zona angka.** Komponen yang melintasi pusat Y badan angka dan setinggi minimal `0,58H` menjadi kandidat. Perbarui `H` dan Y atas dengan median kandidat setinggi `0,80–1,12H`, lalu perhalus batas atas melalui proyeksi horizontal. Untuk angka yang miring terhadap baris, gunakan hingga empat tetangga normal terdekat dalam jarak X kurang dari `10H`. Lebar badan tersisa `> 0,95H` memicu `is_group`.
2. **Uji bentuk titik.** Syaratnya `0,42 ≤ w/h ≤ 2`, kepadatan `≥ 0,35`, luas tinta dibagi `H²` antara `0,008` dan `0,105`, serta sisi terpanjang `≤ 0,34H`. Kebulatan `4πA/P²` memakai luas dan keliling kontur luar terbesar. Kebulatan hanya memengaruhi `confidence`: rata-rata kepadatan dan kebulatan yang dibatasi maksimum 1. Kandidat nonmusik mendapat `null`.
3. **Tonjolan menempel.** Periksa komponen dengan `h ≥ 1,13H` dan `w ≤ 0,95H`. Dari sisi yang lebih menonjol, cari panjang potong `L` dekat `h − H` (toleransi `0,06H`, minimum 2 px, maksimum sekitar `0,34H`). Minimalkan jumlah piksel tinta pada baris potong ditambah `0,55 × abs(L − (h − H))`. Selain lolos uji bentuk, pusat tonjolan harus berjarak horizontal maksimal `0,20H` dari pusat komponen, leher maksimal 80% puncak lebar badan di dekatnya, dan tinggi tersisa `0,87–1,12H`. Jika usulan gagal, simpan sebagai `unknown` tanpa menghapus tinta.
4. **Titik terpisah.** Cari angka bukan kelompok dengan selisih X pusat `≤ max(0,20H, lebar angka/2)`. Pilih yang paling sejajar. Pusat titik oktaf harus di luar badan dengan jarak vertikal maksimal `0,75H`. Tanpa angka sejajar, titik yang lolos uji bentuk pada Y relatif `0,58–1,12H` dari atas zona angka menjadi durasi. Angka sebelumnya harus berakhir di kiri pusat titik dan tidak terhalang birama.
5. **Pengecualian sebelum uji bentuk.** Objek tanpa angka sejajar, `w/h < 0,5`, tinggi `0,30–0,55H`, pusat dekat atas badan (±`0,25H`) dan kurang dari `H` di kiri birama menjadi kandidat tanda napas. Bintik yang gagal uji bentuk dengan luas relatif `< 0,008` dan tidak sejajar menjadi `noise`; kegagalan lain tetap `unknown`.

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
| Lokal | `bbox` simbol di `lines.json`, `dots.json`, `digits.json` dan token `lyrics.json`, relatif terhadap potongan masing-masing. `center_x` token dan `char_x` OCR juga lokal. |
| Setelah preprocessing | `bbox_processed` untuk simbol. Untuk baris, `bbox` di `layout.json` sudah berada di ruang ini. |
| Gambar asli | `bbox_original`, setelah mengembalikan skala dan offset crop. Di Step 6, `char_x_original`, `source_x` dan `target_x` sudah berada di ruang ini. |

```text
x_processed = x_local + x_baris
y_processed = y_local + y_baris
x_asli = x_processed / sx
y_asli = y_processed / sy + crop_top_px
lebar_asli = lebar / sx
tinggi_asli = tinggi / sy
```

Contoh: baris pertama sampel 5 dimulai pada Y = 1 di mask. Dengan skala 1 dan crop atas 8 piksel, Y lokal 20 menjadi Y asli 29. Jangan menambahkan offset crop lagi jika menggunakan `bbox_original`.

ID digit, titik dan garis berlaku **di dalam satu baris notasi**. ID token dan alignment berlaku **di dalam satu baris lirik**. Gunakan gambar, `line_id` dan nama berkas lirik dari `layout.json` sebelum mencocokkan ID. Dua bait pada baris notasi yang sama boleh memakai `token_001` masing-masing.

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

Dua kandidat tanda napas dan satu bintik noise tidak termasuk 70 titik musik. Jumlah kandidat angka belum mengukur akurasi OCR. Periksa angka `0` di sampel 6, 8, dan 9, termasuk `0` di bawah beam pada baris terakhir sampel 9.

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

### Metode: OCR dan template matching dengan pengujian lintas gambar

Step 5A dan 5B memakai `paddleocr==3.8.0` dan `paddlepaddle==3.3.1` dari [requirements.txt](requirements.txt), CPU dua thread, MKL-DNN nonaktif. `TextRecognition` membaca potongan yang sudah tersedia, bukan mendeteksi lokasi teks. PaddleX 3.8.0 membutuhkan NumPy <2.4 dan `opencv-contrib-python==4.10.0.84`; seluruh tahap memakai NumPy 2.3.5 dan paket `cv2` tersebut. Tidak ada pelatihan ulang.

- **Tiga representasi.** Grayscale mempertahankan tinta di sekitar mask yang didilasi dan memutihkan latar lain. Biner membalik `without_dots.png` agar tinta hitam. Keduanya diberi bingkai putih sekitar 15% tinggi, minimum 2 px. Versi ternormalisasi menempatkan biner dengan sisi terpanjang 38 px di tengah kanvas 48 × 48. OCR memproses tiap variasi dalam batch maksimal 32 digit.
- **Korelasi silang ternormalisasi tanpa rata-rata (ZNCC).** Ratakan piksel kanvas menjadi vektor, kurangi rata-ratanya, lalu bagi dengan norma L2. Hasil kali titik dua vektor menjadi skor kemiripan. Ambil maksimum per kelas; `margin` adalah selisih kelas terbaik dan kedua, atau 0 jika hanya satu kelas tersedia. Ini bukan selisih dua contoh dari kelas yang sama.
- **Leave-one-image-out.** Notebook menyimpan kandidat tunggal berlabel ke `assets/recognition/digits.npz`. Saat mencocokkan gambar uji, keluarkan seluruh kandidat dari sumber itu. Tanpa referensi lain, Step 5A berhenti, bukan beralih diam-diam ke OCR saja. Jika `data/annotations/<sampel>.json` tersedia, ID dan labelnya harus cocok dengan seluruh kandidat.

### Urutan keputusan hybrid

Setelah membuang spasi tepi, hanya satu karakter `0`–`7` dengan skor OCR `≥ 0,80` yang memberi suara. Dua atau tiga suara sama membentuk konsensus. Template kuat berarti `similarity ≥ 0,78` **dan** `margin ≥ 0,10`. Terapkan kondisi pertama yang cocok:

| Kondisi | `decision` | Hasil |
|---|---|---|
| `is_group` aktif | `group` | `null`, periksa pemisahan |
| Hasil `split` tanpa konsensus individual yang sesuai teks kelompok | `split_unconfirmed` | `null`, periksa batas dan karakter |
| Konsensus berbeda dari template dan margin template `≥ 0,06` | `conflict` | `null`, periksa konflik |
| Konsensus berbeda, margin template `< 0,06` | `ocr_consensus` | Ambil konsensus |
| Ada suara untuk kelas template dan `similarity ≥ 0,55` | `agreement` | Ambil kelas template |
| Template kuat | `template_margin` | Ambil kelas template |
| Selain itu | `insufficient_evidence` | `null`, periksa bukti |

`null` memicu `needs_review`; angka `"0"` tetap sah. Skor OCR dan kemiripan template tidak dibandingkan langsung. Metrik tiap varian PaddleOCR menilai hasil valid sebelum ambang pemungutan suara, sedangkan metrik hybrid memakai keputusan akhir.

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

### Metode: posisi CTC, proyeksi vertikal dan jarak edit

- **Pembentukan crop.** Di sini `H` adalah tinggi potongan lirik. Rentang X aktif berasal dari komponen setinggi minimal `0,32H` atau dengan tepi bawah mencapai `0,45H`. Aturan ini hanya menentukan bentang crop; tinta di dalamnya tidak dihapus. Tambahkan bingkai putih `p = max(2, round(0,16H))`.
- **CTC (Connectionist Temporal Classification).** Decoder memberikan indeks waktu untuk tiap karakter hasil baca. Untuk indeks `t`, panjang efektif `T` dan lebar crop berbingkai sebelum pelebaran `W`, gunakan `x_lokal = x_kiri − p + (t + 0,5) × W / T`. Satu crop per panggilan menjaga skala ini. Titik tersebut adalah perkiraan lokasi karakter, bukan batas tinta.
- **Batas token.** Pisahkan deret huruf dari karakter nonspasi lainnya. Untuk `-`, cari rentang selebar `0,12–0,55H` yang tintanya hanya ada di pita tengah 30–72% tinggi baris dan pusatnya berjarak kurang dari `0,4H` dari prediksi CTC. Untuk batas lain, minimalkan jarak ke titik tengah dua karakter ditambah dua kali jumlah tinta yang lebih kecil pada dua kolom di sisi batas. Rapatkan kotak dengan `boundingRect`. Tanpa tinta, koordinat tetap `null`.
- **Review.** `empty` untuk hasil kosong, `ocr_disagreement` jika teks ternormalisasi berbeda, `weak_crop` bila bagian terpilih kosong atau skornya `< 0,90`, `missing_ink` bila kotak kosong, dan `check_symbol` bila simbol nonhuruf lebih tinggi dari `0,45H`. `crop_confidence` berasal dari satu potongan OCR, bukan peluang kebenaran token.
- **Evaluasi.** Jarak Levenshtein dihitung per baris, lalu dijumlahkan sebelum dibagi total karakter acuan. Kapitalisasi dipertahankan; spasi di sekitar tanda hubung dihapus dan spasi setelah tanda baca diseragamkan. `segment_edits` membandingkan urutan segmen huruf, `punctuation_edits` membandingkan urutan tanda baca selain tanda hubung, dan `hyphen_count_error` hanya mengukur selisih absolut jumlah tanda hubung per baris, bukan posisinya. `centers_matched` memasangkan pusat dari kiri ke kanan tanpa memakai satu pusat acuan dua kali; bukan ukuran tumpang tindih kotak.

**Keluaran:** `data/recognized/<sampel>/lyrics_XX/lyrics.json`, `data/debug/recognition/lyrics/<sampel>/lyrics_XX/overlay.png` dan `data/debug/recognition/evaluation/lyrics_metrics.json`.

## Step 6 — Penyelarasan not dan lirik

[Notebook 06](notebooks/06_lyric_alignment.ipynb) menggunakan **Monotonic Alignment** dengan **Dynamic Programming (DP)**. Tidak diperlukan model baru. Lihat [README](README.md) untuk membaca warna dan ID keluaran.

```mermaid
flowchart TD
    A[Layout dan koordinat asli] --> B[Pasangkan baris per bait]
    C[Digit, birama dan titik durasi] --> B
    D[Token lirik dan posisi karakter CTC] --> B
    B --> E[Hitung biaya segmen dan kelompok not berurutan]
    E --> F[Monotonic Alignment: cari jalur biaya minimum dengan DP]
    F --> G[Bandingkan jalur alternatif]
    G --> H[Usulan pemenggalan dan tanda review]
    H --> I[Alignment JSON dan overlay]
    I --> J[Evaluasi relasi per baris]
    K[Anotasi manual] --> J
```

### Metode: Monotonic Alignment

**Monoton** berarti pasangan harus mempertahankan urutan dari kiri ke kanan. Setelah suatu segmen mendapat satu atau beberapa not, segmen berikutnya hanya boleh memakai not di sebelah kanan kelompok tersebut. Pasangan tidak bisa bersilangan dan satu not tidak bisa dipakai dua kali dalam bait yang sama.

Contohnya, pada baris pertama sampel 6, `Be` mendapat not pertama, `ri` mendapat not kedua dan ketiga, lalu `kan` mendapat not keempat. Jika setiap segmen hanya mengambil satu not terdekat, not ketiga bisa kehilangan pasangan. DP membandingkan biaya total berbagai susunan untuk seluruh baris, bukan hanya jarak ke segmen saat ini.

### Cara DP memilih pasangan

`D[i, j]` menyimpan biaya minimum setelah memproses `i` digit dan `j` segmen lirik. Mulai dari `D[0, 0] = 0`. Dari setiap posisi, pertimbangkan tiga langkah:

| Langkah | Posisi berikutnya | Tambahan biaya |
| --- | --- | --- |
| Lewati satu digit | `(i+1, j)` | 1,15 untuk not; 0 untuk istirahat |
| Lewati satu segmen lirik | `(i, j+1)` | 1,25 |
| Pasangkan satu segmen dengan `k` not berurutan | `(i+k, j+1)` | Biaya geometri kelompok, dengan `k ≥ 1` dan tanpa istirahat |

Jika beberapa jalur mencapai posisi yang sama, simpan biaya terendah dan langkah asalnya. Setelah semua digit dan segmen diproses, telusuri langkah asal dari posisi akhir untuk mendapatkan pasangan terpilih. Perhitungan dari arah sebaliknya membantu mencari jalur alternatif terbaik untuk setiap segmen.

### Biaya geometri satu kelompok

Gunakan satuan `S` sebesar nilai terbesar antara median tinggi digit dan median jarak pusat digit bertetangga. Jika hanya ada satu digit, gunakan tingginya. Untuk segmen dengan tepi kiri `x` dan lebar `w`, misalkan `a` dan `b` pusat X not pertama dan terakhir, serta `d` lebar not pertama.

- Jarak awal `A = abs(a − (x + min(w, d)/2)) / S`.
- Jarak tengah `M = abs((a + b)/2 − (x + w/2)) / S`.
- Biaya dasar `min(M + 0,35A ; A + 0,15M)`. Jika suku pertama lebih kecil, `target_x = (a + b)/2`; selain itu `target_x = a`.
- Setiap not lanjutan dengan pusat `z` menambah `0,22 + 0,14 × max(0, z − (x + w)) / S`. Ini mencegah pengelompokan panjang hanya karena titik awalnya cocok.

Pusat not pertama harus berada dari `x − 1,5S` sampai `x + w + S`. Not lanjutan tidak boleh melewati tepi kanan segmen lebih dari `3S`. Segmen tanpa kotak hanya bisa dilewati. Digit `null` tetap menjadi kandidat dengan peringatan `digit_uncertain`, bukan istirahat.

### Masukan, biaya, dan evaluasi

1. **Pasangan baris.** Ikuti `layout.json`, bukan nomor berkas. Gunakan `bbox_original` dan pulihkan X karakter sesuai skala. Setiap bait berdiri sendiri. Baris tanpa notasi masuk `unpaired_lyrics`, baris instrumental tetap disimpan. Hanya segmen huruf menjadi kandidat; tanda hubung dan tanda baca tetap ada di `tokens`.
2. **Geometri.** Bandingkan posisi awal segmen dengan not pertama serta pusat segmen dengan pusat rentang not. Normalisasi jarak dengan median sela not atau tinggi digit, mana yang lebih besar. Tambahkan biaya untuk not lanjutan, terutama di luar kotak teks. Pilih jangkar pertama atau tengah sebagai `target_x`. Garis ketukan bukan batas wajib.
3. **Simbol musik.** Istirahat `0` memutus kelompok. Titik durasi hanya disimpan sebagai referensi pada digit sebelumnya. Kelompok boleh melintasi garis birama, tetapi perlu diperiksa.
4. **Pemeriksaan.** `margin` mengukur tambahan biaya jalur terbaik yang memasangkan segmen secara berbeda. Tandai margin di bawah 0,25, biaya di atas 0,85, OCR lemah, kelompok lintas birama, atau usulan pemenggalan. `many_to_one` belum tentu melisma. Bila jumlah inti vokal sesuai jumlah not, gunakan posisi karakter terdekat dengan sela not untuk mengusulkan batas tanpa memecah digraf. Simpan usulan terpisah dari teks asli. Tahap 6 tidak memakai hasil deteksi lengkungan atau triplet.
5. **Evaluasi.** Setelah prediksi, bandingkan relasi digit–segmen dengan `data/annotations/alignment.json`. Kelompok hanya benar jika semua ID cocok. Ukur melisma terpisah dari segmen tanpa pemisah. Baris acuan yang hilang dan baris tanpa label dilaporkan terpisah.

### Membaca hasil dan batas evaluasi

`split_candidates` hanya dibuat untuk kelompok beberapa not dengan jumlah deret vokal `a/i/u/e/o` sama dengan jumlah not. Utamakan batas di antara konsonan tanpa membelah `ng`, `ny`, `kh`, atau `sy`, lalu pilih sela karakter terdekat dengan titik tengah not bertetangga. Ini usulan geometris, bukan pemenggalan baku. Overlay menunjuk pusat teks **sumber**, bukan hasil render di `target_x`.

`unmatched_digit_ids` tidak memasukkan `rest_ids`. `unmatched_lyric_ids` hanya menghitung segmen huruf. Satu bait bisa perlu review karena peringatan OCR baris meski setiap pasangan diterima. `link_precision` membagi relasi benar dengan relasi prediksi, `link_recall` dengan relasi acuan. Relasi memakai nomor digit dan urutan segmen, bukan ejaan. `melisma_accuracy` mengecualikan segmen `compound` yang ditandai manual. Skor tersebut tidak menguji apakah algoritma dapat membedakan melisma dari kata tanpa pemisah.

**Keluaran:** `data/aligned/<sampel>/alignment.json`, `data/debug/alignment/<sampel>/overlay.png` dan `data/debug/alignment/evaluation/metrics.json`.

## Acuan regresi pengenalan dan penyelarasan

Sembilan gambar yang sama dipakai untuk menyetel aturan dan memeriksa hasil. Angka di bawah bukan estimasi akurasi pada gambar baru. Bila segmentasi, skala, atau urutan kandidat berubah, tinjau ulang anotasi sebelum membandingkan metrik.

| Tahap | Hasil pada 17 baris | Berkas di `data/debug/` |
|---|---|---|
| 5A | Template 212/214; masing-masing varian PaddleOCR dan hybrid 214/214 digit benar | `recognition/evaluation/metrics.json` |
| 5B | CER pilihan 0% untuk 634 karakter acuan; 185/185 pusat sesuai toleransi; 4 baris perlu review | `recognition/evaluation/lyrics_metrics.json` |
| 6 | 209/209 relasi; 23/23 kelompok banyak not termasuk 17 melisma acuan; 5/5 istirahat dikecualikan; 16 pasangan perlu review | `alignment/evaluation/metrics.json` |

Untuk sampel baru, tambahkan `data/sample/sampelN.png`, periksa crop dan jalankan tahap yang diperlukan. Pertahankan gambar berlabel lain untuk template 5A. Periksa overlay sebelum membaca skor: komponen yang tidak terdeteksi tidak otomatis menjadi kesalahan OCR. Lihat `missing` dan `unscored` pada evaluasi 5B dan 6. Simpan gambar uji independen di luar proses penyetelan aturan.

## Step 7A — Lengkungan di bawah not: kandidat slur dan tie

[Notebook 07A](notebooks/07a_curve_detection.ipynb) mencari **bukti visual** sebelum menafsirkan makna musikal. Masukan: grayscale dan transformasi tahap 1, `layout.json`, `lines.json`, `dots.json`, `without_dots.png` dan `digits.json`. Tidak perlu model baru. Tahap ini tidak membaca pasangan lirik sebagai acuan, sehingga hasilnya dapat dibandingkan dengan tahap 6 secara terpisah.

### Metode yang digunakan pada Step 7A

| Metode | Fungsi di notebook | Tujuan dan alasan pemilihan |
|---|---|---|
| **Residual Mask Extraction** | `lower_mask` | Sisakan tinta di bawah digit agar badan angka dan penanda triplet tidak ikut dianalisis sebagai lengkungan. |
| **Connected Component Analysis (CCA)** | `fragments` → `cv2.connectedComponentsWithStats` | Kelompokkan piksel yang terhubung dalam 8 arah. Sambungan diagonal tetap utuh meskipun garis hanya setebal satu piksel. |
| **Contour Analysis** | `fragments` → `cv2.findContours`, `cv2.contourArea` | Gunakan hierarki kontur untuk membedakan bentuk berlubang dari goresan terbuka. Regresi memakai pusat tinta per kolom, bukan tepi kontur. |
| **Fragment Linking** | `bridge`, `chains` | Hubungkan fragmen hanya jika geometri ujung dan kontras grayscale mendukung sambungan. Hindari menyatukan dua kurva terpisah. |
| **Quadratic Polynomial Regression** | `fit_curve` → `np.polyfit` derajat 2 | Estimasikan arah lengkungan dengan metode kuadrat terkecil (*least squares*). Periksa juga kedalaman dan lereng agar kurva yang bagian tengahnya datar tidak dinilai dari parabola saja. |
| **Endpoint Association** | `associate` → `nearest` | Cari digit terdekat pada sumbu X untuk setiap ujung, tanpa memutus pencarian di garis birama. |
| **Pitch Comparison** | `associate` | Bandingkan nilai digit dan pergeseran oktaf di seluruh rentang. Digit yang sama pada oktaf berbeda tidak dianggap nada yang sama. |
| **Intersection over Union (IoU)** | `iou`, `evaluate` | Cocokkan kotak prediksi dengan anotasi berdasarkan luas tumpang tindih. Nilai ketepatan ID ujung secara terpisah agar kesalahan asosiasi tidak disamakan dengan kegagalan deteksi. |

Lima metode pertama mendeteksi bentuk. Dua berikutnya menghubungkan bentuk dengan not dan mengusulkan makna musikal. IoU hanya digunakan saat evaluasi, bukan untuk memilih kurva saat prediksi.

### Alur deteksi dan evaluasi

```mermaid
flowchart TD
    A[Salinan tanpa garis dan titik] --> B[Mask residual di bawah digit]
    B --> C[Komponen 8 arah dan kontur]
    C --> D[Jejak pusat tinta per kolom]
    D --> E{Celah dan arah sesuai?}
    E -->|Ya| F{Ada bukti grayscale?}
    F -->|Ya| G[Gabungkan fragmen tanpa mengisi piksel]
    E -->|Tidak| H[Periksa bentuk secara terpisah]
    F -->|Tidak| H
    G --> I[Ukur kedalaman, lereng dan regresi kuadratik]
    H --> I
    I --> J[Kurva lolos uji geometri]
    J --> K[Pasangkan ujung ke digit dan catat birama]
    L[Nilai digit dan titik oktaf] --> M[Usulkan slur, tie atau unknown]
    K --> M
    M --> N[JSON dan overlay]
    N --> O[Evaluasi kotak dan pasangan ujung]
    P[Anotasi visual] --> O
```

### 1. Residual mask dan analisis kontur

`H` adalah `digit_height` tahap 4. Kosongkan area sebelum `floor(digit_bottom)` dan kotak badan digit pada **salinan** mask. Jangan membagi baris di garis birama: lengkungan panjang dapat melintasinya. Langkah ini juga memisahkan penanda triplet yang berada di atas zona angka.

Gunakan komponen terhubung 8 arah dengan lebar minimal `max(2 px, 0,10H)` dan tinggi maksimal `0,80H`. `findContours` dengan `RETR_CCOMP` menolak objek tertutup yang luas lubangnya melebihi 10% luas kotak. Untuk setiap kolom, rata-ratakan Y piksel tinta komponen tersebut. Gunakan pusat piksel `(x + 0,5; y + 0,5)` agar garis tebal hanya menyumbang satu titik per kolom.

### 2. Fragment linking dengan bukti grayscale

Pada sampel 6 baris pertama terdapat celah tujuh kolom di mask Otsu. Closing global berisiko menyambungkan dua kurva yang berbeda. Karena itu, urutkan fragmen menurut X dan uji dua tetangga:

- Celah positif maksimal `0,55H`, selisih Y ujung dalam maksimal `0,15H`. Tolak sambungan bila salah satu ujung sudah naik lebih dari `0,08H` dibanding bagian dalamnya, diukur pada jendela sekitar `0,18H`.
- Interpolasikan garis penghubung kedua ujung hanya untuk menentukan area pencarian. Pada grayscale yang disesuaikan dengan skala mask, ambil piksel tergelap per kolom dalam radius `max(1 px, round(0,07H))`. Acuan latar adalah persentil ke-90 di sekitar celah, hingga satu `H` secara vertikal.
- Minimal 70% kolom harus lebih gelap setidaknya 32 tingkat intensitas dari latar. Simpan `gaps` dengan X awal, X akhir eksklusif, dan `gray_support`. Jangan menambahkan titik sintetis ke regresi. Jika gabungan gagal uji bentuk, periksa kembali fragmennya satu per satu.

### 3. Curve fitting dan validasi bentuk

Rentang kandidat harus selebar minimal `max(5 px, 0,5H)`, rasio lebar/tinggi minimal 1,7, dan tinggi maksimal `0,8H`. `coverage` adalah jumlah kolom teramati dibagi lebar rentang, minimal 0,65. Normalisasikan X menjadi `t = 2(x − x_awal)/(x_akhir − x_awal) − 1`.

Regresi kuadratik **least squares** memilih `a, b, c` yang meminimalkan jumlah kuadrat selisih antara Y teramati dan `ŷ = a·t² + b·t + c`. Karena Y bertambah ke bawah, kurva berbentuk mangkuk memerlukan `a < 0`. Galat relatif `E = sqrt(mean((y − ŷ)²)) / H` maksimal 0,11.

Kurva dengan bagian tengah datar tidak cukup dinilai dari parabola saja. Hitung kedalaman `D` dari median Y pada `abs(t) ≤ 0,4` dikurangi Y ujung yang lebih rendah di gambar, lalu bagi `H`. Syaratnya `D ≥ 0,065`. Pada sekitar `0,20H` titik di setiap ujung, lereng kiri minimal `+0,08` dan kanan maksimal `−0,08`. Garis lurus gagal uji ini.

`confidence = (coverage + min(1, D/0,18) + 1 − E/0,11) / 3` mengukur bentuk, bukan probabilitas slur/tie. Nilai `< 0,70` memicu `weak_shape`. Setiap kurva hasil penyambungan memicu `fragmented` walaupun skornya tinggi.

### 4. Endpoint association dan interpretasi musikal

Cari pusat X digit terdekat untuk masing-masing ujung dalam batas `0,55H`. Jika selisih jarak dua pilihan terdekat `< 0,12H`, tandai `ambiguous_endpoint`. Kedua ujung harus menunjuk digit berbeda dalam urutan naik; jika gagal, simpan bentuk dengan ID ujung `null` dan `unresolved_endpoints`. `digit_ids` memuat seluruh rentang inklusif. `crossed_barline_ids` memakai pusat X birama di antara ujung visual.

Bandingkan pasangan `(nilai digit, jumlah titik oktaf atas − jumlah titik oktaf bawah)` untuk semua digit dalam rentang:

| Bukti | `interpretation` | Tindakan |
|---|---|---|
| Terdapat nada berbeda | `slur_candidate` | Pertahankan rentang not |
| Dua nada sama termasuk oktaf | `tie_candidate` | `confirm_tie`: nada sama belum membuktikan tie |
| Lebih dari dua nada identik | `unknown` | `repeated_pitch` |
| Ujung ambigu/tidak ditemukan, istirahat, atau digit tidak pasti | `unknown` | Periksa alasan di `review_reasons` |

Belum ada penggabungan durasi atau perubahan alignment. Metode ini hanya mencari lengkungan **di bawah** digit. Tinta yang bertumpang tindih dengan badan angka dapat hilang dari mask residual. Fragmen yang tidak bertetangga menurut X tidak dicoba sebagai pasangan.

### 5. Keluaran dan evaluasi

- `data/interpreted/<sampel>/curves.json`: ID kurva berlaku per `line_id`. `bbox`, `fragment_boxes`, `curve_points`, `gaps` dan koefisien `fit` memakai koordinat potongan, dengan X fit dinormalisasi. `bbox_processed`, `bbox_original` dan `curve_points_original` menelusuri lokasi ke mask dan gambar asli.
- `data/debug/interpretation/curves/<sampel>/`: `notation_XX_residual.png` dan `overlay.png`. Warna merah hanya menunjukkan celah yang dihubungkan, bukan tinta yang teramati. Lihat [README](README.md) untuk legenda.
- `data/annotations/curves.json`: 17 baris acuan, termasuk 11 baris negatif. Ada 11 lengkungan, satu putus pada sampel 6 dan tiga lintas birama pada sampel 4, 6, 8. Anotasi dibaca setelah prediksi, bukan untuk menentukan ambang per gambar.
- `data/debug/interpretation/evaluation/curves_metrics.json`: cocokkan kotak per baris secara satu lawan satu dari IoU terbesar, minimum 0,5. IoU = luas irisan dibagi luas gabungan kotak asli. Pasangan cocok menjadi TP, prediksi tersisa FP, acuan tersisa FN. `precision = TP/(TP+FP)`, `recall = TP/(TP+FN)`, `F1 = 2TP/(2TP+FP+FN)`. Penyebut nol menghasilkan `null`.
- `endpoint_accuracy` mensyaratkan kedua ID ujung benar di antara TP. `fragmented_recall` dan `cross_barline_recall` memakai seluruh acuan kategori terkait sebagai penyebut; kedua ujung dan status khusus harus benar. `missing` dan `unscored` dilaporkan terpisah. Metrik tidak mengukur kebenaran interpretasi musikal atau akurasi pada font baru.

### Acuan regresi Step 7A

Pada sembilan sampel, 11 lengkungan terdeteksi dari 11 acuan, tanpa FP atau FN (precision, recall dan F1 masing-masing 1,00). Kedua ujung benar pada 11/11 kurva, termasuk 1/1 kurva putus dan 3/3 kurva lintas birama. Tidak ada deteksi pada 11 baris negatif. Tujuh kolom celah di sampel 6 baris pertama memiliki bukti grayscale.

Interpretasi menghasilkan 8 kandidat slur dan 3 kandidat tie. Empat kurva ditandai untuk ditinjau: tiga kandidat tie dan satu kurva terputus. Jumlah ini bukan skor akurasi interpretasi.

## Step 7B — Deteksi triplet sederhana berpengapit

[Notebook 07B](notebooks/07b_triplet_detection.ipynb) membedakan angka penanda ritme dari digit nada. **Masukan:** grayscale dan transformasi tahap 1, `layout.json`, `lines.json`, `dots.json`, `without_dots.png`, dan `digits.json`. Tahap 6 dan 7A tidak dipakai untuk memutuskan triplet. Gambar asli dipakai untuk overlay.

### Metode yang digunakan pada Step 7B

| Metode | Fungsi di notebook | Tujuan dan alasan pemilihan |
|---|---|---|
| **Upper Zone Extraction** | `components` | Batasi pencarian di atas badan angka agar not `3` biasa tidak menjadi penanda. Gunakan salinan tanpa beam karena penanda bisa menyentuh garis. |
| **Connected Component Analysis (CCA)** | `components` → `cv2.connectedComponentsWithStats` | Pisahkan komponen tegak dan mendatar dengan ketetanggaan 8 arah agar tinta diagonal tetap utuh. |
| **Geometric Grouping** | `bracket`, `enclosing_box` | Cari dua lengan yang melengkung turun ke luar. Bentuk dan posisi menentukan rentang, bukan jumlah not yang diharapkan. |
| **PaddleOCR Text Recognition** | `crops`, `recognize` | Baca penanda terisolasi dengan `en_PP-OCRv5_mobile_rec`, model CPU yang sama dengan Step 5A. |
| **Majority Voting** | `consensus` | Minta kesepakatan antarvariasi crop agar satu prediksi lemah tidak cukup untuk menetapkan triplet. |
| **Triplet Association** | `associate`, `decide` | Bandingkan anggota rentang pengapit dengan anggota beam dan tahan kelompok yang tumpang tindih atau ritmenya kompleks. |
| **Intersection over Union (IoU)** | `iou`, `match`, `evaluate` | Cocokkan kotak penanda secara independen dari nilai OCR dan daftar anggota agar kedua kesalahan bisa dibedakan. |

### Alur deteksi dan evaluasi

```mermaid
flowchart TD
    A[Mask tanpa garis dan titik] --> B[Komponen zona atas]
    B --> C[Penanda tegak dan lengan mendatar]
    C --> D{Dua lengan sesuai?}
    D -->|Tidak| E[Simpan penanda tanpa pasangan]
    D -->|Ya| F[Crop grayscale, biner dan normalisasi]
    F --> G[PaddleOCR dan konsensus]
    D -->|Ya| H[Digit dalam rentang pengapit]
    I[Beam, birama dan titik durasi] --> H
    G --> J{Penanda 3 dan kelompok sederhana tanpa konflik?}
    H --> J
    J -->|Ya| K[Triplet dengan pengali dua pertiga]
    J -->|Tidak| L[Review tanpa pengali]
    E --> M[JSON dan overlay]
    K --> M
    L --> M
    M --> N[Evaluasi penanda dan anggota]
    O[Anotasi visual] --> N
```

### 1. Zona atas dan pengapit

`H` adalah `digit_height` tahap 4. Baca baris piksel sebelum `floor(digit_top)` dan sisakan jarak minimal `0,10H` antara bawah komponen dan atas badan digit. Kriteria memakai ukuran kotak `w × h` lokal:

- **Penanda:** `0,40H ≤ h ≤ 1,10H`, `0,20 ≤ w/h ≤ 1,05` dan kepadatan tinta minimal 20%. Ukuran saja tidak membuktikan bahwa penanda bernilai `3`.
- **Lengan:** `w ≥ 0,55H`, `w ≥ 2,5h`, `h ≤ 0,55H`. Ambil median Y tinta pada 15% kolom paling kiri dan paling kanan (minimal satu kolom). Selisih absolut minimal `0,045H`. Y bertambah ke bawah, sehingga median kiri lebih besar menandai lengan kiri dan sebaliknya.
- **Pasangan:** celah setiap lengan ke penanda `0–0,65H`. Pusat Y lengan harus berada dalam tinggi penanda dengan toleransi `0,10H`. Beda Y atas kedua lengan maksimal `0,20H`; lengan pendek minimal separuh lebar lengan panjang. Pilih jumlah celah terkecil. Bila tidak ada pasangan, simpan `unpaired_markers` tanpa OCR atau rasio.

### 2. OCR penanda dan pemungutan suara

Sesuaikan grayscale ke skala mask dan potong pada posisi baris. Isolasi komponen penanda menurut label CCA. Versi grayscale mempertahankan tepi di sekitar mask yang didilasi; biner memakai tinta hitam pada putih. Beri keduanya margin putih 15% tinggi, minimal 2 px. Versi ketiga memperbesar atau memperkecil biner secara proporsional hingga sisi terpanjang 38 px pada kanvas 48 × 48.

`TextRecognition` membaca tiga crop dalam satu batch di CPU, dua thread, MKL-DNN nonaktif. Simpan teks dan confidence mentah setiap varian di `marker.predictions`. Hanya satu digit `0–9` setelah pemangkasan spasi dengan skor `≥ 0,80` yang memberi suara. Dua suara sama menetapkan `marker.value`. Tanpa konsensus, nilainya `null`. Nilai selain `3` tidak dikoreksi otomatis.

### 3. Asosiasi anggota dan rasio

Ambil digit yang pusat X-nya berada dalam rentang `[kiri, kanan)` kotak gabungan pengapit dan penanda. Periksa kesamaan **seluruh daftar ID berurutan** dengan anggota beam tingkat 1, bukan hanya jumlahnya. Kelompok masuk `review_candidates` jika salah satu kondisi berikut terjadi:

| `review_reasons` | Kondisi |
|---|---|
| `uncertain_marker`, `other_marker` | Tidak ada konsensus atau hasil bukan `3` |
| `member_count`, `beam_mismatch` | Anggota bukan tiga atau tidak ada tepat satu beam utama dengan daftar anggota yang sama |
| `uncertain_digit` | Digit perlu review, kosong, atau diduga gabungan |
| `complex_rhythm` | Ada titik durasi dalam rentang atau salah satu anggota tidak memiliki tepat satu beam |
| `cross_barline`, `overlap` | Pusat birama ada di dalam rentang atau digit dipakai lebih dari satu kandidat |

Untuk triplet sederhana, tiga nilai dasar yang sama mengisi waktu dua nilai dasar. `durasi_per_anggota = durasi_dasar × 2/3`. Simpan `duration_multiplier` sebagai `numerator: 2`, `denominator: 3` hanya pada kelompok diterima; kandidat review mendapat `null`. Tidak ada perubahan durasi sumber, hasil OCR not atau pasangan lirik. Satu triplet tidak harus dinyanyikan dengan satu suku kata.

### 4. Keluaran, evaluasi dan batasan

- `data/interpreted/<sampel>/triplets.json` menyimpan daftar `triplets`, `review_candidates`, dan `unpaired_markers` per baris. ID berlaku di dalam `line_id`. Kotak kelompok meliputi penanda dan pengapit, bukan badan not. Kelompok, penanda dan lengan masing-masing memiliki `bbox`, `bbox_processed` dan `bbox_original`.
- `data/debug/interpretation/triplets/<sampel>/` menyimpan overlay, mask zona atas yang tidak kosong, serta crop OCR. Lihat [README](README.md) untuk warna. Gunakan `data/annotations/triplets.json` hanya setelah ekspor. Kunci adalah nama sampel dan baris notasi; `digits` memakai urutan mulai 1.
- `data/debug/interpretation/evaluation/triplets_metrics.json`: cocokkan kotak penanda asli satu lawan satu dari IoU terbesar, minimum 0,5. Untuk deteksi, hanya `triplets` yang dihitung. `precision = TP/(TP+FP)`, `recall = TP/(TP+FN)` dan `F1 = 2TP/(2TP+FP+FN)`. Prediksi pada baris negatif dihitung sebagai FP.
- `marker_accuracy` dan `member_accuracy` membandingkan nilai OCR dan daftar digit masing-masing pada gabungan kandidat diterima dan review. `complete_accuracy` mensyaratkan kelompok diterima, nilai dan anggota tepat. Ketiganya dibagi jumlah seluruh acuan positif, termasuk yang tidak ditemukan. Penyebut nol menghasilkan `null`. `missing` dan `unscored` tidak masuk skor.
- Acuan positif hanya ada di sampel 5 baris pertama: digit 1–3, 9–11 dan 16–18. Enam belas baris lain adalah kontrol negatif. Ini belum menguji font baru, penanda tanpa pengapit, pengapit yang menyatu dengan penanda, atau pola ritme campuran. Penanda yang tidak lolos penyaringan bentuk tidak muncul sebagai kandidat.

### Acuan regresi Step 7B

Pada 9 sampel (17 baris), ketiga kelompok acuan diterima tanpa review. Ketiga penanda dan ketiga daftar anggota benar. Tidak ada FP atau FN, sehingga precision, recall dan F1 masing-masing 1,00. Ketiga variasi OCR sepakat membaca `3` pada setiap kelompok. Tidak ada deteksi pada 16 baris negatif.

| Kelompok pada sampel 5 baris pertama | Nomor digit | Beam utama | Pengali tiap anggota |
|---|---|---|---|
| `triplet_001` | 1, 2, 3 | `beam_006` | 2/3 |
| `triplet_002` | 9, 10, 11 | `beam_005` | 2/3 |
| `triplet_003` | 16, 17, 18 | `beam_001` | 2/3 |

Nomor beam mengikuti urutan deteksi garis, bukan posisi mendatar. Gunakan `beam_ids` untuk pencocokan, bukan kesamaan nomor triplet dan beam.

## Step 7C — Penyempurnaan alignment dan integrasi simbol

[Notebook 07C](notebooks/07c_alignment_refinement.ipynb) membaca `alignment.json` tahap 6, `curves.json` tahap 7A, `triplets.json` tahap 7B, `layout.json`, `lines.json` dan `dots.json`. Tujuannya menguji apakah bukti musikal mengurangi ambiguitas geometri. Hasil lama tidak ditimpa. Tahap 6 dan 7C menggunakan [modul alignment yang sama](src/notation_detection/alignment.py) untuk membentuk kandidat, mencari jalur, dan mengukur ketepatan.

### Metode yang digunakan pada Step 7C

| Metode | Fungsi | Alasan pemilihan |
|---|---|---|
| **Spatial Reasoning** | `curve_rules` | Ubah ID digit dalam satu kurva menjadi interval berurutan pada baris notasi yang sama. |
| **Soft Constraints** | `symbol_cost` | Beri bobot slur menurut kualitas bentuk; slur tidak selalu berarti satu suku kata. |
| **Hard Constraints** | `curve_rules`, `symbol_cost` | Larang pasangan parsial hanya untuk tie yang sudah dikonfirmasi manual, bukan sekadar dua angka bernilai sama. |
| **Constrained Dynamic Programming** | `align`, `solve`, `refine` | Optimalkan seluruh bait tanpa mengubah urutan atau mengizinkan kelompok melintasi istirahat. Hitung ulang margin terhadap jalur alternatif yang masih sah. |
| **Penggabungan berdasarkan ID** | `enrich`, `refine_line` | Pertahankan satu peristiwa per digit, rujukan kurva dan rasio ritme tanpa memaksa anggota triplet memiliki lirik yang sama. |
| **Deteksi konflik** | `conflicts`, `assignments` | Temukan kurva yang terbagi ke beberapa token atau kehilangan pasangan, termasuk perbedaan antar bait. |
| **Evaluasi berpasangan** | `compare`, `evaluate`, `score` | Gunakan acuan, unit perbandingan dan penyebut yang sama sebelum dan sesudah refinement. |

### Alur pemrosesan

```mermaid
flowchart TD
    A[Baseline tahap 6] --> B[Cocokkan gambar, baris dan digit]
    C[Kurva tahap 7A] --> B
    D[Triplet tahap 7B] --> B
    B --> E[Aturan slur dan tie]
    F[Konfirmasi tie manual] --> E
    E --> G[DP monoton per bait]
    B --> H[Hubungkan anggota triplet dengan pengali]
    G --> I[Bandingkan pasangan dan konflik]
    H --> J[Gabungkan simbol dan lirik]
    I --> J
    J --> K[notation.json dan overlay]
    A --> L[Evaluasi baseline dan refinement]
    K --> L
    M[Anotasi alignment] --> L
```

### 1. Aturan dan biaya simbol

Setiap kandidat pasangan mengambil satu segmen lirik dan interval digit `I = [start, end)`. Kurva memiliki interval `K` dengan indeks akhir eksklusif. `C_total = C_geometri + Σ Δ(I,K)` untuk setiap pasangan, ditambah biaya melewati not atau lirik seperti Step 6. Tidak ada perubahan biaya untuk melewati digit atau token. Kandidat yang dilarang tidak dimasukkan ke graf DP.

| Bukti | Pengaruh pada kandidat |
|---|---|
| Slur tanpa peringatan, `I` sama persis dengan `K` | Bonus `Δ = −0,30 × confidence` |
| Slur tanpa peringatan, `I` beririsan tetapi tidak mencakup seluruh `K` | Penalti `Δ = +0,25 × confidence` |
| `I` mencakup seluruh slur dan digit tambahan, atau tidak beririsan | `Δ = 0` |
| Tie terkonfirmasi, `I` mengambil sebagian tetapi tidak semua anggota tie | Pasangan dilarang |
| Tie belum terkonfirmasi, kurva meragukan, atau `unknown` | Tidak mengubah biaya |
| Triplet | Tidak mengubah biaya atau batas suku kata |

Bobot 0,30 dan 0,25 adalah heuristik, bukan hasil pelatihan. Contoh: slur dengan skor 0,90 mengurangi biaya pasangan tepat sebesar 0,27; dua pasangan yang masing-masing hanya mengambil sebagian mendapat total penalti 0,45. Bonus dapat membuat biaya lokal negatif. Graf tetap tanpa siklus karena tiap langkah memajukan indeks. `symbol_cost` mencatat perubahan biaya pasangan. Bandingkan akurasi, bukan besar biaya total dua metode yang berbeda.

### 2. Tie, ritme, dan konflik

`confirmed_ties` adalah set tuple `(nama sampel, line_id, curve_id)` di notebook, kosong secara default. Hanya ID `tie_candidate` yang dapat dikonfirmasi. Digit lanjutan mendapat `tie_from`, bukan suku kata baru. Bila seluruh interval tidak dapat dipasangkan, digit boleh dilewati dan konflik dilaporkan. Usulan pemenggalan per digit ditahan jika menyentuh lanjutan tie. Konfirmasi tidak menghapus bukti asli atau peringatan lain seperti `fragmented`.

Untuk tiap anggota triplet diterima, simpan `triplet_id` dan `duration_multiplier` dari 7B. `null` berarti tidak ada pengali triplet yang diterapkan, bukan durasi nol. Kandidat review tetap terpisah. Belum ada perhitungan durasi absolut.

Setiap bait memiliki peta digit ke `lyric_id`. Kurva slur/tie dengan anggota tanpa lirik diberi konflik `unmatched`; bila semua anggota terpasang tetapi pemilik berbeda, tandai `split`. Ini alasan untuk memeriksa, bukan bukti kesalahan musikal. Simpan `baseline_conflicts`, `conflicts`, dan `changes`. Pasangan baru atau berubah ditandai `alignment_changed`; pasangan yang masih bertentangan dengan kurva diberi `curve_conflict`. Peringatan OCR, ambang margin 0,25 dan biaya tinggi 0,85 tetap mengikuti Step 6.

### 3. Keluaran dan evaluasi

- `data/interpreted/<sampel>/notation.json`: `lines[]` berisi `digits`, `dots`, `beams`, `barlines`, `curves`, `triplets` dan `lyrics[]`. Gunakan `line_id` bersama nama gambar; untuk membandingkan pasangan gunakan nama berkas lirik dan `lyric_id`, bukan nomor alignment yang dapat berubah. Baris instrumental dan `unpaired_lyrics` tetap disimpan.
- `pending_curve_ids` dan `symbol_review` memisahkan review simbol dari review alignment. `confirmed_tie_ids` mencatat konfirmasi yang dipakai. `needs_review` tingkat gambar juga mempertimbangkan lirik tanpa baris notasi.
- `data/debug/interpretation/refinement/<sampel>/overlay.png` menampilkan pasangan baru, kurva, konflik, dan kotak triplet pada gambar asli. Bandingkan dengan `data/debug/alignment/<sampel>/overlay.png`.
- `data/debug/interpretation/evaluation/refinement_metrics.json` menyimpan `baseline`, `refined`, `symbols`, `changed_segments` dan rincian per bait. `margin_changes` menunjukkan selisih terhadap alternatif terbaik untuk token yang ada di kedua hasil. Review dan konflik dihitung juga pada bait tanpa acuan; akurasi memakai `data/annotations/alignment.json` hanya untuk baris berlabel. Periksa `missing` dan `unscored`.
- Keterbatasan: bukti simbol tidak menambah kandidat di luar jendela geometri Step 6. Margin yang meningkat bukan jaminan bahwa not benar. Nilai hasil pada sampel regresi tidak mengukur generalisasi atau kebenaran interpretasi slur/tie.

### Acuan regresi Step 7C

Hasil sembilan sampel, 17 baris lirik, tanpa konfirmasi tie manual:

| Ukuran | Baseline Step 6 | Refinement Step 7C |
|---|---:|---:|
| Relasi digit–segmen benar | 209/209 | 209/209 |
| Segmen dengan anggota tepat | 185/185 | 185/185 |
| Kelompok melisma acuan tepat | 17/17 | 17/17 |
| Istirahat dikecualikan | 5/5 | 5/5 |
| Pasangan bermargin di bawah 0,25 | 6 | 2 |
| Pasangan perlu review | 16 | 12 |
| Baris lirik perlu review | 10 | 9 |
| Konflik kurva–lirik | 0 | 0 |

Tidak ada digit yang berpindah ke segmen lain. Pada sampel 7 dan 8, bukti slur meningkatkan margin pasangan di sekitar lengkungan karena jalur alternatif yang membelah kelompok menjadi lebih mahal. Misalnya, margin `ha` pada baris kedua sampel 7 berubah dari 0,2386 menjadi 0,8810. Ini mengurangi peringatan, bukan meningkatkan akurasi terukur.

Dari 11 kurva, tujuh slur tanpa peringatan memengaruhi biaya. Satu lengkungan terputus dan tiga kandidat tie tetap perlu pemeriksaan simbol. Tiga triplet memberi pengali 2/3 pada sembilan digit tanpa memaksa pasangan lirik yang sama.

## Step 8A — Analisis font 48 pt

[Notebook](notebooks/08a_parnumation_analysis.ipynb) · [Tabel karakter, contoh, dan batas embedding](PARNUMATION.md)

Masukan: `assets/fonts/Parnumation3.0.ttf` dan Arial reguler sistem (`ARIAL_TTF` bila perlu). Analisis ini tidak bergantung pada gambar, anotasi, atau keluaran 7C. Ulangi bila file font berubah.

```mermaid
flowchart TD
    A[Dua file TrueType] --> B[Periksa nama dan cmap]
    B --> C[Ukur advance, bearing dan batas glyph]
    C --> D[Render contoh pada baseline yang sama]
    D --> E[Empat panel PNG]
    D --> F[Proyeksi zona beam untuk pasangan 5 dan 6]
    F --> G[Uji jumlah pita, jangkauan dan jarak slot]
    G --> H[font_metrics.json]
    C --> H
```

| Metode | Implementasi | Tujuan dan alasan |
|---|---|---|
| Unicode cmap lookup dan metrik horizontal TrueType | `inspect_font`, fontTools `TTFont` | Periksa nama lengkap, baca `getBestCmap`, `head`, `hhea`, `hmtx`, `glyf` dan `OS/2`. Advance nol tidak berarti tanpa tinta. |
| Rasterisasi FreeType dan bounding box mask | `render`, Pillow `Layout.BASIC` | Ukur string aktual dari baseline kiri, termasuk tinta di luar advance. Hindari perkiraan berdasarkan panjang string. |
| Perbandingan visual pada baseline bersama | `panel`, `notes` | Pisahkan bentuk glyph, langkah kursor dan posisi vertikal. Tampilkan kode literal dengan spasi ditandai pada label saja. |
| Profil proyeksi biner horizontal dan vertikal | `beam_probe`, NumPy | Hitung tingkat garis tanpa menghitung piksel digit. Periksa jangkauan masing-masing garis pada contoh positif dan negatif. |

**Satuan.** `advance_pt = advance_units × 48 / units_per_em`. Jumlah advance adalah ukuran desain tanpa kerning. Simulasi memakai `48 × 144 / 72 = 96` piksel per em. Langkah raster bisa dibulatkan; jangan mengakumulasikan pembulatan itu untuk posisi slide. Jarak pusat slot yang diukur dari kursor raster dibandingkan dengan `(n + 1) × langkah digit` dengan toleransi satu piksel per langkah untuk `n` spasi.

**Zona uji.** Ambil piksel di atas batas atas `56` polos dengan intensitas mask ≥ 128 dari 255. Deretan baris bertinta yang berurutan membentuk satu pita. Dalam tiap pita, setiap kolom dari pusat slot pertama hingga pusat slot terakhir harus berisi tinta. Ini uji cakupan horizontal, bukan pembuktian konektivitas diagonal atau pemeriksaan semua kemungkinan tabrakan.

**Keluaran** di `data/debug/parnumation/`:

- `font_metrics.json`: `size_pt`, `dpi`, `fonts.notation` dan `fonts.lyrics` memuat nama, versi, satuan em, ascent/descent, `fs_type` dan `glyphs` berdasarkan karakter. `bbox_units` berupa `[xMin,yMin,xMax,yMax]` relatif ke baseline, Y ke atas, `null` untuk spasi tanpa tinta. `lsb_units` adalah jarak sisi kiri.
- `experiments` berisi `character_map`, `octave`, `legato`, `beam` dan `mixed`. Tiap rekaman menyimpan `role`, `text`, `advance_pt`, `raster_advance_pt` dan `ink_bbox_pt` `[kiri,atas,kanan,bawah]` relatif ke baseline, Y ke bawah. `beam` menambahkan `spaces`, `repeated`, `center_distance_pt` dan `bands` (cakupan per pita dari atas).
- `character_map.png` menampilkan contoh simbol, triol dan lebar Arial; `octave_experiments.png` membandingkan oktaf; `legato_experiments.png` membandingkan kurva tetap dan dinamis; `beam_experiments.png` menampilkan variasi spasi, kontrol negatif, titik dan tingkat campuran. Panel adalah pilihan contoh, bukan seluruh cmap.

**Hasil lokal.** Parnumation 3: 151 entri Unicode, Arial: 2792. Keduanya 2048 unit/em. Satu slot Parnumation 28,8046875 pt, berbeda dari spasi Arial 13,3359375 pt. Untuk `jklJKL` dengan 0–3 spasi yang didahului prefiks, 24/24 pola memiliki jumlah pita dan jangkauan yang sesuai. Tiga kontrol tanpa pengulangan prefiks gagal menjangkau digit kedua sebagaimana diharapkan. Hasil ini khusus pasangan digit biasa dan renderer lokal, bukan validasi PowerPoint atau seluruh kombinasi simbol.

## Step 8B — Encoding Parnumation

[Notebook](notebooks/08b_parnumation_encoding.ipynb) · [Modul](src/notation_detection/parnumation.py) · [Aturan karakter](PARNUMATION.md)

```mermaid
flowchart TD
    A[7C. notation.json per gambar] --> B[Gabungkan digit, titik durasi dan birama]
    B --> C[Urutkan pusat X asli]
    C --> D[Bangun slot dan indeks ID]
    D --> E[Hitung tingkat beam per sisi]
    D --> F[Petakan triol dan rentang kurva]
    E --> G[Gabungkan prefiks dan karakter dasar]
    F --> G
    G --> H[Audit ID dan langkah tiap slot]
    M[8A. font_metrics.json] --> H
    H --> I[JSON dan TXT UTF-8]
    H --> J[PNG dan ringkasan evaluasi]
```

| Metode | Implementasi | Alasan |
|---|---|---|
| Pemetaan berbasis tabel dan relasi ID | `_digit_code`, `OCTAVES`, `BARS` | Titik oktaf mengubah kode digit tanpa slot baru. Istirahat tetap `0`. Tidak mengira-ngira nada yang hilang. |
| Pengurutan spasial stabil | `_center`, `encode_line` | Satukan `digit.x` dengan `bbox_original.x + w/2` titik durasi dan birama. Titik tanpa digit sebelumnya tetap ada. Jangan campur koordinat crop dan gambar asli. |
| Indeks slot dan pelapisan interval | `encode_line` | ID berlaku per baris. Beam mengikuti sisi antarslot; triol dan kurva mengikuti rentang inklusif. Dengan demikian prefiks dapat bertumpuk tanpa menambah lebar. |
| Audit multiset dan metrik desain | `audit`, `Counter`, `font_metrics.json` | Bandingkan ID digit, birama, titik durasi dan oktaf dengan sumber termasuk jumlah kemunculan. Jumlah advance karakter setiap slot harus 1229 unit untuk font 8A ini. |
| Rasterisasi FreeType | `preview`, Pillow `Layout.BASIC` | Hitung kotak string per baris dengan anchor baseline kiri, tambah margin agar tinta di luar advance terlihat. Simulasi 48 pt pada 144 dpi, bukan PowerPoint. |

**Aturan.** Untuk beam dari indeks `a` ke `b`, ambil tingkat maksimum semua beam yang melintasi sisi `a ≤ i < b`; 0/1/2/3 menjadi kosong/`j`/`k`/`l`. Keanggotaan harus berurutan selain spasi. Beam satu anggota memakai satu sisi ke spasi penyangga dan ditandai `single_slot_beam`. Tanpa anggota, `empty_beam` tidak digambar. ID spasi tak dikenal, jumlah negatif/bukan integer, pitch tidak valid atau beam melompati simbol lain menghentikan encoding.

Triol yang diterima harus bertanda 3, tiga digit berurutan dan tanpa review. Jika tidak, `unsupported_triplet` atau `non_contiguous_triplet`. Kurva tanpa ujung yang dapat dipakai menghasilkan `missing_curve_span`. Rentang mencakup titik dan birama di tengah. Kurva tertunda tetap digambar berdasarkan bentuknya tanpa mengonfirmasi tie atau mengubah lirik. Noise tidak ditulis; dua kandidat napas belum dikonversi menjadi tanda baca. Kandidat vertikal, penanda tak berpasangan dan rincian keraguan OCR tetap dapat ditelusuri ke 7C.

**Kontrak.** `data/output/<sampel>/parnumation.json` menyimpan `image`, jalur relatif `source`, `unpaired_lyrics`, `needs_review` dan `lines[]`. Tiap baris menyimpan `line_id`, `code`, `slots[]`, `lyrics[]` (nama crop, teks, alignment), `pending_curve_ids`, `confirmed_tie_ids`, `source_needs_review`, `encoding_review` dan `needs_review` gabungan. Tiap slot menyimpan `id`, `x` asli (keduanya null untuk spasi), `base`, `beam_ids`, `octave_dot_ids`, `curve_ids`, `triplet_id`, `upper`, `beam`, `lower` dan `code`. Gunakan ID, bukan indeks karakter, untuk mengambil pasangan lirik. `parnumation.txt` memuat not saja. Pratinjau dan `metrics.json` berada di `data/debug/parnumation/encoding/`.

**Regresi.** Sembilan sampel acuan mencakup 17 baris, 214 digit termasuk 5 istirahat, 27 titik oktaf, 43 titik durasi, 66 birama, 80 beam, 11 kurva (4 tertunda) dan 3 triol. Enam beam satu anggota dan dua kandidat napas perlu pemeriksaan encoding. Notebook membandingkan 12 pola spasi dengan 8A dan menguji lengkungan pendek serta panjang. Hitungan ini mengukur cakupan terhadap 7C, bukan akurasi terhadap transkripsi manual.

## Step 8C — Tata letak slide 48 pt

[Notebook](notebooks/08c_slide_layout.ipynb) · [Modul](src/notation_detection/layout.py) · [Konvensi font](PARNUMATION.md)

```mermaid
flowchart TD
    A[7C. Token dan jangkar per bait] --> D[Proyeksi jangkar ke slot not]
    B[8B. Slot padat dan penyangga] --> D
    C[8A. Advance kedua font] --> E[Hitung lebar dan jarak minimum]
    D --> E
    E --> F[Tambah spasi dan encode ulang 8B]
    F --> G[Batasi titik potong]
    G --> H[Dynamic programming per baris sumber]
    H --> I{Semua kelompok muat?}
    I -->|Tidak| J[Hentikan dan laporkan baris]
    I -->|Ya| K[Posisikan token dan susun slide]
    K --> L[Audit token, pasangan dan batas]
    L --> M[JSON koordinat dan pratinjau PNG]
```

| Metode | Implementasi | Tujuan dan alasan |
|---|---|---|
| Pengukuran advance desain | `layout_score`, `_verse` | Jumlahkan advance Arial dari 8A per token tanpa kerning. Titik dan koma menambah ruang di kanan tanpa mengubah pusat suku kata. |
| Interpolasi linear jangkar | `_anchor` | Pertahankan `target_x` dari 7C relatif terhadap digit pertama dan terakhir. Melisma tidak otomatis dipusatkan dan usulan pemecahan kata tidak diterapkan. |
| Pemenuhan kendala jarak diskret | `_spacing`, `_layout_line`, `encode_line` | Tambah slot utuh pada jarak yang kurang untuk semua bait. Jalankan ulang encoder agar beam dan lengkungan tetap melintasi spasi. |
| Pemenggalan optimal pada graf asiklik | `_breaks`, `_wrap` | Coba fragmen dari batas aman ke batas aman. Dynamic programming menghindari pilihan lokal yang menyisakan fragmen kecil atau memutus simbol. |
| Penempatan absolut dan pengisian slide berurutan | `_place_words`, `layout_score` | Pusatkan gabungan not dan lirik, lalu kelompok baris secara vertikal. Jaga ukuran huruf tetap. |
| Audit korespondensi dan rasterisasi | `audit`, `preview` | Cocokkan urutan ID dan teks sumber, periksa jangkar, jarak serta batas. Pillow FreeType `Layout.BASIC` menggambar per slot dan token pada 144 dpi, bukan dengan tab atau spasi Arial. |

### Dari piksel sumber ke poin slide

Slide 16:9 berukuran 960 × 540 pt, margin 28 pt tiap sisi. Satu slot `S = 28,8046875 pt`. Lebar lirik `W` adalah jumlah `advance_pt` karakter pada 48 pt. Dengan pusat digit sumber `xa, xb`, hitung `f = (target_x − xa)/(xb − xa)` atau 0 untuk satu digit. Untuk indeks slot `a, b` mulai 0, pusat lirik lokal `C = S × (a + 0,5 + f × (b − a))`. Posisi absolut kiri = asal fragmen + `C − W/2`. Ini mempertahankan hubungan musikal, bukan skala halaman sumber.

Untuk dua segmen berurut, jarak minimum `D = (W1 + W2)/2 + lebar tanda setelah segmen 1 + 13,3359375 pt` (satu spasi Arial). Tambahkan `max(0, ceil((D − (C2 − C1))/S))` slot sebelum kelompok kanan. Jika dipisah birama tepat di depan digit kanan, bagi tambahan di kedua sisi birama. Proses berdasarkan awal kelompok kanan, gunakan jarak baru untuk bait berikutnya. Penambahan tidak memperkecil jarak pasangan yang berurutan. Samakan kedua langkah triol ke nilai terbesar; pengapit tambahan tetap berstatus `extended_triplet`. Spasi penyangga 8B dihitung sekali, bukan tambahan ketukan.

Tanda hubung berada di tengah ruang antarsegmen lirik, atau tepat sesudah segmen terakhir bila berganti baris. Koma dan titik menempel pada segmen sebelumnya. Token tetap terpisah dan dapat ditelusuri melalui ID lokal per bait. Segmen tanpa pasangan atau pemisah tanpa segmen di awal memerlukan koreksi sumber; jangan menebak posisi. Lirik tanpa baris notasi diteruskan sebagai `unpaired_lyrics`, tidak ditempatkan otomatis.

### Pemenggalan dan halaman

Jangan memotong beam, triol, kurva (termasuk lintas birama), kelompok digit satu segmen lirik atau digit dengan titik durasinya. Jangan mulai fragmen baru dengan garis birama. Hitung lebar gabungan dari tepi not dan seluruh bait, termasuk tanda akhir. Saat berpindah baris buang hanya jarak tambahan di batas potong, bukan spasi penyangga. Setiap pilihan harus muat dalam 904 pt. Minimalkan secara leksikografis `(jumlah fragmen, jumlah potongan bukan setelah birama, jumlah kuadrat sisa lebar)`. Baris sumber berbeda tidak digabung menjadi satu baris.

Tinggi blok `102 + 66 × jumlah bait` pt: ruang not 76 pt di atas dan 26 pt di bawah baseline; per bait 6 pt jarak, 46 pt di atas dan 14 pt di bawah baseline. Pisahkan blok dengan 24 pt. Tambahkan slide saat tinggi total akan melewati 484 pt. Satu kelompok terlalu lebar atau satu blok terlalu tinggi menghasilkan `ValueError`, bukan pemotongan atau pengecilan font. Setiap gambar dimulai di slide baru.

### Kontrak dan evaluasi

- `data/output/<sampel>/layout.json`: `image`, `width`, `height`, `size_pt`, `slot_pt`, nama `fonts`, `slides[].rows[]`, `unpaired_lyrics` dan `needs_review`. `height` di dalam slide menyatakan tinggi isi, bukan ukuran kanvas. Setiap fragmen memiliki `line_id`, `code`, `slots`, `x`, `width`, `baseline`, `height`, `lyrics`, `needs_review` dan `encoding_review` tingkat baris sumber.
- Semua koordinat slide dalam pt dari kiri atas, Y ke bawah. `slots[i].x` tetap piksel sumber atau null, **bukan** X slide. Posisi kiri slot = `row.x + i × slot_pt`. Setiap `lyrics[]` memiliki nama crop, `baseline` dan `runs[]` dengan `id`, `type`, `text`, `x`, `width` dan `digit_ids` untuk segmen huruf.
- `data/debug/parnumation/layout/<sampel>/slide_NN.png`: 1920 × 1080 piksel. `data/debug/parnumation/layout/metrics.json` melaporkan hitungan per gambar dan total. Toleransi koordinat desain 0,000001 pt untuk galat numerik. Pemeriksaan batas memakai kotak teks raster; belum menguji perbedaan shaping PowerPoint, kemiripan visual dengan sumber atau ketepatan OCR.

**Hasil regresi 8C.** Sembilan sampel menghasilkan 30 fragmen dari 17 baris sumber, tersebar pada 17 slide. Terdapat 323 slot simbol dan 295 slot kosong termasuk penyangga. Urutan 316 token terjaga, 185/185 jangkar sesuai proyeksi dan 209/209 relasi digit–segmen tetap sama. Tidak ada benturan kotak desain lirik atau tinta keluar slide pada pratinjau. Karena baris sumber tidak digabung, sampel 3 dan 9 menyisakan satu segmen pada slide terakhir. Ini konsekuensi pemenggalan, bukan kehilangan lirik.

## Step 8D — Validasi render

[Notebook](notebooks/08d_render_validation.ipynb) · [Modul](src/notation_detection/render_validation.py)

Bandingkan **PNG tersimpan** dengan tinta yang diharapkan dan crop gambar asli. Pemenggalan, jarak dan font berubah di 8C sehingga perbandingan piksel seluruh halaman tidak bermakna. Tahap ini tidak mengubah sumber maupun hasil 8C.

```mermaid
flowchart TD
    A[Gambar asli dan kotak 7C] --> B[Crop per ID dan Otsu lokal]
    C[Layout 8C dan font 8A] --> D[Rasterisasi lapisan terpisah]
    D --> E[Gabungkan tinta per simbol]
    E --> F[Deteksi benturan dan batas]
    G[PNG 8C] --> H[Bandingkan tinta dan proyeksi garis]
    E --> H
    H --> I[Normalisasi dan skor bentuk]
    B --> I
    F --> J[Overlay dan laporan per slide]
    H --> J
    I --> J
    J --> K[Audit ID lintas slide dan ringkasan]
```

| Metode | Implementasi | Alasan |
|---|---|---|
| Pencocokan ID lintas fragmen | `_symbols`, `missing_symbols`, `summarize` | Kunci gambar, `line_id`, ID simbol; tambahkan nama crop untuk token setiap bait. Hitung ID hilang dan duplikat setelah semua slide. Noise dan kandidat napas tidak termasuk target encoding. |
| Rasterisasi lapisan dengan FreeType | `_parts`, `_bands`, `_merge` | Pisahkan digit, titik oktaf dan tingkat beam dengan profil baris. Gabungkan potongan satu beam, lengkungan atau triol sebelum menguji benturan agar sambungan yang disengaja tidak dihitung ganda. |
| Peta kepemilikan piksel | `validate_slide` | Tinta dua ID pada piksel yang sama menandai `collision` pada keduanya. Kotak tinta kosong atau keluar slide menandai `clipped`. Ukuran PNG yang berbeda dari ukuran slide × dpi/72 menghentikan validasi. |
| Proyeksi biner dan selisih mask | `_measure` | Cari `missing_ink` dan hitung `gap_px` pada garis. Periksa setiap kolom beam dan lengkung, setiap baris birama, dan hanya kolom bertinta yang diharapkan pada triol karena pengapit sengaja terbuka di tengah. |
| Otsu lokal dan kemiripan bentuk toleran | `_source_crop`, `_trim`, `_similarity` | Pisahkan tinta pada `bbox_original`, pangkas tepi kosong, lalu bandingkan bentuk pada ukuran sama tanpa memaksakan jarak antarnot seperti sumber. |
| Inspeksi berpasangan | `comparison`, `validate_sample` | Urutkan temuan dahulu lalu skor menaik. Crop yang ditampilkan mempertahankan rasio, berbeda dari mask untuk skor. |

**Parameter.** Mask glyph memakai alpha ≥ 128. Piksel PNG dengan luminans < 144 dianggap tinta; di luar mask, hanya luminans < 96 dilaporkan sebagai `extra_ink_px` agar tepi antialias tidak mendominasi. Ambang Otsu sumber dibatasi 96–210 agar crop yang hampir seragam tetap dapat dinilai. Normalisasi mask ke 48 × 48 dengan nearest neighbor. Untuk sumber `A` dan tinta PNG di dalam mask referensi `B`, gunakan `(jumlah A di dilasi B + jumlah B di dilasi A) / (jumlah A + jumlah B)`. Dilasi 3 × 3 memberi toleransi satu piksel. Mask kosong mendapat 0. Skor < 0,75 menghasilkan `shape_difference`, bukan keputusan salah not.

**Keluaran** di `data/debug/parnumation/validation/`: `metrics.json` berisi `samples` dan `totals` (jumlah elemen, temuan, median per jenis). `<sampel>/report.json` menyimpan `summary`, `upstream_review`, `missing` dan `pages[].records[]`. `source_bbox` dan `render_bbox` adalah `[x,y,w,h]` dalam piksel gambar asli dan PNG slide masing-masing. `missing_px` menghitung tinta referensi yang tidak muncul; `gap_px` menghitung posisi proyeksi kosong, bukan panjang putus terbesar. `collisions` berisi pasangan baris dan ID. `slide_NN_overlay.png` dan `slide_NN_comparison.png` menggunakan hijau untuk elemen tanpa temuan, jingga untuk selisih bentuk saja, merah untuk masalah lain.

**Regresi sembilan sampel.** Pada 17 PNG, 760 elemen memiliki pasangan tanpa ID hilang atau ganda. Tidak ditemukan tinta hilang, tinta ekstra kuat, benturan, garis terputus atau elemen terpotong. Ada 29 peringatan bentuk: 11 lengkungan, 3 triol, 5 beam, 5 birama, 3 tanda hubung, 1 titik durasi dan 1 digit. Semua lengkungan dan triol berada di bawah ambang. Perubahan panjang pengapit dan profil kurva membuat skor jenis ini sensitif terhadap tata letak; periksa crop berpasangan, jangan menolak simbol otomatis. Untuk digit, periksa `sampel6/slide_02_comparison.png`, baris 2 `digit_013` (0,7219).

**Batas.** Perubahan jenis huruf, ketebalan, crop yang menyentuh tetangga dan simbol kecil bisa menurunkan skor. Normalisasi menghilangkan rasio aspek sehingga skor tinggi tidak membuktikan durasi atau lebar beam sudah benar. Uji proyeksi bukan uji konektivitas diagonal. Benturan diuji dari lapisan layout, bukan klasifikasi tinta asing. Acuan 7C bisa keliru; simbol yang luput sejak deteksi tidak dapat ditemukan lewat pencocokan ID. Ini bukan uji akurasi independen atau hasil PowerPoint.

## Step 9A — Ekspor PowerPoint

[Notebook](notebooks/09a_pptx_export.ipynb) · [Modul](src/notation_detection/pptx_export.py) · [Dependensi](requirements.txt)

```mermaid
flowchart TD
    L[8C. layout.json] --> N[Urutkan sampel dan halaman]
    N --> B[Buat kotak teks not dan lirik]
    M[8A. font_metrics.json] --> B
    B --> P[PPTX per sampel dan gabungan]
    P --> A[Baca ulang paket dan slide]
    L --> A
    A --> R[export_metrics.json]
    V[8D. Laporan visual jika tersedia] --> R
```

| Metode | Implementasi | Tujuan dan alasan |
|---|---|---|
| Pengurutan alami dan pemetaan halaman | `sample_order`, `export_pptx` | Urutkan bagian angka sebagai bilangan. Setiap halaman 8C menjadi satu slide kosong 16:9, tanpa menggabungkan baris atau mengubah spasi. |
| Kotak teks native DrawingML | `_boxes`, `_add_text`, `python-pptx` 1.0.2 | Satu run per fragmen not menjaga urutan prefiks, Unicode dan spasi. Satu kotak per token lirik menjaga posisi absolut tanpa bergantung pada spasi Arial. |
| Transformasi baseline ke bingkai | `_add_text`, `Pt` | Gunakan metrik vertikal 8A karena posisi PowerPoint merujuk sudut kiri atas bingkai. Hindari auto-fit, pembungkusan dan margin bawaan. |
| Audit round-trip OPC dan DrawingML | `audit_pptx`, `ZipFile.testzip`, `Presentation` | Buka ulang berkas aktual; periksa integritas ZIP, ketiadaan media dan font tersemat, jumlah slide, teks, jenis kotak, font, ukuran, batas dan posisi terhadap JSON 8C. |

**Geometri.** Semua ukuran layout dalam pt. `1 pt = 12.700 EMU`. Lebar bingkai = `width + 16 pt` agar Quick Look tidak memecah baris. Posisi X tetap mengikuti 8C. Margin dan jarak paragraf nol, rata kiri atas. Latar putih, teks RGB (23, 32, 42). Posisi dan dimensi bingkai diperiksa dengan toleransi satu EMU.

**Batas tinta 9A, 10C dan 10E.** `_vertical_metrics` membandingkan `bbox_units` semua glyph dalam kotak dengan ascent dan descent font 8A. Jika tinta melampaui metrik nominal, tambahkan selisihnya ditambah 2 pt, dibulatkan ke atas, pada sisi tersebut. Dengan `k = size_pt / units_per_em`, `offset = ascent × k + ekstra_atas`, `top = baseline − offset`, spasi baris eksak `offset × (ascent − descent) / ascent`. Tinggi kotak adalah maksimum spasi baris dan `offset − descent × k + ekstra_bawah`. Audit memeriksa batas tinta setiap karakter terhadap bingkai yang dibaca kembali. Ini berbeda dari pemeriksaan raster PDF, yang mungkin tetap menampilkan tinta di luar bingkai editor.

**Keluaran.** `data/output/<sampel>/<sampel>.pptx` dan `data/output/notation.pptx`. Nama slide memuat sampel dan nomor halaman lokal. Nama kotak memuat baris sumber `L`, urutan fragmen di slide `R`, lalu `Not` atau nomor bait `B` dan ID token. `data/debug/parnumation/pptx/export_metrics.json` menyimpan `samples` dan `combined`, jalur relatif serta `counts` untuk `slides`, `notation`, `lyrics`. `layout_review` dan `validation_8d` per sampel mempertahankan peringatan tanpa menghapus konten; `null` berarti laporan 8D tidak tersedia.

**Regresi.** Sembilan presentasi per sampel dan satu gabungan. Gabungan memuat 17 slide dengan 30 kotak not dan 316 kotak lirik, semuanya teks native. Pemeriksaan round-trip mencakup spasi akhir, karakter Unicode, perubahan isi run, dan penolakan dimensi atau metrik yang tidak sesuai.

**Batas.** Teks tetap dapat diedit, bukan raster. Sediakan kedua font di komputer tujuan karena tidak ada embedding. Perubahan teks di PowerPoint tidak menjalankan ulang pengaturan jarak 8C. Audit koordinat bingkai tidak membuktikan baseline tinta, kerning, substitusi font atau sambungan garis di renderer PowerPoint.

## Step 9B — Validasi visual PowerPoint

[Notebook](notebooks/09b_powerpoint_validation.ipynb) · [Modul](src/notation_detection/powerpoint_validation.py) · [Dependensi](requirements.txt)

```mermaid
flowchart TD
    A[9A. notation.pptx] --> B[Salinan sementara di macOS]
    B --> C[Microsoft PowerPoint ekspor PDF]
    D[PDF manual dari PowerPoint] --> E[Periksa jumlah dan ukuran halaman]
    C --> E
    F[9A. Urutan sampel dan halaman] --> E
    E --> G[Audit objek teks PDF]
    H[8C. layout.json] --> G
    E --> I[Rasterisasi PDFium 144 dpi]
    I --> J[Bandingkan tinta dan kontinuitas]
    K[8C. PNG acuan] --> J
    L[8D. Kotak per simbol] --> J
    G --> M[Temuan per halaman dan metrics.json]
    J --> M
```

**Masukan.** Urutan sampel mengikuti `export_metrics.json` 9A, bukan urutan leksikografis folder. Pasangkan setiap halaman dengan fragmen `layout.json` 8C, PNG 8C dan `report.json` 8D. Tidak ada penghitungan ulang layout. Jumlah halaman harus identik dan ukuran setiap halaman harus cocok dalam 0,1 pt. Ukuran raster harus sama persis.

| Metode | Implementasi | Tujuan dan alasan |
|---|---|---|
| Ekspor PDF native melalui AppleScript | `render_powerpoint`, `osascript` | PowerPoint membuka salinan bernama unik dan menyimpan sebagai PDF. Tutup berdasarkan nama salinan, bukan dokumen aktif. Jangan gunakan ulang hasil lama bila ekspor gagal. `POWERPOINT_PDF` memilih input manual secara eksplisit. |
| Pencocokan urutan objek | `_expected`, `check_objects`, `pypdfium2` | Bandingkan satu objek per fragmen not dan token lirik berdasarkan urutan gambar 9A. Tandai objek hilang, ekstra, teks berbeda atau substitusi font. Pergantian baris bisa mengubah jumlah objek atau posisi baseline. |
| Transformasi koordinat PDF | `check_objects` | Untuk matriks `(a,b,c,d,e,f)`, asal teks = `(e, tinggi_slide − f)` dalam pt. Ukuran efektif horizontal dan vertikal = ukuran font PDF dikali panjang vektor `(a,b)` dan `(c,d)`. Ambang selisih ukuran 0,1 pt, X dan baseline masing-masing 1 pt. |
| Perbandingan tinta dua arah | `inspect_page`, `compare_ink`, PDFium dan OpenCV | Render PDF dengan skala 2 piksel/pt. Bandingkan pada koordinat asli tanpa registrasi global agar pergeseran tidak disembunyikan. |
| Proyeksi koridor garis | `_gap` | Lebarkan wilayah tegak lurus arah garis, bukan memanjangkan garis. Cari kolom kosong pada beam, lengkungan dan pengapit atau baris kosong pada garis birama. |

**Font dan teks.** Nama PostScript yang diharapkan ialah `Parnumation3` dan `ArialMT` setelah menghapus prefiks subset PDF. PDFium dapat menggabungkan spasi berulang atau menambahkan spasi di akhir token. Bandingkan teks berdasarkan kelompok nonspasi. U+0002 pada posisi token `-` saja dicatat sebagai `pdf_hyphen`, karena ekstraksi tanda hubung di ujung baris dapat berbeda. Keutuhan Unicode dan jumlah spasi dalam berkas PowerPoint sendiri tetap diperiksa 9A. Posisi tinta tanda hubung tetap diperiksa 9B.

**Parameter raster.** Tinta = luminans < 144. Untuk mask acuan `A` dan hasil PowerPoint `B`, kehilangan = `A` di luar dilasi `B`, tambahan = `B` di luar dilasi `A`. Gunakan kernel persegi 5 × 5 (toleransi 2 piksel atau 1 pt). Tandai halaman bila lebih dari 1% tinta masing-masing sisi tidak cocok. Tandai wilayah simbol bila lebih dari 5% tinta acuan di kotak 8D hilang. Untuk garis, perluas koridor ±2 piksel, abaikan 2 piksel ujung, dan tandai `stroke_gap` jika ada posisi proyeksi acuan yang kosong pada render. Pada triol, pisahkan proyeksi pengapit kiri, angka dan pengapit kanan. Hitung bagian yang hilang seluruhnya atau lubang di antara piksel pertama dan terakhir tiap bagian. Pergeseran ujung pengapit di dekat angka tidak otomatis berarti garis putus; selisih tinta tetap dihitung.

**Keluaran.** `data/debug/parnumation/pptx/validation/` memuat `notation.pdf` untuk ekspor otomatis, `<sampel>/slide_NN.png`, `<sampel>/slide_NN_diff.png` dan `metrics.json`. Warna gelap menunjukkan kecocokan dalam toleransi, merah menunjukkan kehilangan, biru menunjukkan tambahan. `summary` mencatat renderer, jumlah slide, objek per peran, deviasi maksimum, jumlah simbol, piksel dan halaman perlu review. `pages[]` memiliki `page` global, `sample`, `slide` lokal, `objects`, `ink.symbols` dan `reasons`. Setiap objek mencatat selisih bertanda `dx_pt` dan `dy_pt`; setiap simbol mencatat `line_id`, `id`, `loss` dan `gap_px`.

**Regresi PowerPoint 16.87 di macOS.** Sebanyak 17 halaman, 30 objek not dan 316 objek lirik cocok dalam batas font, ukuran dan posisi. Deviasi maksimum X < 0,001 pt dan baseline 0,40 pt. Enam tanda hubung diekstrak sebagai U+0002. Dari 760 wilayah, 20 ditandai `ink_loss` pada 12 halaman (8 segmen lirik, 6 digit, 6 birama). Pada halaman 2 dan 14, kehilangan juga melebihi 1% tinta halaman. Buka `slide_NN_review.png` untuk crop berpasangan dari `review_sheet`. Inspeksi memperlihatkan perbedaan jarak huruf dan letak goresan, bukan karakter hilang. Tidak ditemukan garis putus. Peringatan disimpan agar bisa ditinjau kembali.

**Batas.** Ini validasi PDF dari presentasi gabungan, bukan tangkapan layar mode presentasi atau pengujian semua versi PowerPoint. Jika aplikasi memecah satu run menjadi beberapa objek PDF, periksa halaman terkait secara visual karena pasangan berikutnya dapat bergeser. Orientasi dan susunan kotak mengikuti eksportir 9A. Toleransi raster mengizinkan perbedaan antialias; kotak simbol bisa mencakup tinta tetangga. Pemeriksaan ini tidak menghapus temuan 8D terhadap gambar sumber.

## Step 10A — Ekstraksi gaya template

[Notebook](notebooks/10a_template_analysis.ipynb) · [Modul](src/notation_detection/template_style.py) · [Profil](assets/templates/mazmur.json)

Masukan: `Mzm BPI 3 Januari 2027.pptx`, slide 2 dalam urutan presentasi. Nomor slide mulai 1. Tahap ini memakai `python-pptx`, `pypdfium2` dan Pillow. Tidak ada OCR. Teks acuan hanya dipakai untuk pencocokan dan statistik spasi, bukan disalin ke profil.

```mermaid
flowchart TD
    A[Presentasi acuan] --> B[Slide dan placeholder isi]
    B --> C[Resolusi layout, master dan tema]
    C --> D[Gaya, margin dan urutan paragraf]
    A --> E[Ekspor salinan melalui PowerPoint]
    E --> F[Halaman PDF terpilih]
    M[PDF acuan manual] --> F
    F --> G[Kelompokkan objek menurut baseline]
    D --> H[Cocokkan isi, dimensi dan warna]
    G --> H
    H --> I[Profil JSON]
    H --> J[Pratinjau dan pengukuran]
```

| Metode | Implementasi | Alasan |
|---|---|---|
| Resolusi properti DrawingML | `read_style`, `_first`, `_frame`, `_paragraph`, `_spacing`, `_style` | Baca format run dan paragraf, lalu properti daftar menurut level, placeholder layout dengan indeks sama, master berdasarkan jenis, `bodyStyle` dan default presentasi. Jangan anggap properti yang tidak ada pada slide bernilai nol. |
| Resolusi warna tema | `_color` | Telusuri latar slide → layout → master. Ikuti pemetaan warna dan `clrScheme` tema untuk warna skema; warna RGB langsung tidak memerlukan tema. |
| Klasifikasi struktural | `read_style` | Simpan paragraf kosong sebagai `blank`. Klasifikasikan paragraf berisi secara bergantian sebagai `notation` dan `lyrics`; pastikan pasangan lengkap dan gaya konsisten per peran. |
| Pengukuran baseline PDF | `render_powerpoint` dari 9B, `measure_rows` | AutoFit dan paragraf kosong memengaruhi tinggi efektif. Ekspor salinan sementara atau gunakan `TEMPLATE_PDF`. Gabungkan objek berurutan pada baseline yang sama agar beberapa run lirik menjadi satu baris. |
| Pemeriksaan silang | `measure_rows` dan notebook | Ukuran halaman harus sesuai dalam 0,1 pt. Cocokkan isi per baris tanpa whitespace karena PDFium dapat mengubah spasi. Periksa warna dominan dan keberadaan warna teks pada raster RGB 144 dpi. |

**Satuan dan kontrak.** Bagi EMU dengan 12.700 untuk memperoleh pt, ukuran huruf dan jarak `spcPts` dengan 100, serta persentase DrawingML dengan 1.000. Untuk matriks teks PDF `(a,b,c,d,e,f)`, gunakan `min(e)` sebagai X baris dan `tinggi_slide − f` sebagai baseline dari atas, dibulatkan ke 0,01 pt. Ukuran vertikal teks horizontal = ukuran font PDF × `d`.

`assets/templates/mazmur.json` memisahkan `slide`, `frame`, `paragraph`, `styles`, `sequence`, `observed` dan `rows`. `rows[]` menyimpan `notation` dan `lyrics` dengan `x_pt`, `baseline_pt`, `postscript` dan `size_pt` aktual. `observed.notation_space_counts` menghitung panjang rangkaian spasi internal pada kode not, bukan lebar visual antarnada. `data/debug/templates/mazmur/measurements.json` mencatat nama sumber, nomor slide, renderer dan selisih baseline. `reference.png` hanya menampilkan slide terpilih.

**Hasil slide 2.** Kanvas 960 × 540 pt, latar `#000000` dari `dk1` master, teks `#FFC000` dari run, Parnumation 3 dan Arial reguler 48 pt. Satu placeholder isi memenuhi slide, rata kiri atas, tanpa bullet. Margin kiri/kanan sekitar 7,2 pt, atas/bawah 3,6 pt. Margin paragraf kiri 12,15 pt dan indentasi baris pertama 0 pt. Jarak sebelum paragraf 3,6 pt, sesudah 0 pt. Spasi baris dasar 100%, `normAutofit` dengan pengurangan spasi 10%. Ketiga pasangan diawali paragraf kosong.

| Pasangan | X kedua baris (pt) | Baseline not (pt) | Baseline lirik (pt) |
|---|---:|---:|---:|
| 1 | 19,35 | 102,48 | 160,56 |
| 2 | 19,35 | 269,52 | 327,60 |
| 3 | 19,35 | 437,52 | 495,60 |

Jarak not–lirik 58,08 pt. Langkah antarbaris not 167,04 dan 168,00 pt; jangan membulatkan seluruh template menjadi satu langkah tetap.

**Batas.** Ditujukan untuk satu placeholder body berisi pasangan horizontal dengan gaya seragam, warna solid tanpa transformasi, tanpa field atau pemisah baris manual. Bukan pengurai seluruh jenis template PowerPoint. Tiga pasangan dan karakter terakhir `(` adalah observasi slide ini, bukan aturan universal. Profil tidak mengubah encoder maupun slide yang sudah dihasilkan.

## Step 10B — Tata letak Mazmur

[Notebook](notebooks/10b_template_layout.ipynb) · [Modul](src/notation_detection/template_layout.py) · [Algoritma bersama 8C](src/notation_detection/layout.py)

```mermaid
flowchart TD
    A[7C. Relasi dan grup] --> S[Urutkan event lintas baris sumber]
    B[8B. Slot kompak] --> S
    C[8A. Lebar glyph] --> G[Hitung slot dan jangkar lirik]
    S --> G
    T[10A. Profil Mazmur] --> G
    G --> E[Enkode ulang beam dan kurva]
    E --> D[Pilih pemenggalan aman dengan DAG]
    T --> P[Pasangkan baseline per halaman]
    D --> P
    P --> V[Audit identitas, posisi dan tinta]
    V --> L[Layout JSON dan metrik]
    V --> R[Pratinjau PNG]
```

| Metode | Implementasi dan parameter |
|---|---|
| Penataan ulang lintas baris | `_sections`, `_line_parts`, `_reflow`: gabungkan baris dalam satu sampel sampai garis akhir atau jumlah bait berubah. Geser indeks event ke koordinat gabungan. Pertahankan `source_line` karena ID dimulai ulang per baris. |
| Kendala jarak horizontal | `layout_template` membaca jumlah spasi minimum yang teramati di profil (Mazmur: satu). `_spacing` menambah slot utuh berdasarkan lebar Arial, tanda baca dan jarak antarsuku kata. Slot penyangga beam tunggal dihitung sekali. `_anchor` memindahkan posisi relatif suku kata dalam rentang not ke posisi baru. |
| Enkode ulang | `encode_line` mengisi ulang prefiks beam, kurva dan triol tiap baris sumber. Buang spasi pemisah di akhir fragmen, pertahankan slot penyangga. Pemetaan akhir `+` ke `(` hanya untuk profil dengan tanda tersebut. |
| Pemrograman dinamis pada DAG | `_breaks` melindungi titik durasi, beam, kurva, triol, garis birama dan rentang suku kata. `_wrap` meminimalkan berurutan jumlah baris, potongan setelah tanda hubung, potongan bukan sesudah birama, lalu jumlah kuadrat sisa lebar. Batas kanan adalah minimum tepi dalam frame dan lebar slide dikurangi cadangan kotak 9A sebesar 16 pt. Grup terlalu lebar menghasilkan galat, bukan pengecilan font. |
| Penempatan dari kiri | `_wrap` menggeser suku kata yang melewati batas kiri atau bertabrakan ke kanan. `_place_words` menempatkan tanda hubung di sela suku kata. `anchor_shift_pt` menyimpan pergeseran dari jangkar awal. Mode lama 8C tetap terpusat. |
| Paginasi | `layout_template` mengisi `rows` profil sesuai urutan, maksimal tiga pasangan per slide Mazmur. Bait tambahan memperoleh pasangan sendiri dengan not diulang. Halaman berikutnya kembali ke baseline pertama. Halaman terakhir tidak dipusatkan ulang. |
| Audit geometris dan raster | `audit` mencocokkan urutan event, grup, token, ID digit, posisi dan jangkar. `preview` merender FreeType pada 144 dpi, lalu mencari irisan mask antarlapisan dengan minimum per piksel. Irisan ditandai `ink_overlap_px` dan `needs_review`. Ini bukan pemeriksaan antarglyph dalam satu lapisan. |

**Keluaran.** `data/output/templates/mazmur/<sampel>/layout.json` berisi `background`, `styles` dan `slides[].rows[]`. Gunakan pasangan `(source_line, id)` pada `slots` dan `lyrics[].runs`, serta `verse` untuk membedakan bait. `source_lines` menyimpan urutan baris sumber yang terlihat. Peringatan encoder berlaku per baris asal. Pratinjau `slide_NN.png` berada di `data/debug/templates/mazmur/layout/<sampel>/`. `metrics.json` di direktori induknya menghitung `shifted` per suku kata dan `overlaps` per baris yang perlu ditinjau.

**Hasil sembilan sampel.** Dari 17 baris sumber diperoleh 30 pasangan pada 13 slide. Audit mempertahankan 323 event, 316 token, 185 suku kata dan 209 relasi not–lirik. Sebanyak 42 suku kata bergeser dari jangkar awal untuk memenuhi batas kiri dan jarak minimum. Tidak ditemukan irisan tinta antarlapisan pada pratinjau. Status review OCR dan encoding tetap berlaku.

**Batas.** Profil rata kiri atas dengan X bersama, font reguler sesuai metrik 8A. Batas baris dan jumlah spasi mengikuti isi hasil deteksi, bukan salinan harfiah slide 2. Pratinjau ini belum mengukur hasil PowerPoint. Tahap 10C mengekspor layout bertema; 10D memvalidasi render.

## Step 10C — Ekspor PowerPoint Mazmur

[Notebook](notebooks/10c_template_pptx.ipynb) · [Eksportir](src/notation_detection/pptx_export.py) · [Audit bersama 9A](src/notation_detection/pptx_audit.py)

```mermaid
flowchart TD
    A[10A. Profil] --> C[Cocokkan gaya dan baseline]
    B[10B. Layout per sampel] --> C
    C --> D[Urutkan sampel dan halaman]
    F[8A. Metrik font] --> E[Konversi baseline ke posisi kotak]
    D --> E
    E --> G[Terapkan latar dan warna teks]
    G --> H[PPTX per sampel]
    G --> I[PPTX gabungan]
    H --> J[Buka ulang dan audit]
    I --> J
    J --> K[export_metrics.json]
```

| Metode | Implementasi dan parameter |
|---|---|
| Pencocokan profil | `check_profile` memeriksa ukuran slide, latar, gaya kedua peran, kapasitas baris, X not dan baseline setiap pasangan sebelum menulis. `sample_order` mengurutkan angka secara numerik. Tidak ada pemenggalan ulang. |
| Identitas objek | `_boxes` menghasilkan satu kotak per fragmen not dan satu per token lirik. Nama not mencakup `source_lines` dan nomor baris keluaran; nama lirik memakai `source_line`, nomor baris, bait dan ID lokal. Dua baris sumber dapat memakai ID yang sama. |
| Penempatan absolut DrawingML | `_add_text` memakai batas tinta dan spasi eksak 9A. Lebar kotak ditambah 16 pt di kanan. Margin nol, rata kiri atas, tanpa wrap dan AutoFit. Pertahankan Unicode, prefiks beam, spasi dan garis akhir 10B. |
| Warna eksplisit | `export_pptx` memakai latar solid `#000000` dan `#FFC000` pada paragraf serta run sesuai profil Mazmur. Parnumation 3 dan Arial reguler 48 pt. Layout 8C tetap memakai putih dan `#17202A`. |
| Audit round-trip | `audit_pptx` memeriksa CRC ZIP, ketiadaan media dan font tertanam, jumlah dan urutan slide serta objek, nama unik, isi teks persis, warna, font, batas slide dan koordinat dengan toleransi 1 EMU. |

**Keluaran.** Di `data/output/templates/mazmur/`, `notation.pptx` menggabungkan semua sampel dan `<sampel>/<sampel>.pptx` memuat satu sampel. `data/debug/templates/mazmur/pptx/export_metrics.json` merekam urutan sampel, jumlah slide dan kotak per peran, status review layout serta nomor halaman lokal dengan irisan tinta 10B.

**Batas.** Presentasi baru meniru gaya visual, bukan menyalin master atau satu placeholder teks acuan. Mengedit satu token tidak mengalirkan ulang token lain. Audit berkas tidak mendeteksi substitusi font pada perangkat presentasi. Lanjutkan ke 10D untuk memeriksa render.

## Step 10D — Validasi visual Mazmur

[Notebook](notebooks/10d_template_validation.ipynb) · [Validasi template](src/notation_detection/template_validation.py) · [Metode bersama 9B](src/notation_detection/powerpoint_validation.py)

```mermaid
flowchart TD
    A[10C. PPTX gabungan] --> B[Ekspor PDF dengan PowerPoint]
    B --> C[Objek teks dan raster 144 dpi]
    P[10A. Profil slide 2] --> D[Audit font, RGB dan baseline]
    C --> D
    L[10B. Layout dan PNG] --> D
    L --> E[Rekonstruksi wilayah glyph]
    S[7C. Simbol dan ID lokal] --> E
    E --> F[Selisih mask dan proyeksi garis]
    C --> F
    D --> G[Metrik per halaman]
    F --> G
    F --> H[Render, diff dan crop temuan]
```

**Masukan.** Urutan mengikuti `export_metrics.json` 10C. `render_powerpoint` mengekspor salinan sementara, atau `MAZMUR_PDF` menunjuk PDF manual. Jumlah halaman harus sama dan ukuran halaman harus cocok dengan 10A dalam 0,1 pt. Gambar slide 2 tidak dikurangi langsung dari render: isi dan pemenggalan lagu bisa berbeda.

| Metode | Implementasi dan keputusan |
|---|---|
| Pencocokan objek PDF | `check_objects` memasangkan objek berdasarkan urutan gambar 10C. Bandingkan nama PostScript tanpa prefiks subset, ukuran efektif kedua sumbu (±0,1 pt), teks dan posisi terhadap 10B (±1 pt). Perlakuan whitespace dan U+0002 mengikuti 9B. |
| Pemeriksaan profil independen | `_template_positions` membandingkan X not dan baseline aktual semua objek dengan pasangan 10A, bukan hanya selisih relatif ke 10B. Lirik boleh mulai lebih kanan, misalnya sesudah tanda istirahat. `FPDFPageObj_GetFillColor` memeriksa RGB dan opasitas tiap objek; warna dominan PNG dan PDF harus sesuai latar profil. |
| Lokalisasi simbol | `symbol_regions` memisahkan fragmen menurut `source_line`, menggeser X sebesar jumlah slot sebelumnya × lebar slot, lalu menjalankan `_parts` dan `_merge` dari 8D. Gunakan `crop` dan ID lokal untuk lirik. Koordinat 8C tidak digunakan kembali. |
| Binarisasi dan dilasi simetris | `inspect_template` memakai ambang tengah luminans latar dan warna teks tergelap. Tinta emas lebih terang dari latar hitam, kebalikan 9B. `compare_ink` memakai kernel 5 × 5 pada 144 dpi tanpa registrasi ulang. Tandai tinta hilang >1% dari tinta 10B atau tambahan >1% dari tinta PDF; kehilangan lokal >5% menghasilkan `ink_loss`. |
| Proyeksi garis | `_gap` memeriksa beam, kurva, garis birama dan triol tanpa dilasi sepanjang arah garis. Celah baru ditandai `stroke_gap`. `review_sheet` menyandingkan crop 10B dan PowerPoint untuk pemeriksaan manual. |

**Keluaran.** `data/debug/templates/mazmur/pptx/validation/` berisi PDF otomatis `notation.pdf`, `metrics.json` dan subfolder per sampel dengan `slide_NN.png`, `slide_NN_diff.png` serta `slide_NN_review.png` jika ada temuan simbol. Merah = hilang; biru = tambahan. `page` adalah nomor global, `slide` nomor lokal, mulai 1. `summary.layout_review_samples` terpisah dari `review_pages` karena validasi render tidak mengoreksi OCR.

**Hasil sembilan sampel — PowerPoint 16.87.** Pada 13 slide, 30 objek not dan 316 objek lirik cocok dengan pemeriksaan teks, font, ukuran, warna dan posisi. Deviasi maksimum baseline 0,48 pt. Tiga tanda hubung dibaca sebagai U+0002. Audit 760 wilayah simbol menandai 24 `ink_loss` dan tiga `stroke_gap` pada kurva halaman 5, 8 dan 12 (2, 2 dan 1 piksel). Dari 875.828 piksel tinta acuan, 6.035 berada di luar toleransi; 5.563 dari 874.464 piksel tinta PDF merupakan tambahan. Halaman 5, 8, 10 dan 12 melampaui kedua ambang global. Total 12 halaman perlu diperiksa, hanya halaman 4 tanpa temuan render. `ink_loss` mengukur perbedaan piksel, bukan jumlah karakter hilang.

**Batas.** Untuk profil tinta terang pada latar gelap. Kotak simbol mungkin mencakup tinta tetangga. PDF yang memecah run menjadi beberapa objek bisa menggeser pasangan berikutnya. Hasil hanya berlaku untuk renderer yang tercatat, bukan seluruh perangkat atau mode presentasi.

## Step 10E — Koreksi tipografi PowerPoint

[Notebook](notebooks/10e_powerpoint_typography.ipynb) · [Kalibrasi](src/notation_detection/powerpoint_typography.py) · [Eksportir](src/notation_detection/pptx_export.py)

```mermaid
flowchart TD
    A[10D. PDF asli PowerPoint] --> B[Median jarak asal glyph not]
    C[8A. Advance dan batas glyph] --> D[Hitung tracking dan koreksi kurva]
    B --> D
    L[10B. Baris dan token] --> D
    D --> E[Ekspor PPTX baru dan audit run]
    E --> F[Render PowerPoint]
    G[10D. Wilayah simbol dan metrik awal] --> H[Bandingkan dengan PNG 10B]
    F --> H
    H --> I[Laporan sebelum dan sesudah]
```

**Diagnosis.** Posisi awal kotak teks sudah benar, tetapi langkah antar-glyph berbeda. Di PowerPoint 16.87, 28,752 pt per slot dibandingkan 28,8046875 pt dari 8A menghasilkan pergeseran sekitar 1,63 pt setelah 31 langkah. Kerning Arial merapatkan `Tu` dan `Ya` dibandingkan penjumlahan advance 10B. Pada tiga kurva panjang, ujung `z` tidak mencapai awal `x`.

| Metode | Implementasi dan parameter |
|---|---|
| Estimasi median | `measure_advance` memakai `FPDFText_GetCharOrigin` pada baseline Parnumation 3 di PDF 10D. Ambil median selisih X berurutan satu baris antara 0,5 dan 1,5 kali lebar slot desain untuk menyingkirkan prefiks lebar nol dan lompatan akibat spasi yang digabungkan. |
| Tracking per fragmen | `tracking_runs` menghitung `spc = round(100 × (advance_desain − advance_PDF) × (jumlah_slot − 1) / max(1, jumlah_karakter − 1))`. Satuan `spc` = 0,01 pt. Prefiks ikut menerima tracking meski tidak menambah slot. |
| Kompensasi sambungan | Untuk kurva panjang, hitung kekurangan lebar `advance + xmin(x) − xmax(z)` = 1229 − 2 − 1200 = 27 unit font. Pada 48 pt koreksi 0,63 pt. Kurangi jarak sesudah karakter dasar di slot `z`, kembalikan sebelum slot `c`. Bagian tengah bergeser ke kiri tanpa menggeser not sesudahnya. |
| Kerning lirik | `_calibrate` menetapkan `kern=400000` (ambang 4.000 pt) agar Arial 48 pt memakai advance tanpa kerning seperti 10B. Tidak ada perubahan ukuran huruf atau isi token. |
| Audit multi-run | `audit_pptx` memeriksa teks gabungan, setiap run, `spc` dan `kern`. `_text_groups` menggabungkan bagian PDF not berurutan dengan font sama dan selisih baseline ≤0,01 pt, bukan token lirik. Untuk grup terpecah, bandingkan karakter nonspasi karena run khusus spasi bisa absen dari PDF. Spasi tetap diperiksa persis dalam PPTX. |
| Perbandingan berpasangan | `inspect_template` memeriksa semua halaman terhadap PNG 10B memakai wilayah simbol, skala 144 dpi dan toleransi 10D yang sama. Tidak ada pergeseran gambar untuk menutupi selisih. Panel kurva menyandingkan 10B, 10D dan 10E secara vertikal. |

**Keluaran.** `data/output/templates/mazmur/calibrated/` berisi PPTX gabungan dan per sampel. `data/debug/templates/mazmur/pptx/calibrated/metrics.json` memuat `before` dari 10D, `summary` hasil koreksi dan `pages` beserta bukti tiap simbol. PDF otomatis dan gambar audit berada di folder laporan tersebut.

**Hasil PowerPoint 16.87.** Sembilan sampel, 13 slide, 346 kotak teks dan 760 wilayah simbol. Dengan toleransi yang sama, halaman review turun dari 12 menjadi 0, `ink_loss` dari 24 menjadi 0, `stroke_gap` dari 3 menjadi 0. Piksel hilang di luar toleransi turun dari 6.035 menjadi 0 dan piksel tambahan dari 5.563 menjadi 0. Deviasi maksimum baseline tetap 0,48 pt. Kurva yang diperiksa ulang berada pada halaman gabungan 5, 8 dan 12.

**Batas.** Kalibrasi ini khusus renderer dan font yang diukur. Selisih dalam toleransi tidak berarti raster identik, atau hasil OCR dan relasi not–lirik sudah benar.

## Step 11A — Pipeline Python untuk satu gambar

[API](src/notation_detection/pipeline.py) · [Pemakaian](README.md#konversi-satu-gambar-11a)

```mermaid
flowchart TD
    A[Gambar] --> B{SHA-256 terdaftar?}
    D[Bank digit dari 5A] --> B
    B -->|Ya| E[Ambil crop acuan dan kecualikan sumber]
    B -->|Tidak| F[Crop nol dan pakai semua referensi]
    E --> G[1–4. Mask, baris, garis dan titik]
    F --> G
    G --> H[5A–5B. Digit dan lirik]
    M[PaddleOCR bersama] --> H
    M --> T[7B. Triplet]
    H --> I[6. Alignment monoton]
    H --> J[7A. Kurva]
    H --> T
    I --> K[7C. Partitur dan status review]
    J --> K
    T --> K
    K --> L{Semua digit terbaca?}
    L -->|Tidak| R[Periksa digit sebelum encoding]
    L -->|Ya| N[8B dan 10B. Kode dan tata letak]
    P[Metrik 8A dan profil 10A] --> N
    N --> Q[Ekspor dan audit struktur PPTX]
    C[Kalibrasi 10E] --> Q
```

### Metode dan kontrak

1. **Pisahkan pembangunan bank dari inferensi.** [05A](notebooks/05a_digit_recognition.ipynb) membangun vektor korelasi 48 × 48, label, identitas kandidat, hash berkas dan crop. [Modul digit](src/notation_detection/digits.py) memuat NPZ tanpa pickle. Pencocokan SHA-256 memakai byte berkas, bukan nama. Mengganti nama tidak mengubah hasil. Menyimpan ulang gambar dapat mengubah hash; gambar itu dianggap baru, bukan uji independen bila pikselnya sama.
2. **Konfigurasi dan isolasi.** `PreprocessConfig` eksplisit menggantikan default, termasuk crop. [Preprocessing](src/notation_detection/preprocessing.py), [segmentasi](src/notation_detection/segmentation.py), [garis](src/notation_detection/lines.py) dan [titik](src/notation_detection/dots.py) memakai direktori sementara per panggilan. Mask dan JSON perantara dihapus saat keluar, termasuk bila gagal. Notebook memakai modul yang sama di `data/` dan menambahkan visualisasi.
3. **Pemuatan model sesuai kebutuhan.** [get_model](src/notation_detection/ocr.py) menyimpan satu recognizer `en_PP-OCRv5_mobile_rec` per proses untuk pemakaian berurutan di 5A, [5B](src/notation_detection/lyrics.py) dan [7B](src/notation_detection/triplets.py). Profil notebook memakai `TextRecognition` dengan dua thread CPU, [produksi](#step-12a--profil-produksi-hemat-memori) memakai Paddle Inference satu thread. MKL-DNN nonaktif. Tidak ada deteksi ulang halaman, pembacaan anotasi, atau perhitungan skor evaluasi di API.
4. **Pertahankan koordinat.** [6](src/notation_detection/lyric_alignment.py) memakai posisi karakter dan solver monoton. [7A](src/notation_detection/curves.py) dan 7B menambahkan bukti visual; [7C](src/notation_detection/refinement.py) menyatukan hasilnya di `result.notation`. Periksa `needs_review`, `unpaired_lyrics` dan digit dengan `value=None`. `process()` tidak memaksa digit tak dikenal menjadi nada atau istirahat.
5. **Ekspor terpisah.** `result.encode()` menyusun kode ringkas, `result.layout()` menghitung ulang tata letak Mazmur dari partitur saat ini. `result.export_pptx(path)` menjalankan keduanya, menerapkan tracking 10E dan membaca ulang PPTX untuk audit struktur. Digit kosong menghentikan encoding. Metrik [font lokal](src/notation_detection/fonts.py) harus cocok dengan kalibrasi. Audit struktur tidak menggantikan inspeksi overlap raster 10B atau render PowerPoint 10D–10E.

**Regresi.** Bandingkan partitur 7C, kode 8B, tata letak 10B dan XML slide 10E per sampel. Uji juga nama berkas berbeda, sumber tanpa entri bank dan input kosong. Kecocokan dengan keluaran lama menguji refaktor, bukan akurasi pada partitur baru.

## Step 11B — Konversi mandiri per pekerjaan

[CLI](src/notation_detection/__main__.py) · [Pipeline](src/notation_detection/pipeline.py) · [Status](src/notation_detection/jobs.py) · [Cara menjalankan](README.md#konversi-dari-terminal-11b)

```mermaid
flowchart TD
    A[Input dan ID pekerjaan] --> B[Preprocessing]
    B --> C[Segmentasi dan deteksi]
    C --> D[OCR digit dan lirik]
    D --> E[Alignment]
    E --> F[Interpretasi simbol dan partitur]
    F --> G[Encoding JSON dan TXT]
    G --> H[Layout Mazmur]
    H --> I[PPTX sementara dan audit]
    I --> J[Publikasi PPTX dan status completed]
    K[Error pada tahap aktif] --> L[Status failed dan hasil parsial]
    J --> M{Masih ada gambar?}
    L --> M
    M -->|Ya| A
    M -->|Tidak| N[Kode keluar CLI]
```

### Metode dan kontrak

1. **Isolasi pekerjaan.** `convert()` membuat `data/jobs/<uuid>/` dan menyalin gambar ke `input/`. Pipeline memakai tahap yang sama dengan `process()` 11A, tetapi mempertahankan `processed/`, `segmented/`, `detected/`, `recognized/`, `aligned/` dan `interpreted/` di folder pekerjaan. Tidak ada pencarian hasil dari pekerjaan sebelumnya.
2. **Progres berbasis tahap.** Saat mulai setiap tahap, simpan `state=running`, `stage`, waktu UTC dan `percent` berupa pembulatan ke bawah dari `100 × jumlah tahap selesai / 9`. Ini bukan estimasi durasi. Tulis ke berkas sementara lalu ganti `status.json` secara atomik sebelum mengirim salinan status ke `on_progress`.
3. **Ekspor sekali jalan.** Simpan kode 8B ke `output/parnumation.json` dan `.txt`. Teruskan hasil encoding itu ke 10B, simpan `output/layout.json` dengan kalibrasi 10E, lalu ekspor dari layout yang sama. Pindahkan PPTX ke `output/notation.pptx` setelah audit struktur berhasil. Baru saat itu status menjadi `completed` dengan 100%. `needs_review=true` tetap meminta tinjauan musikal meskipun ekspor berhasil.
4. **Kegagalan.** Exception saat konversi menyisakan tahap terakhir, `state=failed`, jenis dan pesan error serta hasil tahap sebelumnya. Python meneruskan exception; CLI memproses gambar berikutnya dengan model yang sama. Setiap percobaan ulang mendapat ID baru. Ini proses lokal sinkron, bukan antrean latar belakang. Jika proses dihentikan paksa, status terakhir bisa tetap `running`.

## Step 11C — Aplikasi Flask lokal

[Server](run.py) · [Factory](app/__init__.py) · [Endpoint](app/routes.py) · [Halaman](app/templates/index.html) · [Interaksi](app/static/app.js)

```mermaid
flowchart TD
    A[Pilih atau seret gambar] --> B[Pratinjau dan pengaturan crop]
    B --> C{Validasi seluruh unggahan}
    C -->|Tidak valid| D[Pesan kesalahan tanpa antrean]
    D --> B
    C -->|Valid| E[Salin input dan buat satu UUID per gambar]
    E --> F[HTTP 202 dan status queued]
    E --> G[Worker tunggal menjalankan 11B]
    G --> H[Status JSON atomik]
    F --> I[Browser meminta status aktif]
    H --> I
    I --> J{Status}
    J -->|queued atau running| I
    J -->|failed| K[Tampilkan tahap dan alasan]
    J -->|completed| L[Unduh PPTX per gambar]
```

### Metode dan kontrak

1. **Validasi berlapis.** Browser menampilkan pratinjau lokal dengan object URL. `POST /api/jobs` menerima field multipart `images` berulang dan `crop_top` opsional. Flask membatasi ukuran permintaan, lalu memeriksa jumlah, nama berkas, ukuran aktual dan crop. Pillow mendekode isi sesuai ekstensi PNG atau JPEG, menolak animasi dan membatasi jumlah piksel. Seluruh kelompok harus lolos sebelum satu pun masuk antrean.
2. **Pemrosesan latar belakang.** [Pengelola unggahan](app/uploads.py) membuat satu direktori sementara per unggahan, terpisah dari `data/jobs/` milik CLI. `ThreadPoolExecutor(max_workers=1)` menjalankan `run_job()` bergantian dengan satu pipeline dan model OCR bersama. HTTP 202 menandakan penerimaan, bukan keberhasilan konversi. Kegagalan satu gambar tidak menghentikan antrean.
3. **Status tanpa riwayat.** `GET /api/jobs` tanpa ID selalu mengembalikan daftar kosong. Browser meminta status dengan parameter `id` berulang setiap detik selama proses, lalu tiap menit untuk mempertahankan unggahan aktif. Saat membuka editor, hanya ID unggahan aktif yang dititipkan di `sessionStorage` tab itu dan diambil kembali saat kembali ke hasil. Respons pekerjaan memakai `Cache-Control: no-store`.
4. **Publikasi hasil.** `GET /api/jobs/<id>/pptx` hanya melayani ID valid yang berstatus `completed`. Status `needs_review` ditampilkan terpisah dari kegagalan teknis. Pratinjau unggahan bukan pratinjau slide atau editor not.
5. **Pembersihan.** Tombol **Hapus hasil**, unggahan baru yang diterima, atau meninggalkan konverter selain untuk mengedit mengirim `POST /api/jobs/<id>/discard` untuk seluruh kelompok. ID langsung tidak dapat diakses. Direktori dibersihkan setelah pekerja dan permintaan yang masih memakainya selesai. Jika tab editor ditutup atau pemberitahuan gagal, batas 30 menit tanpa kontak mengakhiri unggahan. Jalankan satu proses lokal tanpa reloader. Setelah restart, tidak ada hasil yang dapat dipulihkan melalui web.

## Step 11C.1 — Pemisahan digit berdempetan

[Segmentasi 4](src/notation_detection/dots.py) · [OCR 5A](src/notation_detection/digits.py) · [Sampel 10](data/sample/sampel10.png) · [Regresi](tests/test_touching_digits.py)

Perubahan ini berlaku di tahap 4 dan 5A untuk notebook, Python, CLI dan Flask, bukan pemrosesan tambahan setelah ekspor. Statistik sembilan sampel sebelumnya tetap merupakan acuan historis.

```mermaid
flowchart TD
    A[Komponen zona digit] --> B{Lebar lebih dari 0,95 H?}
    B -->|Tidak| C[Kandidat tunggal]
    B -->|Ya| D{Dua varian OCR sepakat pada deret angka?}
    D -->|Tidak| R[Pertahankan kelompok untuk ditinjau]
    D -->|Ya| E[Proyeksi vertikal dan biaya potong]
    E --> F{Semua batas dan ukuran valid?}
    F -->|Tidak| R
    F -->|Ya| G[Kotak terpisah dan metadata split]
    G --> H[Hitung koordinat, beam dan titik]
    C --> H
    H --> I[OCR individual dan template matching]
    I --> J{Keputusan hybrid dan bukti pemisahan cocok?}
    J -->|Ya| K[Alignment dan encoding]
    J -->|Tidak| L[Tahan digit tanpa menebak nada]
    R --> L
```

1. **OCR-guided segmentation.** `H` adalah median tinggi digit. Hanya komponen selebar `W > 0,95H` yang memanggil `en_PP-OCRv5_mobile_rec` lebih awal, menggunakan model bersama. Dari grayscale, biner dan normalisasi 48 × 48, minimal dua bacaan dengan confidence ≥ 0,80 harus menyetujui deret identik berisi minimal dua digit `0–7`. Panjang deret menentukan jumlah potongan `n`.
2. **Vertical projection profile.** Hitung tinggi tinta per kolom pada label komponen saja. Lebar rata-rata `P = W/n` harus berada di `0,25H–0,95H`. Di sekitar setiap batas `iP ± 0,30P`, minimalkan jumlah minimum tinta dua kolom tetangga, jumlah baris dengan tinta melintasi batas, dan penalti jarak `0,5 × |x − iP|`. Tolak jika kolom tertipis di batas masih melebihi 30% tinggi komponen. Setiap kotak tinta harus selebar `0,20H–0,95H` dan setinggi minimal `0,70H`. Jika satu batas gagal, jangan memecah sebagian.
3. **Asosiasi ulang.** Bagi tanpa membuang kolom tinta. `dots.json` menyimpan `split.bbox` asal, `text` kelompok dan `index` berbasis nol. Tentukan ID dari kiri ke kanan sebelum menghitung posisi asli, keanggotaan beam, titik oktaf dan digit pendahulu titik durasi. Jika menjalankan notebook, ulangi tahap 4 dan seterusnya setelah perubahan ini.
4. **Individual digit recognition.** Tahap 5A membaca setiap potongan secara independen. Dua suara kuat harus cocok dengan karakter kelompok di posisi yang sama, lalu aturan hybrid biasa tetap berlaku. Jika tidak terkonfirmasi, jangan menyalin angka kelompok ke partitur. `group` atau `split_unconfirmed` tetap memerlukan pemeriksaan sebelum ekspor.
5. **Regresi.** Pada sampel 10, `56` di atas `lu` perlu dua posisi, bukan satu slot. Keduanya berada di bawah beam tingkat dua, sedangkan `5` berikutnya hanya di bawah tingkat satu. Kode ringkas ketiganya adalah `k5j65`. Sampel tidak ditambahkan ke bank referensi 5A.

## Step 11D — Editor dan pratinjau slide

[Antarmuka](app/templates/editor.html) · [Interaksi](app/static/editor.js) · [API](app/editor.py) · [Koreksi](src/notation_detection/editing.py) · [Renderer](src/notation_detection/preview.py)

```mermaid
flowchart TD
    A[Hasil unggahan aktif] --> B{Ada partitur 7C atau revisi?}
    B -->|Belum| C[Perbaiki masukan dan unggah ulang]
    B -->|Ada| D[Gambar asli, overlay dan editor]
    D --> E[Validasi not, simbol dan lirik]
    E -->|Tidak valid| D
    E -->|Valid| F[Perbarui relasi dan susun kode 8B]
    F --> G[Layout Mazmur 10B dan render Pillow]
    G -->|Perbarui| D
    G -->|Simpan| H[Ekspor 10E dan audit objek PPTX]
    H --> I{Revisi sumber masih sama?}
    I -->|Tidak| J[Tolak dengan HTTP 409]
    I -->|Ya| K[Terbitkan revisi dan ubah lokasi unduhan]
```

### Metode dan kontrak

1. **Overlay dan bukti OCR.** `GET /api/jobs/<id>/editor` membaca `notation.json` tahap 7C atau revisi terbaru. `source` mengirim gambar masukan. Browser membagi `bbox_original` dengan ukuran asli untuk memetakan kotak ke gambar yang diperkecil. Not kosong, not yang ditandai, atau hasil selain `agreement` yang belum diubah perlu diperiksa. Lirik ditandai bila `crop_confidence < 0,90`, relasinya meragukan atau suku kata belum berpasangan.
2. **Validasi perubahan.** Baris, urutan dan ID digit maupun jumlah token lirik tetap. Server memakai koordinat tersimpan, bukan kotak dari browser. Posisi simbol baru diinterpolasi di antara pusat tetangga; di tepi gunakan tinggi digit sebagai langkah. Titik oktaf mengikuti digit, titik durasi merujuk not sebelumnya dalam birama, dan rentang beam bersifat inklusif dengan tingkat 1–3 tanpa melintasi birama. Jangan memberi oktaf pada `0`.
3. **Relasi dan tata letak.** Koreksi teks mempertahankan ID suku kata dan jangkar not. Perubahan istirahat atau birama memanggil penyelarasan monoton dengan kendala 7C. `from_notation()` melanjutkan ke 8B dan 10B tanpa menjalankan model OCR. Tata letak mengukur ulang lebar lirik, spasi not, pergantian baris dan halaman. Suku kata tanpa jangkar atau kelompok yang tidak muat menghalangi ekspor.
4. **Pratinjau tanpa penyimpanan.** `POST /api/jobs/<id>/preview` menerima `revision` dan `lines`. Renderer yang sama dengan notebook 10B menggambar slot Parnumation dan teks Arial pada baseline profil, memeriksa batas dan perpotongan masker tinta. Respons memuat kode ringkas dan PNG per slide. Raster ini bukan bukti kesamaan piksel dengan PowerPoint.
5. **Revisi dan konkurensi.** `POST /api/jobs/<id>/editor` memvalidasi ulang data dan membuat hasil di folder sementara. Setelah audit PPTX, periksa ulang nomor revisi dalam bagian terkunci sebelum menerbitkan `revisions/<nomor>/` dan mengganti `status.json` secara atomik. Dua tab yang berangkat dari versi sama tidak bisa saling menimpa. Versi usang ditolak dengan 409; koreksi tidak valid dengan 422. Unduhan memakai `status.output`. Berkas OCR dan ekspor awal tidak diubah.

**Batas.** Editor tidak memisahkan atau menggabungkan digit, tidak mengubah jumlah suku kata, dan tidak menafsirkan ulang kurva. Triol bisa dikoreksi sejak [11F.1](#step-11f1--triol-terpotong). Penanda tinjauan dari sumber bukan skor baru untuk teks yang diketik manual.

## Step 11E — Ekspor dan unduhan

**Masukan:** pekerjaan web aktif dari 11C atau revisi sementara dari 11D. **Keluaran:** berkas per gambar atau satu presentasi Mazmur yang dapat diedit.

```mermaid
flowchart TD
    A[Hasil selesai] --> B{Jenis unduhan}
    B -->|Per gambar| C[Pilih format]
    C --> D[Baca berkas revisi aktif]
    D --> E[PPTX, TXT atau JSON]
    B -->|Gabungan| F[Pilih dan urutkan 2–10 gambar]
    F --> G[Baca layout aktif tiap pekerjaan]
    G --> H{Profil Mazmur dan kalibrasi cocok?}
    H -->|Tidak| I[Tolak ekspor]
    H -->|Ya| J[Susun seluruh halaman dengan eksportir 10E]
    J --> K{Audit PPTX berhasil?}
    K -->|Tidak| I
    K -->|Ya| L[Unduh Mazmur-gabungan.pptx]
```

### Metode dan kontrak

1. **Resolusi revisi.** [Rute unduhan](app/routes.py) membaca `status.json` sekali per pekerjaan. `output` menunjuk ke PPTX awal atau hasil revisi terakhir. Semua berkas terkait diambil dari direktori yang sama, kecuali partitur awal di `interpreted/<nama>/notation.json`. Pratinjau yang belum disimpan tidak ikut diekspor. Status selain `completed` ditolak (409), ID atau berkas yang tidak ditemukan menghasilkan 404.
2. **Unduhan langsung.** `GET /api/jobs/<id>/pptx` mengirim PPTX hasil audit sebelumnya. Akhiran `/txt` mengirim `parnumation.txt` (kode 8B tanpa spasi tata letak 10B), `/json` mengirim `parnumation.json` (kode, slot dan lirik), dan `/score` mengirim `notation.json` (struktur partitur dan koordinat). Nama unduhan mengikuti nama dasar gambar.
3. **Komposisi berurutan.** `POST /api/exports/pptx` menerima `ids` berupa daftar 2–10 ID berbeda, bukan nama berkas. Urutan awal mengikuti urutan centang, lalu tombol panah mengubah urutan saat ekspor. Nama berkas boleh sama. Pilihan tidak valid ditolak (400). Setiap `layout.json` menyumbang semua halamannya tanpa mengubah pemenggalan, menyatukan dua gambar pada satu slide, atau mengulang OCR.
4. **Kalibrasi dan audit.** [Pipeline](src/notation_detection/pipeline.py) memeriksa profil 960 × 540 pt, latar hitam, gaya emas 48 pt, versi font dan lebar slot terhadap profil Mazmur dan kalibrasi 10E. Eksportir membangun ulang kotak teks beserta tracking dan kompensasi sambungan, bukan menempelkan PNG. Audit membaca kembali PPTX di memori untuk membandingkan halaman, teks, posisi, font, warna dan run dengan layout berurutan. Ketidakcocokan profil atau kegagalan pemeriksaan audit menolak unduhan (422).

**Batas dan evaluasi.** Gabungan hanya untuk PPTX, tanpa pekerjaan baru atau font tertanam. Uji dengan gambar multihalaman dan gambar yang sudah dikoreksi dalam dua urutan; bandingkan isi slide dengan PPTX masing-masing. Pastikan teks dan JSON mengikuti revisi, dan pilihan duplikat atau kalibrasi berbeda tidak menghasilkan presentasi.

## Step 11F — Pengujian end-to-end

[Pengujian](tests/test_end_to_end.py) · [Cara menjalankan](README.md#pengujian-end-to-end-11f)

```mermaid
flowchart TD
    A[Klien uji Flask dan folder sementara] --> B{Unggahan valid?}
    B -->|Tidak| C[HTTP 400 tanpa pekerjaan baru]
    B -->|Ya| D[Tiga permintaan bersamaan, satu worker OCR]
    D --> E{Isi gambar}
    E -->|Putih polos| F[Gagal terisolasi, unduhan ditolak]
    E -->|Sampel 1–9| G[Bandingkan kode 8B dan XML 10E]
    E -->|Sampel 10| H[Periksa digit berdempetan dan kode beam]
    E -->|Latihan sintetis| I[Pratinjau, simpan dan tolak revisi usang]
    G --> J[Periksa urutan slide gabungan]
    H --> J
    I --> J
    D --> K[Catat waktu dan puncak RSS hingga antrean selesai]
```

### Metode dan kontrak

1. **Isolasi dan konkurensi.** Tiga klien menunggu pada `Barrier` sebelum mengirim dua kelompok sampel dan satu kelompok berisi dua gambar bernama sama. Sejak 11F.1 ada 11 sampel dan 13 ID unik. Satu worker memproses pekerjaan bergantian. Cocokkan status dan byte unduhan sumber. Permintaan tanpa ID tidak menampilkan pekerjaan. Menghapus satu kelompok tidak boleh menghapus kelompok lain.
2. **Kegagalan sebelum dan sesudah antrean.** Permintaan tanpa gambar, berkas nol byte, batch berisi gambar rusak, ekstensi keliru, crop setinggi gambar dan 11 berkas harus ditolak tanpa membuat berkas. PNG putih polos lolos validasi berkas tetapi harus berakhir `failed`, memiliki pesan kesalahan, dan tidak bisa diunduh sebagai PPTX (409). Gambar valid dengan nama sama tetap diproses.
3. **Gambar di luar bank.** Pillow menggambar latihan tangga nada dan suku kata solmisasi dengan Parnumation 3 serta Arial. Pastikan hash tidak terdaftar, crop otomatis nol, kode tujuh digit tepat dan baris lirik tersedia. Koreksi not pertama hanya mengubah pratinjau sampai disimpan. Periksa konflik revisi lama, TXT, kedua JSON, dan kesetaraan slide gabungan dengan ekspor individual.
4. **Regresi dan pembandingan.** Periksa sepuluh PPTX dan jumlah halaman terhadap status. Sampel 10 diperiksa terhadap 18 digit dan kelompok `k5j65`. Dengan `CHECK_NOTEBOOKS=1`, bandingkan kode setiap baris sampel 1–9 terhadap 8B dan isi `ppt/slides/slideN.xml` terhadap ekspor 10E. Gabungan sepuluh sampel harus sama urutannya dengan gabungan acuan sembilan sampel diikuti sampel 10. Metadata ZIP dan waktu pembuatan tidak dibandingkan.
5. **Pengukuran.** `perf_counter` mengukur waktu dari peluncuran klien sampai worker menuntaskan antrean, termasuk pemuatan model, bukan waktu revisi dan pembandingan. `ru_maxrss` adalah puncak memori seluruh proses uji hingga saat itu, dikonversi dari byte di macOS atau KiB di Linux. Angka ini bukan konsumsi tambahan per gambar.

### Hasil acuan lokal sebelum 11F.1

Pada macOS arm64, CPU dan model tersimpan lokal, antrean 12 pekerjaan selesai dalam 99,16 detik dengan puncak RSS 673,0 MiB. Sepuluh sampel menghasilkan 14 slide, gambar sintetis satu slide, dan gambar putih gagal sesuai harapan. Kode dan 13 slide sampel 1–9 cocok dengan acuan notebook. Dari 11 hasil yang berhasil, 10 masih memerlukan tinjauan.

**Batas.** Klien uji memanggil aplikasi Flask tanpa browser atau jaringan. Kesamaan XML tidak mengukur tampilan PowerPoint native. Gambar sintetis menguji jalur tanpa anotasi, bukan akurasi pada foto atau cetakan baru. Tinjau lirik dan simbol sebelum presentasi.

## Step 11F.1 — Triol terpotong

[Sampel 11](data/sample/sampel11.png) · [Segmentasi](src/notation_detection/segmentation.py) · [Garis](src/notation_detection/lines.py) · [Triol](src/notation_detection/triplets.py) · [Editor](src/notation_detection/editing.py)

Pada baris pertama, lajur `1 7 6` terbaca sebagai satu kotak selebar 113 piksel karena garis ketukan menyentuh tinta di atas `1`. Kotak ini juga mencakup `7` dan `6`, padahal keduanya sudah memiliki komponen sendiri. Menyalin keluaran OCR kelompok akan menggandakan digit. Angka penanda di atas pengapit tidak utuh.

```mermaid
flowchart TD
    A[Gambar asli] --> B[Pisahkan komponen not dan lirik]
    B --> C[Ambil garis mendatar di atas badan angka]
    C --> D[Pertahankan fragmen miring dan baca digit satu per satu]
    D --> E{Angka penanda dan pengapit lengkap?}
    E -->|Ya| F[Validasi triol 7B]
    E -->|Tidak| G{Dua fragmen di tepi atas dan tiga not satu beam?}
    G -->|Tidak| H[Ekspor tanpa menambah triol]
    G -->|Ya| I[Tandai untuk diperiksa tanpa pengali]
    I --> H
    I --> J[Konfirmasi manual di editor]
    J --> K[Perbarui relasi, kode dan PPTX]
```

### Metode dan batas

1. **Pemisahan baris 2 dan 5B.** Titik oktaf dan huruf tinggi dapat berbagi rentang Y tanpa bersentuhan. Pada pita setinggi minimal `2H`, cari dua kelompok masing-masing minimal tiga karakter dengan celah posisi atas minimal `0,5H`. Cari lembah proyeksi di antara median batas bawah dan atas kedua kelompok. Terima jika jumlah tinta di lembah kurang dari 15% puncak yang lebih kecil dan klasifikasinya not lalu lirik. Setiap komponen utuh mengikuti baris tempat ujung atasnya berada. Kotak boleh beririsan, tetapi tinta hanya boleh muncul sekali. Mask juga memisahkan tinta asing dari crop grayscale lirik.
2. **Beam yang menempel pada digit di tahap 3.** Periksa komponen lebar yang melintasi tengah angka. Dari opening horizontal, ambil bagian di atas badan angka dengan lebar minimal `1,2H`, rasio lebar terhadap tinggi minimal 4, tinggi maksimal `0,32H`, dan kepadatan minimal 55%. Hapus tinta garis sebelum mencari kotak digit. Fragmen miring di tepi atas yang menaungi sebagian kecil garis lebih panjang tidak dihitung sebagai beam kedua. Ambang OCR tidak diturunkan.
3. **Bukti terpotong di 7B.** Periksa dua lengan dengan arah berlawanan yang menyentuh tepi atas gambar, masing-masing dalam `0,6H` dari ujung beam utama. Hanya sarankan tiga digit yang jelas pada satu beam tanpa birama, titik durasi atau ritme bertingkat. Jika tidak ada penanda, simpan `clipped_bracket` dalam `triplet_review_candidates` dengan `marker` dan `duration_multiplier` bernilai `null`. Tidak ada simbol triol dalam ekspor awal. Kandidat tanpa penanda tidak dipakai untuk pencocokan IoU penanda.
4. **Koreksi 11D.** Pengguna dapat mengonfirmasi saran, menambah kelompok sendiri atau menghapus triol. Server memvalidasi tiga not berurutan tanpa tumpang tindih, titik durasi atau garis birama di antaranya. Koreksi memperbarui relasi not, beam dan lirik, rasio 2/3 serta kode 8B. Pratinjau tidak mengubah hasil unduhan sebelum revisi disimpan. Peringatan lain tetap berlaku.

**Regresi.** Periksa keutuhan komponen dan kurva di [uji mask](tests/test_segmentation.py), validasi rentang di [uji editor](tests/test_triplet_editing.py), serta [alur 11 sampel](tests/test_end_to_end.py) sebelum dan sesudah konfirmasi. Sampel 11 bukan tambahan bank pengenalan angka.

## Step 12A — Profil produksi hemat memori

[Instalasi](README.md#profil-produksi-12a) · [OCR](src/notation_detection/ocr.py) · [Praproses](src/notation_detection/preprocessing.py) · [Uji produksi](tests/test_production.py)

**Tujuan:** kurangi RAM per proses tanpa mengganti bobot pengenal, ambang keputusan, posisi lirik atau gaya slide. Masukan tetap PNG/JPG dan aset 11A. Keluaran tetap partitur, kode, layout dan presentasi 11E.

```mermaid
flowchart TD
    A[Gambar] --> B[Grayscale dan komposit putih per pita bila transparan]
    B --> C[Segmentasi dan crop 5A, 5B, 7B]
    C --> D{NOTARA_MODEL_DIR diatur?}
    D -->|Tidak| E[Pengembangan: PaddleOCR dan PaddleX]
    D -->|Ya| F[Produksi: validasi model lokal]
    F --> G[Paddle Inference CPU dan dekode CTC]
    G --> H[Teks, confidence dan pusat karakter]
    E --> H
    H --> I[Alignment, editor dan ekspor Mazmur]
    I --> J[Bandingkan kode, XML slide dan puncak RSS]
```

### Metode

1. **Dependensi.** [Inti](requirements-core.txt) memuat paket bersama. [Pengembangan](requirements.txt) memakai `opencv-contrib-python` sesuai persyaratan PaddleX. [Produksi](requirements-prod.txt) memakai `opencv-python-headless` tanpa PaddleX, antarmuka Python PaddleOCR, Jupyter, Matplotlib atau PDFium. Pengukuran PDF native tetap dilakukan di notebook; ekspor membaca kalibrasi 10E yang sudah dibuat.
2. **Praproses.** Untuk RGB atau grayscale tanpa transparansi, konversi langsung ke luminans. Untuk gambar berkanal alfa, gabungkan warna dengan putih dalam pita setinggi maksimal 256 piksel setelah crop. Cara ini membatasi ukuran buffer RGBA sementara, bukan ukuran total gambar yang didekode.
3. **Inferensi.** Ketika `NOTARA_MODEL_DIR` diatur, baca konfigurasi, kamus, graf dan bobot lokal `en_PP-OCRv5_mobile_rec` sekali saat dibutuhkan. Nonaktifkan GPU, MKL-DNN dan paralelisme OpenCV; gunakan satu thread matematika Paddle. Batasi batch digit dari 32 menjadi 4. Tiga variasi penanda triol tetap dibaca bersama. Pertahankan satu worker OCR per proses.
4. **Tensor dan CTC.** Pertahankan rasio aspek pada tinggi 48 px, lebar tensor minimal 320 hingga maksimal 3200 px. Isi bidang pertama dari grayscale, normalisasi ke rentang −1 hingga 1, salin ke dua kanal lain dan biarkan padding bernilai nol. Ambil kelas tertinggi tiap langkah, gabungkan pengulangan yang berdampingan, lalu buang blank. Dua angka sama yang dipisahkan blank tetap dua angka. Confidence adalah rerata probabilitas kolom terpilih. Untuk lirik, koreksi jumlah langkah terhadap rasio lebar sebelum memetakan pusat karakter ke crop asli.
5. **Verifikasi.** Gunakan proses terpisah untuk tiap profil. Jalankan uji 11F dengan `CHECK_NOTEBOOKS=1`, termasuk pembandingan kode dan XML slide sampel 1–9, regresi digit sampel 10 dan konfirmasi triol sampel 11. Uji tambahan mencakup blank CTC, digit kembar, padding dan kesetaraan piksel untuk lima mode warna lintas batas pita.

### Pengukuran lokal

Puncak RSS hingga 13 pekerjaan selesai diproses, macOS arm64 dan Python 3.11. Kedua profil menghasilkan 17 slide dari 11 sampel dan gambar latihan; satu gambar putih gagal sesuai harapan. Sebelas hasil memerlukan tinjauan.

| Profil | Puncak RSS |
|---|---:|
| Pengembangan, PaddleOCR | 715,8 MiB |
| Produksi, Paddle Inference | 562,9 MiB |

Selisih 152,9 MiB (21,4%). Pengukuran ini bukan batas memori untuk gambar besar, permintaan paralel, penyimpanan revisi atau Gunicorn. Resolusi wheel Linux x86-64 diperiksa dengan `pip --dry-run`; belum ada pengukuran di Azure. Uji di VPS sebelum menganggap RAM 1 GiB cukup.

## Step 12B — Docker dan Gunicorn

[Cara menjalankan](README.md#docker-dan-gunicorn-12b) · [Image](Dockerfile) · [Konteks build](.dockerignore) · [Server](gunicorn.conf.py)

```mermaid
flowchart TD
    A[dependencies: wheel server dan ONNX Runtime] --> B[runtime: Python slim, aplikasi dan aset]
    B --> C[Gunicorn non-root]
    M[Model Paddle 12A] --> N[converter: Paddle2ONNX]
    N --> O[model: ekspor ONNX dan YAML]
    O --> D[Model dan Arial hanya-baca]
    D --> C
    C --> E{Berkas dapat dibaca?}
    E -->|Tidak| F[Hentikan startup]
    E -->|Ya| G[Satu worker Flask dengan dua thread HTTP]
    G --> H[Unggah ke folder sementara]
    H --> I[Satu antrean OCR via ONNX Runtime dan ekspor PPTX]
    I --> J[Status dan hasil per pekerjaan]
    G --> K[Polling, editor dan unduhan]
    K --> J
    G --> L[GET halaman utama untuk healthcheck]
```

### Metode dan batas

1. **Build multi-stage.** `dependencies` memasang wheel [server](requirements-server.txt) dan ONNX Runtime ke direktori terpisah tanpa kompilasi bytecode, memeriksa dependensi dan membuang pengujian serta header yang tidak dibutuhkan. `runtime` menyalin hasilnya ke Python 3.11 slim Bookworm bersama kode layanan, tampilan, Parnumation 3, bank digit dan profil Mazmur. Build normal tidak menjalankan `converter`. Sampel, hasil konversi, notebook dan `.venv` tidak masuk image.
2. **Model dan startup.** Target terpisah `model` menggunakan `converter` untuk mengekspor `en_PP-OCRv5_mobile_rec` menjadi ONNX opset 17 tanpa kuantisasi, dengan jaringan dimatikan saat konversi. Pasang graf dan `inference.yml` dari ekspor yang sama. Gunicorn UID 10001 memeriksa keterbacaan keduanya serta Arial. Docker menetapkan `NOTARA_OCR_BACKEND=onnx`. Saat OCR pertama, buka sesi CPU satu thread; normalisasi, batch, dekode CTC dan perhitungan posisi sama dengan 12A. Profil Paddle di luar Docker tidak memerlukan ONNX. Gunakan aset tepercaya dan jangan distribusikan image tanpa hak penggunaan aset.
3. **Konkurensi.** Satu worker `gthread` menjalankan `app:create_app()` dengan dua thread HTTP. Antrean 11C tetap menggunakan satu thread terpisah untuk konversi berurutan. Worker atau replika tambahan akan memisahkan registri unggahan dan dapat menggandakan memori model. Gunakan `/dev/shm` untuk heartbeat Gunicorn, bukan untuk menyimpan gambar. Batas dua arena glibc dan satu thread per pustaka matematika bukan batas RAM.
4. **Kesehatan dan penghentian.** Docker meminta `GET /` tiap 30 detik, dengan masa awal 15 detik dan tiga kegagalan sebelum `unhealthy`. Timeout worker 120 detik mengawasi respons worker, bukan durasi satu konversi. Gunicorn memberi 30 detik untuk berhenti; selesaikan unduhan sebelum menghentikan container. Jika worker diganti, pekerjaan aktif tidak dapat dipulihkan. Tidak ada volume riwayat.
5. **Verifikasi.** Periksa kegagalan startup tanpa mount, UID, halaman utama, unggahan, polling selama OCR dan isi PPTX yang diunduh. Gunakan port loopback saja. Integrasi Traefik dan pengukuran pada VPS tidak termasuk tahap ini.

### Ukuran image Linux AMD64

| Ukuran lokal (MB desimal) | Paddle awal | Multi-stage ONNX |
|---|---:|---:|
| `docker image inspect` (`Size`) | 1.197,1 | 471,2 |
| `docker save` dikompresi `gzip -1` | 401,9 | 180,4 |

Penurunan ukuran image 60,6% terutama karena PaddlePaddle beserta pustaka native tidak ikut dikirim. Cache BuildKit mesin pembuat dan folder model eksternal (7,6 MiB) bukan bagian ukuran image. Ukuran arsip lokal bukan ukuran unduhan registry. Seluruh 16 uji dalam container lulus, termasuk pembandingan kode dan XML slide sampel 1–9. Pengujian HTTP sampel 11 menghasilkan dua slide yang dapat diunduh.

## Step 12C — Docker Compose dan Traefik

[Panduan](README.md#docker-compose-dan-traefik-12c) · [Compose](compose.yaml) · [Lingkungan](.env.example) · [Gunicorn](gunicorn.conf.py) · [Flask](app/__init__.py)

```mermaid
flowchart TD
    A[Browser HTTPS] --> B{Router aktif dan Host cocok?}
    B -->|Tidak| C[Tidak diarahkan ke Notara]
    B -->|Ya| D[Traefik websecure dan TLS]
    D --> E[Jaringan proxy ke Gunicorn port 8000]
    E --> F{IP pengirim adalah Traefik?}
    F -->|Ya| G[Baca skema X-Forwarded-Proto]
    F -->|Tidak| H[Abaikan skema dari header proxy]
    G --> I[Validasi Host dan Origin POST]
    H --> I
    I -->|Valid| J[Antrean OCR dan unduhan 12B]
    I -->|Ditolak| K[HTTP 400 atau 403]
```

### Metode dan batas

1. **Resolusi konfigurasi.** Compose memakai `NOTARA_VERSION` dari berkas `VERSION` melalui shell. Host, IP proxy, jalur model dan font wajib diisi. Kedua bind mount hanya-baca dan Compose tidak membuat direktori jika sumber hilang. Image harus tersedia sebelum startup.
2. **Routing.** Provider Docker Traefik membaca label router dan layanan saat diaktifkan. Aturan `Host` memilih domain pada `websecure`; resolver `letsencrypt` menangani sertifikat. Traefik melakukan terminasi TLS dan meneruskan HTTP beserta Host asli ke port internal 8000. Redirect dari port 80 dikendalikan oleh Traefik yang sudah ada.
3. **Kepercayaan proxy.** Gunicorn menerima skema HTTPS hanya melalui `X-Forwarded-Proto` dari IP Traefik yang dikonfigurasi. Flask menerima domain itu selain `localhost` dan `127.0.0.1` untuk akses lokal dan healthcheck. Jika POST menyertakan `Origin`, nilainya harus sesuai skema dan Host. Ini bukan autentikasi. Router nonaktif secara default.
4. **Sumber daya.** Satu container, satu CPU, batas memori 512 MiB, log maksimal dua berkas 5 MiB, tanpa kapabilitas Linux tambahan. `unless-stopped` memulai ulang proses yang keluar, bukan otomatis mengganti container `unhealthy`. Batas memori bukan jaminan untuk unggahan maksimum. Masa penghentian 40 detik memberi Gunicorn waktu 30 detik untuk berhenti; pekerjaan tidak bertahan setelah restart.
5. **Verifikasi.** Uji konfigurasi kosong, domain salah, Origin berbeda, header skema palsu dari pengirim lain, unggah dan unduh PPTX melalui HTTPS. Uji lokal tidak membuktikan penerbitan sertifikat publik atau kapasitas VPS.

## Step 12D — Batas layanan publik

[Panduan](README.md#batas-layanan-publik-12d) · [Traefik](compose.yaml) · [Penerimaan](app/routes.py) · [Antrean](app/uploads.py) · [Regresi](tests/test_public_limits.py)

```mermaid
flowchart TD
    A[Permintaan publik] --> B{Kuota Traefik tersedia?}
    B -->|Tidak| R[429: tunggu]
    B -->|Ya| C{Unggah gambar?}
    C -->|Tidak| D[Status, editor, unduh atau hapus]
    C -->|Ya| E{Kurang dari 4 percobaan per IP dalam 60 detik?}
    E -->|Tidak| R
    E -->|Ya| F[Periksa kapasitas dan validasi batch]
    F --> G{Seluruh batch masih muat?}
    G -->|Tidak| H[503: coba lagi atau kurangi jumlah]
    G -->|Ya| I[Reservasi slot dan antrekan tiap gambar]
    I --> J[Selesai, gagal atau dilewati: lepaskan slot OCR]
    J --> K[Hapus atau kedaluwarsa: lepaskan slot hasil]
```

### Metode dan batas

1. **Traefik.** Token bucket per alamat sumber mengisi 10 token per detik dengan kapasitas 30. Middleware kedua membatasi 12 permintaan bersamaan untuk seluruh router. Penolakan di proxy dapat berupa teks biasa, bukan JSON. Jangan membuka port Gunicorn secara terpisah.
2. **Kuota unggah.** Bila `NOTARA_HOST` diatur, Flask membatasi `POST /api/jobs` sebelum membaca multipart. Gunakan IP koneksi, kecuali dari `NOTARA_PROXY_IP`: ambil alamat paling kanan yang ditambahkan Traefik ke `X-Forwarded-For`. Asumsi satu proxy langsung, bukan CDN berantai. Empat waktu percobaan terakhir dalam 60 detik dihitung dengan jam monoton. Maksimal 1.024 alamat disimpan dalam memori; entri lama dibuang saat percobaan berikutnya. HTTP 429 menyertakan `Retry-After` dalam detik. Polling dan unduhan tidak memakai kuota unggah.
3. **Kapasitas atomik.** Periksa jumlah sebelum dekode gambar, lalu periksa dan reservasi lagi di bawah kunci setelah validasi. Batas 16 gambar menunggu/berjalan dan 32 gambar aktif berlaku per proses. Tidak ada penerimaan sebagian. Ketika penuh, HTTP 503 menyarankan mencoba lagi setelah 15 detik, bukan menjamin slot saat itu. Callback pekerjaan melepaskan slot OCR meski konversi gagal. Menghapus batch langsung mencabut akses, tetapi slot OCR baru kembali setelah pekerjaan selesai atau dilewati worker.
4. **Penyimpanan sementara.** Aktivitas memperpanjang masa akses 30 menit hingga batas keras dua jam. Batasi permintaan JSON editor dan ekspor hingga 1 MiB, status hingga 32 ID, serta simpan hingga 50 revisi per pekerjaan publik. Batas ini bukan kuota byte untuk seluruh disk. Batas antrean, waktu akses dan ukuran JSON juga berlaku di web lokal, bukan CLI.
5. **Batas perlindungan.** Tidak ada autentikasi atau isolasi berdasarkan akun. Jangan membagikan ID pekerjaan. Satu worker dan satu replika diperlukan; restart menghapus kuota memori sekaligus akses hasil. Pembatas ini mengurangi beban, bukan jaminan terhadap serangan terdistribusi atau gambar ekstrem.

## Step 12E — Deployment Azure

[Operasi dan rollback](README.md#deployment-azure-12e) · [Layanan publik](https://notara.flow-app.my.id/) · [Konfigurasi](compose.yaml)

```mermaid
flowchart TD
    A[Periksa DNS, proxy dan kapasitas VPS] --> B[Transfer image dan aset melalui SSH]
    B --> C[Verifikasi checksum, tag dan akses UID 10001]
    C --> D[Compose dengan router nonaktif]
    D --> E{Healthcheck dan konversi internal berhasil?}
    E -->|Tidak| F[Tahan publikasi atau pulihkan rilis sebelumnya]
    E -->|Ya| G[Aktifkan router dan tunggu sertifikat]
    G --> H{HTTPS dan unduhan valid?}
    H -->|Tidak| F
    H -->|Ya| I[Hapus pekerjaan uji dan pantau layanan]
```

### Metode dan batas

1. **Pra-rilis.** Cocokkan alamat DNS dengan VPS dan IP internal Traefik dengan `NOTARA_PROXY_IP`. Periksa ruang disk, RAM tersedia dan jaringan eksternal `proxy`. Hanya satu replika Notara yang menjalankan antrean.
2. **Transfer.** Alirkan `docker save` terkompresi ke `docker load` melalui SSH. Bandingkan checksum SHA-256 berkas serta digest konfigurasi dan urutan lapisan image. Docker dengan penyimpanan containerd dapat melaporkan digest manifest sebagai ID, berbeda dari digest konfigurasi mesin build.
3. **Aktivasi.** Pada instalasi awal, jalankan Compose dengan `TRAEFIK_ENABLE=false`. Periksa akses model dan font sebagai pengguna container, kesehatan HTTP dan ekspor CLI. Aktifkan kembali sesuai `.env` setelah uji lolos. Traefik menangani redirect dan sertifikat Let's Encrypt. Tunggu sertifikat domain yang sah sebelum mengirim gambar.
4. **Uji publik.** Periksa redirect HTTP 308, HTTPS 200 dan formulir browser. Unggah latihan tujuh nada, pantau status sampai selesai, validasi ZIP dan XML PPTX untuk not, lirik, Parnumation 3 dan Arial. Setelah penghapusan, ID lama harus mengembalikan 404.
5. **Hasil awal 0.0.1.** Satu slide latihan berhasil diunduh lewat HTTPS. Puncak memori container publik selama uji awal sekitar 290 MiB, tanpa restart atau penghentian akibat kekurangan memori. Ini bukan pengukuran beban banyak pengguna atau unggahan maksimum.

## Step 12F — Performa Azure

[Operasi](README.md#performa-azure-12f) · [Gambar latihan](tests/test_end_to_end.py) · [Status pekerjaan](src/notation_detection/jobs.py) · [Batas container](compose.yaml)

**Tujuan.** Ukur pengalaman pengguna dan beban VPS Azure B2ats v2 pada rilis `0.0.1` tanpa memulai ulang layanan atau mengisi antrean publik. RAM yang terlihat oleh Linux 887 MiB, swap 2 GiB. Container dibatasi satu CPU dan 512 MiB; model sudah dimuat sebelum pengujian.

```mermaid
flowchart TD
    A[Periksa kesehatan dan pekerjaan aktif] --> B[Catat memori, swap dan CPU awal]
    B --> C[Uji satu gambar, dua klien, lalu dua baris]
    C --> D[Pantau status HTTPS dan cgroup]
    D --> E{Tekanan memori tinggi?}
    E -->|Ya| F[Hentikan beban tambahan]
    E -->|Tidak| G[Unduh PPTX dan periksa teks slide]
    G --> H[Hapus pekerjaan uji dan pastikan HTTP 404]
    F --> H
    H --> I[Periksa kesehatan, restart dan memori akhir]
```

### Metode

1. **Beban.** Gunakan latihan `exercise()` berisi tujuh nada dan suku kata do–si, 620 × 155 px. Kirim satu PNG, lalu dua permintaan independen bersamaan dari dua sesi HTTPS, terakhir satu gambar dengan dua salinan baris tersusun vertikal (620 × 310 px). Setiap skenario dijalankan sekali. Tidak menggunakan berkas pengguna.
2. **Waktu.** Hitung durasi server dari `updated_at` terakhir dikurangi `started_at`, termasuk waktu antre sejak pekerjaan dibuat. Ukur waktu klien dengan jam monoton dari awal POST sampai seluruh PPTX diterima, termasuk jaringan dan jeda polling 550 ms. Lakukan GET halaman utama melalui koneksi yang digunakan ulang selama konversi. Angka klien bukan durasi OCR saja.
3. **Sumber daya.** Temukan cgroup v2 dari PID container. Ambil `memory.current`, `memory.peak`, `memory.swap.current`, `memory.events`, `cpu.stat` serta `MemAvailable` dan swap host dari `/proc/meminfo` setiap 200 ms. Hentikan beban tambahan jika memori container melebihi 450 MiB, RAM tersedia host di bawah 140 MiB, atau `oom_kill` meningkat. Ini ambang pengujian, bukan pengaturan aplikasi.
4. **Hasil dan pembersihan.** Buka XML slide dari setiap PPTX, periksa nada serta lirik, lalu panggil `discard` untuk setiap batch uji dan pastikan ID tidak lagi tersedia. Periksa ulang kesehatan container, jumlah restart dan direktori unggahan sementara.

### Hasil pada VPS

| Permintaan | Server termasuk antrean (detik) | Klien hingga selesai unduh (detik) |
|---|---:|---:|
| Satu baris | 1,26 | 2,04 |
| Dua klien, pertama | 0,92 | 1,48 |
| Dua klien, kedua | 1,84 | 2,66 |
| Dua baris dalam satu gambar | 1,81 | 2,05 |

Keempat presentasi berisi masing-masing satu slide dengan not dan lirik sesuai latihan. Permintaan kedua dari pasangan klien melewati `queued → running → completed`. Median 10 pemeriksaan halaman utama selama uji adalah 40 ms (38–45 ms), dibandingkan 35 ms untuk dua permintaan awal setelah koneksi terbentuk. Setelah uji: 38 ms.

| Metrik | Awal | Ekstrem teramati selama uji | Akhir |
|---|---:|---:|---:|
| Memori container termasuk cache (MiB) | 171,2 | 225,8 maksimum | 225,1 |
| Swap container (MiB) | 38,0 | 38,0 maksimum | 38,0 |
| RAM tersedia VPS (MiB) | 476,7 | 476,7 minimum | 482,8 |
| Swap terpakai VPS (MiB) | 212,8 | 212,8 maksimum | 212,8 |

Selama 8,23 detik pengamatan (42 sampel), container menggunakan 4,62 detik CPU dan mengalami pembatasan CPU selama 14 ms. `memory.peak` sejak container dimulai tetap 290,2 MiB; angka ini mencakup 12E dan berbeda dari maksimum sampel 12F. Setelah uji, sekitar 99 MiB dari memori container merupakan halaman berkas. Tidak ada OOM, restart atau direktori unggahan tersisa. HTTPS tetap 200 dan container `healthy`.

**Keputusan.** Pertahankan satu worker OCR dan batas 512 MiB. Dua klien dapat dilayani bergantian pada beban yang diuji. Limit antrean 16 gambar bukan angka kapasitas paralel. Data ini tidak mengukur start dingin, gambar kompleks, beban berkelanjutan atau batas maksimum. Uji saturasi perlu lingkungan terisolasi, bukan layanan publik.
