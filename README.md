# Memahami Aljabar Linear — Bahasa Indonesia

Ini adalah edisi Bahasa Indonesia (`id-ID`) yang dipelihara secara independen
dari buku David Austin, *Understanding Linear Algebra*.

## Baca dan unduh

1. **[Baca pembaca PDF Bahasa Indonesia](https://zenodo.org/records/21934141/files/00_UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_READER_2026.08.14.pdf)**
   (545 halaman).
2. **[Kutip versi persis ini](https://doi.org/10.5281/zenodo.21934141)**;
   DOI konsep untuk seluruh versi adalah
   **[10.5281/zenodo.21934140](https://doi.org/10.5281/zenodo.21934140)**.
3. **[Unduh pembaca HTML dan sumber yang dapat disunting](https://zenodo.org/records/21934141)**.
4. **[Audit keputusan terjemahan, provenance, pemeriksaan, dan hash](https://zenodo.org/records/21934141/files/UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_PROVENANCE_2026.08.14.zip)**.

Rilis GitHub `v2026.08.14` menempatkan berkas berikut sebagai artefak utama:

1. `00_UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_READER_2026.08.14.pdf`;
2. paket pembaca HTML yang dapat diakses;
3. sumber PreTeXt yang dapat disunting dan dibangun ulang;
4. paket provenance yang memuat keputusan terjemahan, koreksi sumber,
   terminologi, hak komponen, bukti negatif, log build, pemeriksaan, dan hash.

Versi pembaca ini mencakup seluruh 41 unit buku. Sumber target terdiri atas
373 berkas XML yang semuanya terurai dan mempunyai salinan pasangan identik.
Pembaca HTML terdiri atas 373 halaman HTML. Pembaca PDF terdiri atas 545
halaman dan telah diperiksa dengan perenderan seluruh halaman.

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
PDF dapat dibaca dan dirender, tetapi tidak diberi tag dan katalog PDF belum
memuat `/Lang`; karena itu PDF tidak disebut sepenuhnya aksesibel. Empat font
matematika mandiri juga tidak mempunyai peta ToUnicode lengkap sehingga
penyalinan beberapa tanda matematika dari PDF dapat terbatas.

## Membangun dari sumber

Lingkungan dipatok melalui `requirements.txt` dan workflow validasi. Dari akar
repositori, target kumulatifnya adalah:

```powershell
pretext build html-id --no-generate --clean
pretext build pdf-id --no-generate --clean
```

Paket sumber rilis menyertakan aset hasil generasi yang dibekukan agar kedua
perintah tersebut tidak mengulang generasi PreFigure. Skrip dan bukti QA
disertakan untuk pemutaran ulang terpisah.

## Koreksi

Koreksi setelah rilis dapat diintegrasikan sebagai versi baru yang tetap
menyimpan sumber, keputusan, bukti adverse, dan hash versi sebelumnya. Tidak
ada persyaratan pengesahan manusia untuk keberadaan edisi ini; tinjauan manusia
atau penutur asli dapat menjadi masukan koreksi setelah fakta.
