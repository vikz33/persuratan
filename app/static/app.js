"use strict";
const $ = (s) => document.querySelector(s);
let id = null, data = null, isian = null, aktif = null, jenis = [], antrean = Promise.resolve(), tunda;

async function api(url, opsi = {}) {
  if (opsi.json !== undefined) {
    opsi.body = JSON.stringify(opsi.json);
    opsi.headers = { "Content-Type": "application/json" };
  }
  const r = await fetch(url, opsi);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}
const status = (t) => ($("#status").textContent = $("#status").title = t);
const el = (tag, attr = {}, ...anak) => {
  const e = Object.assign(document.createElement(tag), attr);
  e.append(...anak);
  return e;
};

let ai = { aktif: false }, sibukAi = false;
function tombolAi() {
  const b = $("#ai");
  b.hidden = !ai.aktif;
  b.disabled = !id || !ai.siap || sibukAi;
  b.title = !ai.siap ? ai.alasan : !id ? "Unggah atau pilih surat dulu" : "Isi bagian yang masih kosong";
}
function tombolDraf() {
  const b = $("#ai_analisis");
  if (!b) return;
  b.hidden = !ai.aktif;
  b.disabled = !ai.siap;
  b.title = ai.siap ? "Draf dari isian di atas; periksa dan edit" : ai.alasan;
}
const muatAi = async () => { ai = await api("/api/ai"); tombolAi(); tombolDraf(); };
const izinAi = (apa) => ai.cara !== "api" || confirm(`${apa} akan DIKIRIM ke ${ai.penerima} di internet.\nPastikan sudah ada izin. Lanjutkan?`);
async function drafAnalisis() {
  if (isian.analisis && !confirm("Analisis sudah terisi. Ganti dengan draf AI?")) return;
  if (!izinAi("Isian surat ini")) return;
  await simpanSekarang();
  const tujuan = id, b = $("#ai_analisis");
  b.disabled = true;
  status("AI menyusun draf analisis…");
  try {
    const r = await api(`/api/berkas/${tujuan}/ai-analisis`, { method: "POST", json: { setuju: ai.cara === "api" } });
    if (id !== tujuan) return;
    isian.analisis = r.teks;
    isian._ai = [...new Set([...(isian._ai || []), "analisis"])];
    gambarForm();
    await simpanSekarang();
    status("Draf analisis dibuat. Periksa dan edit sebelum dipakai.");
  } catch (e) {
    status(e.message);
  } finally {
    tombolDraf();
  }
}
// Penanda "diisi AI" hilang begitu isiannya diubah pemeriksa.
function lepasTanda(kunci, wadah) {
  if (!isian._ai?.includes(kunci)) return;
  isian._ai = isian._ai.filter((k) => k !== kunci);
  wadah.classList.remove("dari-ai");
  simpan();
}
const dariAi = (kunci) => (isian._ai?.includes(kunci) ? " dari-ai" : "");

function simpan() {
  clearTimeout(tunda);
  tunda = setTimeout(simpanSekarang, 600);
}
function simpanSekarang() {
  clearTimeout(tunda);
  if (!id) return antrean;
  const tujuan = id, salinan = JSON.parse(JSON.stringify(isian));
  antrean = antrean.then(() => api(`/api/berkas/${tujuan}`, { method: "PUT", json: salinan }))
    .then(() => status("Tersimpan"), (e) => status("Gagal menyimpan: " + e.message));
  return antrean;
}

