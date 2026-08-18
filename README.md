# Memahami Aljabar Linear — Bahasa Indonesia

Ini adalah edisi Bahasa Indonesia (`id-ID`) yang dipelihara secara independen
dari buku David Austin, *Understanding Linear Algebra*.

## Baca dan unduh

1. **[Baca pembaca HTML interaktif Bahasa Indonesia](https://kokunoyumeto.github.io/understanding-linear-algebra-id/)**.
   Sel Sage di dalamnya dapat disunting dan dijalankan melalui layanan
   SageCell; koneksi Internet diperlukan dan pekerjaan hilang ketika halaman
   dimuat ulang.
2. **[Baca pembaca PDF Bahasa Indonesia](https://zenodo.org/records/21935111/files/00_UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_READER_2026.08.14.1.pdf)**
   (543 halaman).
3. **[Kutip versi persis ini](https://doi.org/10.5281/zenodo.21935111)**;
   DOI konsep untuk seluruh versi adalah
   **[10.5281/zenodo.21934140](https://doi.org/10.5281/zenodo.21934140)**.
4. **[Unduh paket HTML persis dan sumber yang dapat disunting](https://zenodo.org/records/21935111)**.
5. **[Audit keputusan terjemahan, provenance, pemeriksaan, dan hash](https://zenodo.org/records/21935111/files/UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_PROVENANCE_2026.08.14.1.zip)**.

Situs interaktif diterbitkan dari paket HTML rilis `v2026.08.14.1` setelah
SHA-256 paket dan setiap berkas internal diverifikasi. Workflow Pages lalu
menambahkan satu lapisan CSS tata letak yang hanya melebarkan dan memusatkan
permukaan baca desktop; isi, matematika, interaktivitas, dan berkas rilis DOI
tetap tidak berubah.

Versi 2026.08.14.1 ini menggantikan
[versi 2026.08.14](https://doi.org/10.5281/zenodo.21934141) sambil tetap
mempertahankan versi lama tersebut sebagai rekaman yang tidak berubah.

Rilis GitHub `v2026.08.14.1` menempatkan berkas berikut sebagai artefak utama:

1. `00_UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_READER_2026.08.14.1.pdf`;
2. paket pembaca HTML yang dapat diakses;
3. sumber PreTeXt yang dapat disunting dan dibangun ulang;
4. paket provenance yang memuat keputusan terjemahan, koreksi sumber,
   terminologi, hak komponen, bukti negatif, log build, pemeriksaan, dan hash.

Versi pembaca ini mencakup seluruh 41 unit buku. Closure sumber pembaca terdiri
atas 373 berkas XML yang semuanya terurai dan mempunyai salinan pasangan identik.
Pembaca HTML terdiri atas 373 dokumen: 79 halaman pembaca tingkat atas dan 294
fragmen knowl. Pembaca PDF terdiri atas 543 halaman dan telah diperiksa dengan
perenderan seluruh halaman.

## Sumber, atribusi, dan lisensi

- Penulis karya asli: David Austin.
- Repositori sumber: `https://github.com/davidaustinm/ula`.
- Commit sumber yang dibekukan:
  `d60f8a2e7c78c1397b9690847e5a4f0d460c6bd3`.
- Tree sumber:
  `9453221c84efc9084f5b81fc1c67687a1a257cf6`.
- Lisensi karya asli: Creative Commons Attribution 4.0 International
  (CC BY 4.0).

Edisi ini merupakan terjemahan dan adaptasi berbantuan AI yang terikat pada
sumber. Edisi ini bukan terbitan resmi David Austin, Grand Valley State
University, LibreTexts, PreTeXt, atau pihak lain yang disebutkan, dan tidak
menyiratkan dukungan mereka. Disposisi khusus untuk komponen pihak ketiga
dicatat dalam paket provenance; lisensi buku tidak digunakan untuk menutupi
komponen dengan hak yang berbeda atau tidak jelas.

## Aksesibilitas dan batas klaim

Pembaca HTML adalah permukaan aksesibilitas utama dan memuat bahasa dokumen,
arah teks, navigasi, uraian gambar, serta ucapan semantik yang diperiksa.
PDF dapat dibaca dan dirender serta katalog PDF memuat `/Lang` = `id-ID`, tetapi
PDF belum diberi tag; karena itu PDF tidak disebut sepenuhnya aksesibel. Empat font
matematika mandiri juga tidak mempunyai peta ToUnicode lengkap sehingga
penyalinan beberapa tanda matematika dari PDF dapat terbatas.

Paket HTML publik tidak memuat peta sumber pengembangan atau sidecar
AppleDouble. Satu pengenal klien Runestone/Jobe yang dikirim oleh dependensi
peramban dipertahankan berdasarkan allowlist ber-hash yang tepat; pengenal itu
bukan kredensial proyek, GitHub, atau Zenodo dan nilainya tidak dicetak dalam
bukti publik.

## Membangun dari sumber

Lingkungan dipatok melalui `requirements.txt`. Dari akar salinan baru
repositori di Windows, buat lingkungan lokal dan jalankan target kumulatif
dengan interpreter yang sama:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pretext build html-id --no-generate --clean
.\.venv\Scripts\python.exe scripts/postprocess_html_accessibility_id.py
.\.venv\Scripts\python.exe scripts/postprocess_html_accessibility_id.py --check-only
.\.venv\Scripts\python.exe scripts/finalize_public_html_id.py
.\.venv\Scripts\python.exe scripts/finalize_public_html_id.py --check-only
.\.venv\Scripts\python.exe scripts/qa_html_reader_id.py
.\.venv\Scripts\python.exe -m pretext build pdf-id --no-generate --clean
```

Paket sumber rilis menyertakan aset hasil generasi yang dibekukan agar kedua
perintah tersebut tidak mengulang generasi PreFigure. Skrip dan bukti QA
disertakan untuk pemutaran ulang terpisah. Rincian penutupan HTML terdapat di
`scripts/HTML_ACCESSIBILITY_ID.md`; pemeriksaan widget aksesibilitas dilakukan
melalui DOM/teks tanpa memicu keluaran suara.

Workflow GitHub Actions saat ini memvalidasi arsitektur Bab 1; perintah di atas
adalah resep build kumulatif untuk seluruh buku.

## Koreksi

Koreksi setelah rilis dapat diintegrasikan sebagai versi baru yang tetap
menyimpan sumber, keputusan, bukti adverse, dan hash versi sebelumnya. Tidak
ada persyaratan pengesahan manusia untuk keberadaan edisi ini; tinjauan manusia
atau penutur asli dapat menjadi masukan koreksi setelah fakta.
