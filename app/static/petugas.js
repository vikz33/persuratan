"use strict";
// Data petugas: tombol kecil di pojok kanan bar atas (Monum, Data KB, Pembetulan). Datanya satu untuk semua menu.
const petugas = (() => {
  const buat = (tag, attr = {}, ...anak) => {
    const e = Object.assign(document.createElement(tag), attr);
    e.append(...anak);
    return e;
  };
  let p = {}, opsi = { nip: false, sesudah: () => {} }, muatInfo;
  const tombol = buat("button", { type: "button", className: "tombol-petugas" });
  tombol.dataset.ikon = "orang";
  function gambar() {
    const kosong = !p.nama && !p.jabatan;
    tombol.classList.toggle("belum", kosong);
    tombol.title = kosong ? "Nama dan jabatan penanda tangan belum diisi"
      : [p.nama, p.jabatan, opsi.nip && p.nip && `NIP ${p.nip}`, "Klik untuk mengubah"].filter(Boolean).join("\n");
    tombol.replaceChildren(buat("span", { textContent: kosong ? "Isi data petugas" : p.nama || p.jabatan }));
  }
  // Janji bernilai true bila boleh lanjut (tersimpan atau dilewati), false bila dibatalkan.
  function dialog(lanjut) {
    return new Promise((selesai) => {
      let hasil = false;
      const d = buat("dialog", { className: "kecil" });
      const bidang = [["nama", "Nama petugas"], ["jabatan", "Jabatan"], ...(opsi.nip ? [["nip", "NIP"]] : [])]
        .map(([k, label]) => [k, label, buat("input", { value: p[k] || "" })]);
      const ket = buat("p", { className: "redup" }, lanjut ? "Belum lengkap. Nama ini dicetak di bagian tanda tangan dokumen."
        : "Dipakai untuk semua perusahaan dan semua menu.");
      const kanan = buat("span", { className: "deret" },
        ...(lanjut ? [buat("button", { type: "button", className: "polos", textContent: "Lewati", onclick: () => { hasil = true; d.close(); } })] : []),
        buat("button", { type: "submit", textContent: lanjut ? "Simpan dan lanjut" : "Simpan" }));
      const form = buat("form", {}, buat("h2", { textContent: "Data petugas" }), ket,
        ...bidang.map(([, label, input]) => buat("label", { className: "f" }, buat("span", { textContent: label }), input)),
        buat("div", { className: "kaki-dialog" }, buat("button", { type: "button", className: "polos", textContent: "Batal", onclick: () => d.close() }), kanan));
      form.onsubmit = async (e) => {
        e.preventDefault();
        const isi = Object.fromEntries(bidang.map(([k, , input]) => [k, input.value.trim()]));
        try {
          const r = await fetch("/api/pengaturan", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(isi) });
          if (!r.ok) throw new Error();
        } catch { ket.textContent = "Gagal menyimpan. Pastikan aplikasi masih berjalan."; return; }
        Object.assign(p, isi);
        gambar();
        hasil = true;
        d.close();
        opsi.sesudah();
      };
      d.append(form);
      d.onclose = () => { d.remove(); selesai(hasil); };
      document.body.append(d);
      d.showModal();
    });
  }
  tombol.onclick = () => dialog(false);
  return {
    pasang(o = {}) {
      Object.assign(opsi, o);
      // Setelah tombol gelap/terang (dipasang tema.js), jadi berada paling pojok kanan.
      const taruh = () => { gambar(); document.querySelector("header .kanan").append(tombol); };
      if (document.readyState === "loading") addEventListener("DOMContentLoaded", taruh); else taruh();
      muatInfo = fetch("/api/info").then((r) => r.json()).then((i) => { p = i.pejabat; gambar(); }).catch(() => {});
    },
    // Dipanggil sebelum membuat dokumen bertanda tangan.
    async siap(perlu = ["nama", "jabatan"]) {
      await muatInfo;
      return perlu.every((k) => p[k]) || dialog(true);
    },
  };
})();