function kontrol(obj, kunci, tag = "input", pilihan) {
  const k = el(tag);
  if (pilihan) for (const [v, t] of pilihan) k.append(el("option", { value: v }, t));
  k.value = obj[kunci] || "";
  const tandai = () => k.parentElement?.classList.toggle("merah", !k.value);
  k.addEventListener("input", () => { obj[kunci] = k.value; tandai(); simpan(); });
  if (!pilihan) k.addEventListener("focus", () => (aktif = k));
  return k;
}
function kolom(label, kunci, tag, pilihan) {
  const k = kontrol(isian, kunci, tag, pilihan);
  const wadah = el("label", { className: "f" + (k.value ? "" : " merah") + dariAi(kunci) }, el("span", {}, label), k);
  k.addEventListener("input", () => lepasTanda(kunci, wadah));
  return wadah;
}
function daftar(kunci, bidang) {
  const wadah = el("div", { className: dariAi(kunci).trim() });
  wadah.addEventListener("input", () => lepasTanda(kunci, wadah));
  const gambar = () => {
    wadah.replaceChildren();
    isian[kunci].forEach((item, i) => {
      const baris = el("div", { className: "baris" });
      for (const [b, ph, tag] of bidang) {
        const obj = b ? item : isian[kunci];
        const k = kontrol(obj, b || i, tag);
        k.placeholder = ph;
        baris.append(k);
      }
      baris.append(el("button", { type: "button", className: "ikon-saja", title: "Hapus baris", ariaLabel: "Hapus baris", onclick: () => { isian[kunci].splice(i, 1); gambar(); simpan(); } }));
      baris.lastChild.dataset.ikon = "x";
      wadah.append(baris);
    });
    wadah.append(el("button", { type: "button", className: "polos", onclick: () => { isian[kunci].push(bidang[0][0] ? {} : ""); gambar(); } }, "Tambah"));
    wadah.lastChild.dataset.ikon = "tambah";
  };
  gambar();
  return wadah;
}

function gambarForm() {
  for (const k of ["perubahan", "kronologi", "dokumen"]) isian[k] ||= [];
  const yaTidak = [["", "— belum dinilai —"], ["ya", "Ada / Sesuai"], ["tidak", "Tidak"]];
  const foto = el("input", { type: "file", accept: "image/jpeg,image/png", multiple: true });
  const jumlah = el("span", {}, `${data.foto.length} foto `);
  const segarkan = async () => { data.foto = (await api(`/api/berkas/${id}`)).foto; jumlah.textContent = `${data.foto.length} foto `; };
  foto.onchange = async () => {
    try {
      for (const f of foto.files) {
        const fd = new FormData(); fd.append("foto", f);
        await api(`/api/berkas/${id}/foto`, { method: "POST", body: fd });
      }
    } catch (e) { alert(e.message); }
    foto.value = ""; segarkan();
  };
  const h = (t) => el("h2", {}, t);
  $("#form").replaceChildren(
    h("Surat"),
    kolom("Jenis dokumen", "jenis", "select", [["", "— pilih —"], ...jenis.map((j) => [j, j])]),
    kolom("Nama perusahaan", "perusahaan"), kolom("NPWP", "npwp"),
    kolom("Nomor surat", "nomor_surat"), kolom("Tanggal surat", "tanggal_surat"),
    h("Dokumen pabean"),
    kolom("Nomor pengajuan", "nomor_aju"), kolom("Nomor pendaftaran", "nopen"), kolom("Tanggal pendaftaran", "tanggal_daftar"),
    kolom("Nomor dan tanggal SPPB", "sppb"), kolom("Pengusaha PLB/PDPLB", "pengusaha_plb"), kolom("Pemilik barang", "pemilik_barang"),
    h("Perubahan data"),
    daftar("perubahan", [["uraian", "Uraian"], ["salah", "Tertulis (salah)"], ["benar", "Seharusnya"]]),
    h("Alasan dan kronologi"),
    kolom("Alasan", "alasan", "textarea"), daftar("kronologi", [[null, "Butir kronologi", "textarea"]]),
    h("Dokumen pendukung"),
    daftar("dokumen", [[null, "Nama dokumen"]]),
    el("p", {}, jumlah, foto, el("button", { type: "button", className: "polos", onclick: async () => { await api(`/api/berkas/${id}/foto`, { method: "DELETE" }); segarkan(); } }, "Kosongkan foto")),
    h("Penilaian pemeriksa"),
    kolom("Surat permohonan disertai alasan", "cek_surat_hasil", "select", yaTidak),
    kolom("Dokumen pendukung", "cek_dukung_hasil", "select", yaTidak),
    kolom("Data CEISA dibandingkan dengan yang diajukan", "cek_ceisa_hasil", "select", yaTidak),
    kolom("Pengecekan fisik barang", "cek_fisik_hasil", "select", yaTidak),
    kolom("Berita acara wawancara", "berita_acara", "select", [["", "— belum —"], ["tolak", "Ditolak"], ["setuju", "Disetujui"], ["dalami", "Diteruskan dengan penelitian mendalam"]]),
    kolom("Catatan pemeriksaan fisik", "cek_fisik", "textarea"),
    kolom("Status CEISA 4.0 dan IT Inventory", "status_sistem", "textarea"),
    kolom("Analisis pemeriksa", "analisis", "textarea"),
    el("p", {}, el("button", { type: "button", id: "ai_analisis", className: "polos", hidden: true, onclick: drafAnalisis }, "Buat draf analisis dengan AI")),
    kolom("Kesimpulan", "kesimpulan", "select", [["", "— belum —"], ["kembali", "Dikembalikan"], ["terima", "Diteruskan, rekomendasi diterima"], ["dalami", "Diteruskan, penelitian lebih mendalam"]]),
    kolom("Tanggal analisis", "tanggal_analisis"),
  );
  $("#ai_analisis").dataset.ikon = "bintang";
  tombolDraf();
}

