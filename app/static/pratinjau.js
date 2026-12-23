"use strict";
// Jendela pratinjau: gambar halaman + tombol unduh. tombol = [[teks, fungsi], ...]
function tampilPratinjau(judul, gambar, tombol, catatan = "") {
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
  gambar.forEach((src, i) => isi.append(buat("img", { src, alt: `Halaman ${i + 1}` })));
  d.append(buat("h2", { textContent: judul }), buat("p", { className: "redup", textContent: catatan }), isi, kaki);
  d.onclose = () => d.remove();
  document.body.append(d);
  d.showModal();
}
