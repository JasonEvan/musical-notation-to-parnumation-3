# Parnumation 3 — acuan untuk slide 48 pt

Gunakan Parnumation 3 versi 3.00 untuk not dan Arial reguler untuk lirik. [Notebook 8A](notebooks/08a_parnumation_analysis.ipynb) mengukur file lokal, bukan hasil PowerPoint. Lihat [metode dan batas pengujian](FLOW.md#step-8a--analisis-font-48-pt).

## Karakter

Baca setiap kode secara literal, tanpa mengubah kapitalisasi, merapikan spasi atau mengganti tanda baca otomatis. Prefiks tanpa advance menggambar tinta di posisi kursor **sebelum** karakter berikutnya. Beberapa prefiks dapat menempati posisi yang sama.

| Simbol | Kode | Catatan |
|---|---|---|
| Angka dan istirahat | `1234567`, `0` | Satu slot per karakter |
| Perpanjangan durasi | `.` | Satu slot, dapat diberi beam seperti `j5.` atau `j.6` |
| Oktaf atas | `!@#$%^&` | Urut 1–7; alternatif prefiks `a`, misalnya `a5` |
| Oktaf bawah | `qwertyu` | Urut 1–7; alternatif `s`, misalnya `s5` |
| Dua oktaf atas / bawah | `95`, `85` | `9` dan `8` prefiks, bukan nilai digit |
| Kres / mol | `/2`, `\2` | Belum dideteksi dari gambar |
| Birama tunggal, ganda, akhir | `\|`, `_`, `+` | Yang pertama satu karakter U+007C |
| Ulang awal / akhir | `[`, `]` | Bukan tanda kurung pembungkus kode |
| Lengkung bawah | `f`, `g`, `h`, `i` | Rentang makin panjang; `i` berada **di bawah** pada file ini |
| Lengkung atas | `F`, `G`, `H`, `I` | Bukan pengganti bebas untuk huruf kecil |
| Lengkung bawah dinamis | `z`, `x`, `c` | Awal, tengah, akhir. Bandingkan `f56` dengan `z5c6`, serta `g5 6` dengan `z5x c6` |
| Triol | `Â` (U+00C2) | Angka penanda saja; jangan menganggapnya seluruh pengapit. Lihat percobaan `vj5Âj6m7` di `character_map.png` |

Pemetaan visual tidak memutuskan apakah suatu lengkung adalah slur atau tie. Gunakan keputusan Step 7C. Alternatif yang bermakna sama belum tentu identik per piksel. Gabungan simbol kompleks, oktaf dan beam bertingkat perlu diperiksa untuk benturan sebelum dijadikan aturan encoder.

## Beam dan spasi di dalam satu ketukan

`j`, `k`, `l` menggambar satu, dua, tiga garis. `J`, `K`, `L` juga diuji untuk jumlah dan sambungan garis, bukan kesamaan kontur. Gunakan huruf kecil sebagai bentuk utama. Untuk dua digit dengan `n` spasi, pola uji adalah `p + digit1 + (p + spasi) × n + digit2`, dengan `p` prefiks beam. Jangan menambah ketukan karena jarak bertambah.

| Spasi | Satu garis | Dua garis | Tiga garis | Advance desain (pt) |
|---:|---|---|---|---:|
| 0 | `j56` | `k56` | `l56` | 57,61 |
| 1 | `j5j 6` | `k5k 6` | `l5l 6` | 86,41 |
| 2 | `j5j j 6` | `k5k k 6` | `l5l l 6` | 115,22 |
| 3 | `j5j j j 6` | `k5k k k 6` | `l5l l l 6` | 144,02 |

Dua contoh acuan pengguna adalah `j56` dan `j5j 6`. Pada kontrol `j5 6`, spasi menggeser `6` tanpa memperpanjang garis. `j5k67` adalah eksperimen pergantian tingkat, bukan bukti semua pola campuran benar.

## Encoder 8B

[Modul Python](src/notation_detection/parnumation.py) menyediakan `encode_line(line, gaps=None)` untuk satu baris 7C. `gaps` memetakan ID digit, titik durasi atau birama ke jumlah spasi sesudahnya. Contoh `{'digit_001': 1}` mengubah `j56` menjadi `j5j 6` bila digit pertama adalah `5` dan keduanya berbagi satu beam. Gunakan kembali baris sumber saat mengubah jarak, jangan menyisipkan spasi langsung ke string.

- Urutan per slot: pengapit/penanda triol, beam, lengkung bawah, karakter dasar. Setiap slot menggeser kursor satu langkah. Spasi juga dapat membawa prefiks.
- Untuk tiga slot dengan satu beam utama dan beam kedua di dua slot terakhir, hasilnya `j5k67`. Dua kelompok terpisah tidak berbagi garis. Jika beam hanya punya satu anggota, gunakan minimal satu spasi setelahnya agar garis tidak menaungi not berikut. Ini pendekatan visual, bukan penambahan durasi. Jangan memangkas spasi akhir.
- Lengkung bawah sepanjang 2–5 slot memakai `f`, `g`, `h`, `i`. Untuk rentang lebih panjang, gunakan `z` pada awal, `x` di setiap slot tengah dan `c` di akhir, termasuk bila melintasi birama. Makna tie tidak disimpulkan dari kode.
- Triol padat memakai `v`, `Â`, `m` pada tiga digit, ditambah prefiks beam yang sesuai. Ekstensi `b` pada spasi dalam triol masih eksperimental (`extended_triplet`). Pengali durasi 2/3 tetap berada di sumber 7C.
- `encoding_review` menunjukkan simbol yang dilewatkan atau didekati. Periksa juga `pending_curve_ids` dan `source_needs_review`. Mode padat belum menyesuaikan lebar lirik.

## Tata letak 8C

Gunakan `slides[].rows[].code` dari `layout.json` untuk tiap fragmen. Kode ini sudah memperhitungkan lebar lirik Arial dan menghitung ulang prefiks, termasuk bila beam melewati spasi. Jangan menghapus spasi atau memecah kelompok secara manual. Posisi kiri tiap token lirik ada di `lyrics[].runs[].x`, baseline di `lyrics[].baseline`. Keduanya dalam poin slide, bukan piksel PNG. Detail [metode dan aturan pemenggalan](FLOW.md#step-8c--tata-letak-slide-48-pt).

## Membaca validasi 8D

[Validasi render](FLOW.md#step-8d--validasi-render) memisahkan titik oktaf dari angka serta tingkat beam berdasarkan baris tinta pada glyph Parnumation 3. Potongan satu simbol boleh saling menimpa, misalnya prefiks `j` yang berurutan pada satu beam. Tumpang tindih antara pemilik berbeda ditandai `collision`. Periksa `stroke_gap` untuk garis terputus dan `shape_difference` untuk perbedaan bentuk terhadap crop asli. Garis utuh tidak menghapus status review pada beam satu anggota atau pengapit triol yang diperpanjang.

## Profil Mazmur 10A

[Profil slide 2](assets/templates/mazmur.json) merekam Parnumation 3 dan Arial 48 pt berwarna `#FFC000` pada latar `#000000`. Baris not dan lirik sama-sama dimulai pada X 19,35 pt. Pakai `rows` untuk koordinat terukur, bukan jumlah baris kosong.

Kode acuan memakai `J` dan `j`, serta `(` sebagai karakter akhir. Pada Parnumation 3, tinggi batas glyph `(` sekitar 101,27 pt, sedangkan `+` sekitar 47,02 pt. Keduanya menggeser satu slot tetapi kebutuhan ruang vertikal berbeda. `observed.last_notation_character` tidak otomatis mengganti seluruh garis akhir 8B. Periksa benturan dengan lirik saat menerapkan profil. [Metode ekstraksi](FLOW.md#step-10a--ekstraksi-gaya-template).

## Spasi Mazmur 10B

[Layout 10B](FLOW.md#step-10b--tata-letak-mazmur) memakai minimal satu slot kosong antarevent berdasarkan profil. Contoh: `j56` menjadi `j5j 6`, bukan `j5 6` karena beam harus melewati spasi. Bila lirik membutuhkan lebih banyak ruang, `encode_line` memperpanjang beam dan kurva sebelum baris dipotong. Spasi bukan tambahan ketukan. Hanya layout Mazmur memakai `(` sebagai pengganti `+` pada garis akhir; kode kompak 8B tidak berubah.

## PowerPoint Mazmur 10C

[Ekspor 10C](FLOW.md#step-10c--ekspor-powerpoint-mazmur) menyimpan kode satu baris not dalam satu run Parnumation 3. Spasi di dalam beam tetap bagian dari kode. Lirik memakai kotak Arial per token agar posisi tidak berubah karena perbedaan lebar font. Gunakan **Selection Pane** PowerPoint untuk memilih objek berdasarkan baris dan ID. Kedua font harus tersedia di komputer yang menampilkan presentasi.

**Ruang untuk triol.** Di Parnumation 3 ukuran 48 pt, puncak angka `Â` berada 5,79 pt di atas ascent nominal. Eksportir memberi ruang 8 pt di atas pada baris tersebut dan menyesuaikan spasi baris agar baseline tetap. Garis akhir `(` juga membutuhkan ruang di bawah descent. Lihat [geometri 9A](FLOW.md#step-9a--ekspor-powerpoint).

## Validasi Mazmur 10D

[Audit visual 10D](FLOW.md#step-10d--validasi-visual-mazmur) memeriksa `Parnumation3` dan `ArialMT` pada PDF, termasuk warna dan posisi terhadap profil. `stroke_gap` menandai kemungkinan garis terputus walaupun selisih tinta global kecil. Periksa `_review.png` sebelum mengubah kode beam atau triol; selisih raster tidak otomatis berarti kesalahan encoding.

## Koreksi tipografi 10E

[Kalibrasi PowerPoint](FLOW.md#step-10e--koreksi-tipografi-powerpoint) mempertahankan kode 10B, termasuk spasi dalam beam. Satu kotak not bisa memuat beberapa run dengan jarak karakter berbeda untuk menyambung `z`, `x` dan `c`. Jangan meratakan pengaturan **Character Spacing** seluruh baris setelah ekspor; koreksi lokal dapat hilang. Setelah mengubah jumlah slot atau prefiks, ekspor ulang dari layout.

## Pemakaian ulang kalibrasi 11A

[API Python](src/notation_detection/pipeline.py) mengukur font lokal, membaca `assets/templates/mazmur.json` dan mengambil `native_slot_pt` dari [kalibrasi 10E](assets/templates/mazmur.calibration.json). Nilai ini dipakai saat menulis PPTX, bukan untuk mengubah kode ringkas. Notebook 10E memperbarui aset hanya bila render langsung 10D dan 10E memakai versi PowerPoint yang sama dan tidak ada halaman 10E yang perlu ditinjau. PDF manual tidak memperbarui aset. Jika renderer atau font berubah, validasi dan kalibrasi ulang sebelum menggunakan hasilnya.

## Validasi PowerPoint 9B

[Audit 9B](FLOW.md#step-9b--validasi-visual-powerpoint) memeriksa nama PostScript `Parnumation3` dan `ArialMT` dalam PDF keluaran PowerPoint, bukan sekadar nama font yang diminta dalam PPTX. Jika muncul `font`, periksa instalasi font pada perangkat ekspor. Untuk `stroke_gap`, bandingkan PNG native dengan PNG 8C dan lokasi simbol pada laporan 8D. Gunakan PPTX asli untuk mengedit kode: ekstraksi PDF tidak mempertahankan seluruh spasi.

## Penyuntingan PPTX 9A

[Ekspor 9A](FLOW.md#step-9a--ekspor-powerpoint) menyimpan satu fragmen not dalam satu kotak teks agar prefiks tetap bersama digit. Pada Selection Pane, pilih kotak berakhiran `Not` dan edit sebagai Parnumation 3 ukuran 48 pt. Lirik berada di kotak Arial 48 pt per token. Hindari kapitalisasi otomatis dan perubahan spasi. Bila lebar teks berubah, posisi kotak lain tidak ikut bergeser. Simpan salinan agar hasil penyuntingan tidak tertimpa ekspor ulang.

Pada 48 pt, langkah digit dan spasi Parnumation adalah 1229 × 48 / 2048 = 28,8046875 pt. Lebar tinta `j` sendiri sekitar 46,57 pt tetapi langkahnya nol. Di Arial, spasi 13,34 pt, `i` 10,66 pt dan `m` 39,98 pt. Jadi jangan menyalin jumlah spasi not ke lirik. Gunakan pusat slot untuk not, lalu ukur lebar segmen lirik sebelum memosisikannya. Sisakan ruang di atas dan bawah baseline untuk tinta yang melampaui metrik baris, terutama triol dan lengkungan.

`fsType` Parnumation bernilai 4 (Preview & Print), bukan izin embedding untuk penyuntingan. Arial yang diukur bernilai 8 (Editable). Untuk PPTX yang bisa diedit, rencanakan instalasi font pada perangkat tujuan dan periksa lisensi sebelum mendistribusikan font. Notebook tidak menyematkan atau menyalin Arial.

## Referensi

- [Panduan Parnumation 3.0 oleh Rikardo Ladesman Lumban Tobing, hlm. 6–9](https://id.scribd.com/document/322419246/Parnumation-3-0-User-Guide-pdf)
- [Tabel pengetikan Reza Ginandha Sakti](https://rezasakti.blogspot.com/2016/07/cara-menulis-notasi-dengan-parnumation.html)
- [Ramadhani dan Raharjo, tabel 1–8](https://jurnal.uns.ac.id/icalc/article/download/16060/12904)