function isiDariPdf(teks) {
  teks = teks.replace(/^[\s:|]+/, "");
  if (!aktif || !aktif.isConnected) return status("Klik dulu kolom yang mau diisi");
  const tambah = aktif.tagName === "TEXTAREA" && aktif.value;
  aktif.value = tambah ? `${aktif.value} ${teks}` : teks;
  aktif.dispatchEvent(new Event("input"));
}

function gambarPdf() {
  $("#pdf").replaceChildren(...data.halaman.map((h, n) => {
    const wadah = el("div", { className: "halaman" }, el("img", { src: `/api/berkas/${id}/hal/${n + 1}`, alt: `Halaman ${n + 1}` }));
    let awal, kotak;
    const titik = (e) => { const r = wadah.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; };
    wadah.onpointerdown = (e) => { e.preventDefault(); wadah.setPointerCapture(e.pointerId); awal = titik(e); kotak = el("div", { className: "kotak" }); wadah.append(kotak); };
    wadah.onpointermove = (e) => {
      if (!awal) return;
      const [x, y] = titik(e);
      Object.assign(kotak.style, { left: Math.min(x, awal[0]) * 100 + "%", top: Math.min(y, awal[1]) * 100 + "%", width: Math.abs(x - awal[0]) * 100 + "%", height: Math.abs(y - awal[1]) * 100 + "%" });
    };
    wadah.onpointercancel = () => { awal = null; kotak?.remove(); };
    wadah.onpointerup = (e) => {
      if (!awal) return;
      const [x, y] = titik(e);
      const x0 = Math.min(x, awal[0]) * h.lebar, x1 = Math.max(x, awal[0]) * h.lebar;
      const y0 = Math.min(y, awal[1]) * h.tinggi, y1 = Math.max(y, awal[1]) * h.tinggi;
      const klik = x1 - x0 < 8 && y1 - y0 < 8;
      const kata = h.kata.filter((k) => {
        if (klik) return x0 >= k.x && x0 <= k.x + k.w && y0 >= k.y && y0 <= k.y + k.h;
        const cx = k.x + k.w / 2, cy = k.y + k.h / 2;
        return cx >= x0 && cx <= x1 && cy >= y0 && cy <= y1;
      });
      awal = null; kotak.remove();
      // urutkan per baris, lalu kiri ke kanan
      kata.sort((a, b) => a.y + a.h / 2 - (b.y + b.h / 2));
      const baris = [];
      for (const k of kata) {
        const t = baris.at(-1);
        if (t && Math.abs(k.y + k.h / 2 - (t[0].y + t[0].h / 2)) < t[0].h * 0.7) t.push(k);
        else baris.push([k]);
      }
      if (kata.length) isiDariPdf(baris.map((b) => b.sort((a, c) => a.x - c.x).map((k) => k.t).join(" ")).join(" "));
    };
    return wadah;
  }));
}

async function buka(baru) {
  await simpanSekarang();
  const d = await api(`/api/berkas/${baru}`);
  id = baru; data = d; isian = d.isian; aktif = null;
  gambarPdf(); gambarForm();
  $("#form").hidden = false; $("#unduh").disabled = $("#hapus").disabled = false;
  $("#riwayat").value = id;
  await muatAi();
}
async function muatRiwayat() {
  const semua = await api("/api/berkas");
  $("#riwayat").replaceChildren(el("option", { value: "" }, "Riwayat berkas…"),
    ...semua.map((b) => el("option", { value: b.id }, `${b.dibuat.slice(0, 10)} · ${b.perusahaan || "?"} · ${b.nomor}`)));
  if (id) $("#riwayat").value = id;
}

