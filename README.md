# Memahami Aljabar Linear: terjemahan Bahasa Indonesia *Understanding Linear Algebra* karya David Austin

Terjemahan Bahasa Indonesia (`id-ID`) yang lengkap dari buku teks terbuka *Understanding Linear Algebra* karya David
Austin, dengan pembaca HTML interaktif (sel Sage yang dapat dijalankan), pembaca PDF, dan sumber PreTeXt yang dapat
disunting.

## Cara pembuatan

Terjemahan dan adaptasi dilakukan oleh AI dari sumber PreTeXt bahasa Inggris (repositori `davidaustinm/ula`, commit
`d60f8a2e7c78c1397b9690847e5a4f0d460c6bd3`). Versi 2026.08.14.1 mencakup 41 dari 41 unit buku (373 berkas XML
sumber). Pembaca PDF (543 halaman) diperiksa dengan merender seluruh halaman; pembaca HTML diperiksa untuk bahasa
dokumen, arah teks, navigasi, uraian gambar, dan ucapan semantik.

## Status

Terjemahan ini lengkap. Masih mungkin ada kesalahan; koreksi diterbitkan sebagai versi baru yang tetap menyimpan
sumber, keputusan, dan hash versi sebelumnya.

## Isi dan cara memulai

1. **[Pembaca HTML interaktif](https://kokunoyumeto.github.io/understanding-linear-algebra-id/)**. Sel Sage dapat
   disunting dan dijalankan melalui layanan SageCell; koneksi Internet diperlukan dan pekerjaan hilang ketika halaman
   dimuat ulang.
2. **[Pembaca PDF](https://github.com/KokunoYumeto/understanding-linear-algebra-id/releases/download/v2026.08.14.1/00_UNDERSTANDING_LINEAR_ALGEBRA_BAHASA_INDONESIA_READER_2026.08.14.1.pdf)**.
3. [Rilis v2026.08.14.1](https://github.com/KokunoYumeto/understanding-linear-algebra-id/releases/tag/v2026.08.14.1):
   paket HTML, sumber PreTeXt yang dapat disunting, dan paket provenance (keputusan terjemahan, koreksi sumber,
   terminologi, hak komponen, log build, pemeriksaan, dan hash). Versi ini menggantikan rilis
   [v2026.08.14](https://github.com/KokunoYumeto/understanding-linear-algebra-id/releases/tag/v2026.08.14), yang
   tetap tersedia.

Repositori ini memuat sumber PreTeXt (`project.ptx`, `src/`, `publication/`, `xsl/`, `assets/`) dan skrip
pemeriksaan (`scripts/`). Situs HTML diterbitkan dari paket HTML rilis setelah SHA-256 paket dan setiap berkasnya
diverifikasi; satu lapisan CSS hanya melebarkan dan memusatkan halaman baca di desktop.

Pembaca HTML adalah bentuk yang paling aksesibel. PDF memuat `/Lang` = `id-ID` tetapi belum diberi tag, dan empat
font matematika tidak mempunyai peta ToUnicode lengkap, sehingga penyalinan beberapa tanda matematika dari PDF dapat
terbatas. Satu pengenal klien Runestone/Jobe dari dependensi peramban dipertahankan dalam paket HTML; pengenal itu
bukan kredensial proyek.

### Membangun dari sumber

Lingkungan dipatok melalui `requirements.txt`. Dari akar salinan baru repositori di Windows:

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

Paket sumber rilis menyertakan aset hasil generasi yang dibekukan sehingga perintah tersebut tidak mengulang generasi
PreFigure. Rincian penutupan HTML ada di `scripts/HTML_ACCESSIBILITY_ID.md`. Workflow GitHub Actions memvalidasi
arsitektur Bab 1; perintah di atas adalah resep build untuk seluruh buku.

## Sumber dan atribusi

- Penulis karya asli: David Austin, *Understanding Linear Algebra*.
- Repositori sumber: [davidaustinm/ula](https://github.com/davidaustinm/ula), commit
  `d60f8a2e7c78c1397b9690847e5a4f0d460c6bd3`, tree `9453221c84efc9084f5b81fc1c67687a1a257cf6`.
- Komponen pihak ketiga dan hak masing-masing dicatat dalam paket provenance; lisensi buku tidak dipakai untuk
  komponen dengan hak yang berbeda atau tidak jelas. Edisi ini tidak diterbitkan atau didukung oleh David Austin atau
  institusi lain yang disebutkan.

## Hak

Karya asli tersedia menurut Creative Commons Attribution 4.0 International (CC BY 4.0); terjemahan dan adaptasi
edisi ini juga tersedia menurut CC BY 4.0. Lihat [LICENSE.md](LICENSE.md).
