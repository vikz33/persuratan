"use strict";
// Menu di pojok kanan bar atas (Monum, Data KB, Pembetulan): konseptor, penanda tangan, pengaturan, gelap/terang.
// Konseptor dan daftar pejabat dipakai bersama; pejabat yang dipilih diingat per menu.
const petugas = (() => {
  const LABEL = { nama: "Nama", jabatan: "Jabatan", nip: "NIP" };
  const buat = (tag, attr = {}, ...anak) => {
    const e = Object.assign(document.createElement(tag), attr);
    e.append(...anak);
    return e;
  };
  const ikon = (nama, judul, klik, attr = {}) => {
    const t = buat("button", { type: "button", className: "ikon-saja", title: judul, ariaLabel: judul, onclick: klik, ...attr });
    t.dataset.ikon = nama;
    return t;
  };
  const tombolTeks = (teks, klik, attr = {}) => buat("button", { type: "button", className: "polos", textContent: teks, onclick: klik, ...attr });
  let kartu, data = { konseptor: {}, pejabat: [], pilihan: {} }, muatData;
  const tombol = ikon("orang", "Penanda tangan", null, { id: "tombol_akun" });
  const isi = buat("div");
  const kaki = buat("div", { className: "kaki-akun" });
  const menu = buat("div", { id: "akun", popover: "auto" }, isi, kaki);
  const terpilih = () => data.pejabat.find((p) => p.id === data.pilihan[kartu]);
  const rincian = (p) => [p.jabatan, p.nip && `NIP ${p.nip}`].filter(Boolean).join(" · ");

  async function api(url, method = "GET", isian) {
    const r = await fetch(`/api/penanda${url}`, { method, headers: isian && { "Content-Type": "application/json" }, body: isian && JSON.stringify(isian) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "Gagal menyimpan");
    data = await r.json();
    gambar();
  }
  const ambil = () => (muatData = api("").catch(() => {}));
  // Menjalankan perubahan lalu menggambar ulang; galat ditampilkan apa adanya.
  const ubah = async (janji) => { try { await janji; tampil(); } catch (e) { alert(e.message); } };

  function form(awal, simpan, batal, teksSimpan = "Simpan") {
    const bidang = Object.entries(LABEL).map(([k, label]) => [k, label, buat("input", { value: awal[k] || "" })]);
    const galat = buat("p", { className: "catatan-gagal", hidden: true });
    const f = buat("form", {}, ...bidang.map(([, label, input]) => buat("label", { className: "f" }, buat("span", { textContent: label }), input)),
      galat, buat("div", { className: "kaki-dialog" }, batal ? tombolTeks("Batal", batal) : "", buat("button", { type: "submit", textContent: teksSimpan })));
    f.onsubmit = async (e) => {
      e.preventDefault();
      try { await simpan(Object.fromEntries(bidang.map(([k, , input]) => [k, input.value.trim()]))); }
      catch (x) { galat.textContent = x.message; galat.hidden = false; }
    };
    return f;
  }
  function gambar() {
    const p = terpilih();
    tombol.classList.toggle("belum", !p);
    tombol.title = tombol.ariaLabel = p ? `Penanda tangan: ${p.nama}` : "Penanda tangan belum dipilih";
  }

  // ---------- menu ----------
  const bagian = (judul, ...anak) => buat("section", {}, buat("h3", { textContent: judul }), ...anak);
  const orang = (p, ...aksi) => buat("div", { className: "identitas" },
    buat("span", {}, buat("strong", { textContent: p.nama || "Belum diisi" }), buat("small", { textContent: rincian(p) })), ...aksi);
  function barisPejabat(p) {
    const pakai = p.id === data.pilihan[kartu];
    const pilih = buat("button", { type: "button", className: "pilih-pejabat", title: pakai ? "Dipakai di menu ini (klik untuk melepas)" : "Pakai di menu ini",
      onclick: () => ubah(api(`/pilih/${kartu}`, "PUT", { id: pakai ? "" : p.id })) },
      buat("strong", { textContent: p.nama }), buat("small", { textContent: rincian(p) }));
    pilih.setAttribute("aria-pressed", pakai);
    if (pakai) pilih.firstChild.append(buat("em", { textContent: "Dipakai" }));
    return buat("div", { className: "identitas" }, pilih,
      ikon("edit", "Ubah pejabat", () => tampil(p.id)),
      ikon("sampah", "Hapus dari daftar", () => confirm(`Hapus ${p.nama} dari daftar pejabat?`) && ubah(api(`/pejabat/${p.id}`, "DELETE")), { className: "ikon-saja hapus-petugas" }));
  }
  // sunting: "konseptor", "baru", id pejabat, atau kosong (tampilan daftar)
  function tampil(sunting = "") {
    const simpan = (url, method, tambahan = {}) => async (v) => { await api(url, method, { ...v, ...tambahan }); tampil(); };
    if (sunting === "konseptor") {
      isi.replaceChildren(bagian("Konseptor", form(data.konseptor, simpan("/konseptor", "PUT"), () => tampil())));
    } else if (sunting) {
      const p = data.pejabat.find((x) => x.id === sunting);
      isi.replaceChildren(bagian("Penanda tangan", form(p || {},
        p ? simpan(`/pejabat/${p.id}`, "PUT") : simpan("/pejabat", "POST", { kartu }), () => tampil())));
    } else {
      isi.replaceChildren(
        bagian("Konseptor", orang(data.konseptor, ikon("edit", "Ubah konseptor", () => tampil("konseptor")))),
        bagian("Penanda tangan", buat("div", { className: "daftar-pejabat" }, ...data.pejabat.map(barisPejabat)),
          tombolTeks("Tambah pejabat", () => tampil("baru"), { id: "tambah_pejabat" })));
      isi.querySelector("#tambah_pejabat").dataset.ikon = "tambah";
    }
    if (sunting) isi.querySelector("input").focus();
  }

  // ---------- saat dokumen akan dibuat ----------
  // Belum ada pejabat terpilih: pilih (atau tambah) dulu. true = lanjut, false = batal.
  function pilihDulu() {
    return new Promise((selesai) => {
      let hasil = false;
      const d = buat("dialog", { className: "kecil" }), wadah = buat("div");
      const lanjut = () => { hasil = true; d.close(); };
      const tanpa = () => tombolTeks("Lanjut tanpa nama", lanjut);
      function daftar() {
        if (!data.pejabat.length) return tambah();
        let id = "";
        const pakai = buat("button", { type: "button", textContent: "Pakai dan lanjut", disabled: true,
          onclick: async () => { try { await api(`/pilih/${kartu}`, "PUT", { id }); lanjut(); } catch (e) { alert(e.message); } } });
        wadah.replaceChildren(
          ...data.pejabat.map((p) => buat("label", { className: "pilihan" },
            buat("input", { type: "radio", name: "pejabat", onchange: () => { id = p.id; pakai.disabled = false; } }),
            buat("span", {}, buat("strong", { textContent: p.nama }), buat("small", { textContent: rincian(p) })))),
          tombolTeks("Tambah pejabat", tambah),
          buat("div", { className: "kaki-dialog" }, tombolTeks("Batal", () => d.close()), buat("span", { className: "deret" }, tanpa(), pakai)));
      }
      function tambah() {
        wadah.replaceChildren(form({}, async (v) => { await api("/pejabat", "POST", { ...v, kartu }); lanjut(); },
          data.pejabat.length ? daftar : () => d.close(), "Simpan dan lanjut"), buat("p", { className: "tanpa-nama" }, tanpa()));
      }
      d.append(buat("h2", { textContent: "Pilih penanda tangan" }), wadah);
      d.onclose = () => { d.remove(); selesai(hasil); };
      document.body.append(d);
      daftar();
      d.showModal();
    });
  }

  // Jendela tambah pejabat dari pratinjau; yang baru langsung dipakai menu ini.
  function tambahCepat() {
    return new Promise((selesai) => {
      let hasil = false;
      const d = buat("dialog", { className: "kecil" });
      d.append(buat("h2", { textContent: "Tambah pejabat" }),
        form({}, async (v) => { await api("/pejabat", "POST", { ...v, kartu }); hasil = true; d.close(); }, () => d.close(), "Simpan dan pakai"));
      d.onclose = () => { d.remove(); selesai(hasil); };
      document.body.append(d);
      d.showModal();
    });
  }
  // Baris "Penanda tangan: [..]". sesudah() dipanggil setiap pilihan berganti.
  function pemilih(sesudah) {
    const pilih = buat("select", { ariaLabel: "Penanda tangan" });
    const isiPilihan = () => {
      pilih.replaceChildren(new Option("Tanpa nama", ""),
        ...data.pejabat.map((p) => new Option(p.jabatan ? `${p.nama} - ${p.jabatan}` : p.nama, p.id)),
        new Option("+ Tambah pejabat", "+"));
      pilih.value = terpilih()?.id || "";
    };
    pilih.onchange = async () => {
      pilih.disabled = true;
      try {
        if (pilih.value === "+") { if (!await tambahCepat()) return; }
        else await api(`/pilih/${kartu}`, "PUT", { id: pilih.value });
        await sesudah();
      } catch (e) { alert(e.message); }
      finally { isiPilihan(); pilih.disabled = false; }
    };
    isiPilihan();
    return buat("label", { className: "ganti-ttd" }, "Penanda tangan", pilih);
  }

  // popovertarget: klik ikon sekali buka, sekali lagi tutup; klik di luar atau Esc juga menutup.
  tombol.popoverTargetElement = menu;
  menu.addEventListener("beforetoggle", (e) => {
    if (e.newState !== "open") return;
    tampil();
    ambil().then(() => { if (!isi.querySelector("form")) tampil(); });
    const k = tombol.getBoundingClientRect();
    menu.style.top = `${k.bottom + 6}px`;
    menu.style.right = `${Math.max(8, document.documentElement.clientWidth - k.right)}px`;
  });

  return {
    pemilih,
    pasang(nama) {
      kartu = nama;
      // Dijalankan setelah tema.js: tombol gelap/terang (dan pengaturan bila ada) dipindah ke dalam menu.
      const taruh = () => {
        for (const id of ["buka_setel", "tombol_tema"]) {
          const t = document.getElementById(id);
          if (t) kaki.append(buat("span", {}, t));
        }
        document.getElementById("buka_setel")?.addEventListener("click", () => menu.hidePopover());
        document.querySelector("header .kanan").append(tombol);
        document.body.append(menu);
        gambar();
      };
      if (document.readyState === "loading") addEventListener("DOMContentLoaded", taruh); else taruh();
      ambil();
    },
    // Dipanggil sebelum membuat dokumen bertanda tangan. perlu = isian yang tercetak di dokumen itu.
    async siap(perlu = ["nama", "jabatan"]) {
      await muatData;
      await ambil();
      if (!terpilih()) return pilihDulu();
      const kurang = perlu.filter((k) => !terpilih()[k]).map((k) => LABEL[k]);
      return !kurang.length || confirm(`${kurang.join(" dan ")} penanda tangan belum diisi. Tetap lanjut?`);
    },
  };
})();