$("#unggah").onchange = async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  status("Membaca surat… (bisa sampai satu menit)");
  try {
    const fd = new FormData(); fd.append("pdf", f);
    const r = await api("/api/berkas", { method: "POST", body: fd });
    await buka(r.id); await muatRiwayat();
    status("Selesai. Periksa setiap isian dengan suratnya.");
  } catch (err) { status(err.message); }
};
$("#ai").onclick = async () => {
  if (!izinAi("Isi surat ini")) return;
  await simpanSekarang();
  const tujuan = id;
  sibukAi = true; tombolAi();
  status(ai.cara === "api" ? "AI membaca surat…" : "AI lokal membaca surat… (bisa beberapa menit)");
  try {
    const r = await api(`/api/berkas/${tujuan}/ai`, { method: "POST", json: { setuju: ai.cara === "api" } });
    if (id !== tujuan) return status("Surat diganti; hasil AI tidak dipakai.");
    const terisi = Object.keys(r.usulan).filter((k) => !isian[k]?.length);
    for (const k of terisi) isian[k] = r.usulan[k];
    isian._ai = [...new Set([...(isian._ai || []), ...terisi])];
    gambarForm();
    await simpanSekarang();
    const tolak = r.ditolak.length ? ` ${r.ditolak.length} isian dibuang karena tidak ada di surat.` : "";
    status((terisi.length ? `${terisi.length} bagian diisi AI (ditandai ungu). Periksa dengan suratnya.` : "Tidak ada tambahan dari AI.") + tolak);
  } catch (e) {
    status(e.message);
  } finally {
    sibukAi = false; tombolAi();
  }
};
$("#riwayat").onchange = (e) => e.target.value && buka(e.target.value);
$("#hapus").onclick = async () => {
  if (!confirm("Hapus berkas ini beserta PDF dan fotonya? Tidak bisa dikembalikan.")) return;
  clearTimeout(tunda);
  await antrean;
  await api(`/api/berkas/${id}`, { method: "DELETE" });
  id = null; location.reload();
};
petugas.pasang("pembetulan");
let bisaPdf = false;
const NAMA_UNDUH = { word: "Word", pdf: "PDF" };
async function unduh(jenisFile) {
  status(`Menyusun ${NAMA_UNDUH[jenisFile]}…`);
  try {
    const r = await fetch(`/api/berkas/${id}/${jenisFile}`);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const nama = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition"))[1];
    const a = el("a", { href: URL.createObjectURL(await r.blob()), download: nama });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    status(`${nama} diunduh.`);
  } catch (e) { status(e.message); }
}
// selama masih ada tanda merah, PDF dikunci
async function halamanPratinjau() {
  const r = await api(`/api/berkas/${id}/pratinjau`);
  if (!r.belum.length) return { halaman: r.halaman };
  return { halaman: r.halaman, kunci: ["Unduh PDF"], catatan: `PDF terkunci. Masih merah: ${r.belum.join(", ")}.` };
}
$("#unduh").onclick = async () => {
  if (!await petugas.siap()) return;
  await simpanSekarang();
  if (!bisaPdf) return unduh("word"); // tanpa Word/LibreOffice: tidak ada pratinjau
  const b = $("#unduh");
  b.disabled = true;
  status("Menyusun pratinjau…");
  const word = ["Unduh Word", () => unduh("word")];
  try {
    const halaman = await halamanPratinjau();
    status("");
    tampilPratinjau("Lembar analisis", halaman, [word, ["Unduh PDF", () => unduh("pdf")]],
      "Huruf dan pindah halaman bisa sedikit berbeda dari Microsoft Word.", halamanPratinjau);
  } catch (e) {
    status("");
    tampilPratinjau("Lembar analisis", [], [word], `Pratinjau tidak bisa dibuat: ${e.message}`);
  } finally { b.disabled = false; }
};

(async () => {
  const info = await api("/api/info");
  jenis = info.jenis;
  bisaPdf = info.pdf;
  if (bisaPdf) { $("#unduh").textContent = "Pratinjau"; $("#unduh").dataset.ikon = "mata"; }
  muatRiwayat();
  muatAi();
})();
