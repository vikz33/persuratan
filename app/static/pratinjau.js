"use strict";
// Jendela pratinjau: gambar halaman + tombol unduh. tombol = [[teks, fungsi], ...]
// gambar = daftar halaman, atau {halaman, catatan, kunci: [teks tombol yang dinonaktifkan]}.
// segarkan() mengembalikan hal yang sama; bila diberikan, penanda tangan bisa diganti langsung di sini.
function tampilPratinjau(judul, gambar, tombol, catatan = "", segarkan = null) {
  const buat = (tag, attr = {}) => Object.assign(document.createElement(tag), attr);
  const d = buat("dialog", { id: "pratinjau" });
  const kaki = buat("div", { className: "kaki-dialog" });
  kaki.append(buat("button", { type: "button", className: "polos", textContent: "Tutup", onclick: () => d.close() }));
  const kanan = buat("span", { className: "deret" });
  for (const [teks, klik] of tombol) {
    const t = buat("button", { type: "button", textContent: teks, onclick: klik });
    t.dataset.ikon = "unduh";
    kanan.append(t);
  }
  kaki.append(kanan);
  const isi = buat("div", { className: "lembar" });
  const keterangan = buat("p", { className: "redup", textContent: catatan });
  const lembar = (hasil) => {
    const { halaman, catatan: teks = catatan, kunci = [] } = Array.isArray(hasil) ? { halaman: hasil } : hasil;
    isi.replaceChildren(...halaman.map((src, i) => buat("img", { src, alt: `Halaman ${i + 1}` })));
    keterangan.textContent = teks;
    keterangan.className = kunci.length ? "catatan-gagal" : "redup";
    for (const t of kanan.querySelectorAll("button")) t.disabled = kunci.includes(t.textContent);
  };
  lembar(gambar);
  const ganti = segarkan ? petugas.pemilih(async () => {
    // selama gambar diperbarui, unduhan ditahan supaya isinya sama dengan yang terlihat
    const tombolUnduh = [...kanan.querySelectorAll("button")];
    const terkunci = tombolUnduh.map((t) => t.disabled);
    tombolUnduh.forEach((t) => { t.disabled = true; });
    isi.classList.add("memuat");
    try { lembar(await segarkan()); }
    catch (e) {
      isi.replaceChildren(buat("p", { className: "catatan-gagal", textContent: `Pratinjau gagal diperbarui: ${e.message}` }));
      tombolUnduh.forEach((t, i) => { t.disabled = terkunci[i]; });
    }
    finally { isi.classList.remove("memuat"); }
  }) : "";
  d.append(buat("h2", { textContent: judul }), keterangan, isi, kaki);
  kanan.prepend(ganti); // di sebelah tombol unduh
  d.onclose = () => d.remove();
  document.body.append(d);
  d.showModal();
}
