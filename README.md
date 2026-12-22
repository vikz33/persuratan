# Persuratan

Membuat lembar analisis permohonan pembetulan dokumen dari PDF surat (BC 1.6 dan BC 2.8).

## Pakai
1. Sekali saja: `bash pasang.sh`
2. Setiap kali: `bash jalankan.sh`, lalu buka http://127.0.0.1:8765
3. Unggah PDF, periksa isian, isi penilaian, unduh Word. Yang belum diisi tercetak merah.

## Catatan
- Semua diproses di laptop. Berkas tersimpan di `data/` (jangan dibagikan).
- Belum ada login. Jangan dibuka ke jaringan sebelum login ditambahkan.
- Dasar hukum ada di `app/jenis_dokumen.json`; cocokkan dengan naskah peraturan yang berlaku.
- Template Word: `app/templates/lembar_analisis.docx`.

## Menambah AI (opsi B atau C)
Buat modul di `app/ekstraktor/` dengan fungsi `ekstrak(halaman)`, daftarkan di `PEMBACA`,
jalankan dengan `PERSURATAN_PEMBACA=nama bash jalankan.sh`. Opsi C mengirim isi surat
ke luar kantor: pastikan diizinkan.

## Windows
1. Ekstrak zip ke folder biasa (jangan dijalankan dari dalam zip).
2. Dobel klik `pasang.bat` (sekali saja, perlu internet). Kalau Python baru terpasang, dobel klik sekali lagi.
3. Dobel klik `jalankan.bat`. Jendela hitam dibiarkan terbuka selama aplikasi dipakai.

Data disimpan di folder `persuratan\data` pada PC masing-masing.

## Update dan masukan
- Tombol **Cek update** dan **Laporan / masukan** ada di halaman awal. Hanya keduanya yang memakai internet.
- Update tidak menyentuh folder `data`. File lama dicadangkan di `data/`.
- Template lembar analisis tidak ada di GitHub: minta file `lembar_analisis.docx`, lalu impor di halaman awal.
- Pemilik repo: `bash unggah.sh "apa yang berubah"`.

## Pasang dengan satu perintah
Windows, buka PowerShell:

    irm https://raw.githubusercontent.com/vikz33/persuratan/main/pasang.ps1 | iex

Ubuntu, buka Terminal:

    curl -fsSL https://raw.githubusercontent.com/vikz33/persuratan/main/pasang-online.sh | bash
