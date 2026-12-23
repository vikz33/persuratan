"use strict";
const $ = (s) => document.querySelector(s);
const el = (tag, attr = {}, ...anak) => {
  const e = Object.assign(document.createElement(tag), attr);
  e.append(...anak);
  return e;
};
let periode = "", pt = "", semua = [], diawasi = [], data = null, terpilih = new Set(), dibuka = [], versi = 0;

async function api(url, opsi = {}) {
  if (opsi.json !== undefined) {
    opsi.body = JSON.stringify(opsi.json);
    opsi.headers = { "Content-Type": "application/json" };
  }
  const r = await fetch(url, opsi);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r;
}
const json = async (url, opsi) => (await api(url, opsi)).json();
let jeda, tab = "";
function pesan(t, gagal) {
  const p = $("#pesan");
  (document.querySelector("dialog[open]") || document.body).append(p);
  clearTimeout(jeda);
  p.textContent = t;
  p.className = gagal ? "gagal" : "";
  p.hidden = false;
  if (!gagal) jeda = setTimeout(() => (p.hidden = true), 4000);
}
$("#pesan").onclick = () => ($("#pesan").hidden = true);
async function coba(teks, f) {
  $("#pesan").hidden = true;
  $("#sibuk span").textContent = teks;
  $("#sibuk").hidden = !!document.querySelector("dialog[open]");
  try { await f(); }
  catch (e) { pesan(e.message, true); }
  finally { if ($("#sibuk")) $("#sibuk").hidden = true; }
}
function bukaTab(nama) {
  tab = nama;
  for (const b of document.querySelectorAll("[data-tab]")) b.setAttribute("aria-selected", b.dataset.tab === nama);
  for (const x of document.querySelectorAll("[data-isi]")) x.hidden = x.dataset.isi !== nama;
}
for (const b of document.querySelectorAll("[data-tab]")) b.onclick = () => bukaTab(b.dataset.tab);
for (const z of document.querySelectorAll(".seret")) {
  const input = () => $(`#${z.dataset.untuk}`);
  if (z.dataset.untuk === "master") { z.onclick = () => input().click(); z.tabIndex = 0; }
  z.ondragover = (e) => { e.preventDefault(); z.classList.add("di-atas"); };
  z.ondragleave = () => z.classList.remove("di-atas");
  z.ondrop = (e) => {
    e.preventDefault();
    z.classList.remove("di-atas");
    input().files = e.dataTransfer.files;
    input().dispatchEvent(new Event("change"));
  };
}
const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];
const namaBulan = (p) => `${BULAN[+p.slice(5) - 1]} ${p.slice(0, 4)}`;
const basis = () => `/api/monum/kerja/${periode}/${pt}`;
function form(files, nama = "berkas") {
  const f = new FormData();
  for (const x of files) f.append(nama, x);
  return f;
}
function pilihBerkas(id, f) {
  $(id).addEventListener("change", async (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    if (files.length) await f(files);
  });
}

async function mulai(pilih) {
  const i = await json("/api/monum/info");
  diawasi = i.diawasi;
  $("#periode").replaceChildren(...i.periode.map((p) => el("option", { value: p }, namaBulan(p))));
  periode = pilih || i.periode[0] || "";
  $("#periode").value = periode;
  if (!periode) $("#s_pt").hidden = true;
  $("#s_awal").hidden = !!periode;
  $("#w_periode").hidden = !periode;
  $("#w_master").classList.toggle("polos", !!periode); // menonjol hanya saat belum ada master
  if (!periode) return;
  semua = await json(`/api/monum/perusahaan/${periode}`);
  $("#semua_pt").replaceChildren(...semua.map((p) => el("option", { value: p.nama })));
  gambarPt();
  await muat();
}
// Dua tampilan: daftar perusahaan (pt kosong) atau ruang kerja satu perusahaan.
function gambarPt() {
  const ada = semua.some((p) => p.kunci === pt);
  if (!ada) pt = "";
  $("#s_pt").hidden = !periode || !!pt;
  $("#bilah_pt").hidden = !pt;
  if (!pt) return;
  $("#pilih_pt").replaceChildren(...[...new Set([...diawasi, pt])].filter((k) => semua.some((p) => p.kunci === k))
    .map((k) => el("option", { value: k }, semua.find((p) => p.kunci === k).nama)));
  $("#pilih_pt").value = pt;
}
function bukaPt(kunci) {
  pt = kunci;
  $("#nomor").value = "";
  gambarPt();
  coba("Memadankan…", muat);
}
$("#pilih_pt").onchange = (e) => bukaPt(e.target.value);
$("#ke_daftar").onclick = () => { pt = ""; gambarPt(); coba("Memuat…", muat); };

async function muat() {
  await muatSemua();
  $("#kerja").hidden = !pt || !semua.some((p) => p.kunci === pt);
  if ($("#kerja").hidden) return;
  const tujuan = basis(), d = await json(tujuan);
  if (tujuan !== basis()) return;
  data = d;
  ai = await json("/api/ai").catch(() => ({ aktif: false }));
  tombolAi();
  versi++;
  terpilih.clear();
  $("#berkas").replaceChildren(data.berkas.length ? el("table", { style: "margin-top:12px" }, ...data.berkas.map((b) => el("tr", {},
    el("td", {}, b.nama), el("td", {}, b.pt), el("td", { className: "angka" }, `${b.baris} baris`),
    el("td", {}, el("button", { className: "polos", title: "Hapus file", onclick: () => coba("Menghapus…", async () => {
      await api(`${basis()}/it?nama=${encodeURIComponent(b.nama)}`, { method: "DELETE" });
      await muat();
    }) }, "Hapus"))))) : "");
  $("#v_kosong").hidden = data.berkas.length > 0;
  $("#v_isi").hidden = !data.berkas.length;
  gambarRingkas();
  const jenis = $("#saring").value;
  $("#saring").replaceChildren(el("option", { value: "" }, "Semua"),
    el("option", { value: "belum" }, "Belum diverifikasi"),
    ...Object.entries(NAMA_HASIL).map(([v, t]) => el("option", { value: `status:${v}` }, `Status: ${t}`)),
    ...[...new Set(data.dok.flatMap((d) => d.masalah.length ? d.masalah : ["Cek uraian"]))].map((m) => el("option", { value: m }, m)));
  $("#saring").value = [...$("#saring").options].some((o) => o.value === jenis) ? jenis : "";
  gambarDaftar();
  $("#st_template").textContent = data.template ? "✓ Template tersimpan di komputer ini" : "Belum ada template untuk perusahaan ini.";
  $("#t_template").textContent = data.template ? "Ganti template" : "Unggah template Word";
  $("#f1").hidden = $("#f2").hidden = !data.template;
  isiForm();
  $("#salin").hidden = !data.lalu || !data.template;
  $("#salin").textContent = data.lalu ? `Salin isian ${namaBulan(data.lalu)}` : "";
  gambarFoto();
  gambarLangkah();
  bukaTab(tab && kunciTab === basis() ? tab : data.berkas.length ? "verifikasi" : "it");
  kunciTab = basis();
}
let kunciTab = "";
let ai = { aktif: false };
const NAMA_AI = { sama: "AI: beda bahasa saja", beda: "AI: barang berbeda?", ragu: "AI: belum pasti" };
function tombolAi() {
  $("#baris_ai").hidden = !ai.aktif;
  for (const b of [...document.querySelectorAll("#baris_ai button"), $("#f_ai")]) {
    b.disabled = !ai.siap;
    b.title = ai.siap ? "AI hanya memberi saran atau draf" : ai.alasan;
  }
  $("#f_ai").hidden = !ai.aktif;
}
const izinAi = (apa) => ai.cara !== "api" || confirm(`${apa} akan DIKIRIM ke ${ai.penerima} di internet.\nPastikan sudah ada izin. Lanjutkan?`);
const mintaAi = (jalur, isi = {}) => json(`${basis()}/${jalur}`, { method: "POST", json: { setuju: ai.cara === "api", ...isi } });
function drafAi(jalur, judul, apa) {
  if (!izinAi(apa)) return;
  coba("AI menyusun draf…", async () => {
    const r = await mintaAi(jalur);
    $("#d_judul").textContent = judul;
    $("#d_teks").value = r.teks;
    $("#draf").showModal();
  });
}
$("#ai_ringkas").onclick = () => drafAi("ai-ringkasan", "Ringkasan temuan", "Jumlah temuan (tanpa nama perusahaan)");
$("#ai_pesan").onclick = () => drafAi("ai-pesan", "Draf pesan konfirmasi", "Hanya jumlah dokumen yang berbeda");
$("#d_tutup").onclick = () => $("#draf").close();
$("#d_salin").onclick = async () => {
  try { await navigator.clipboard.writeText($("#d_teks").value); pesan("Disalin"); }
  catch { $("#d_teks").select(); pesan("Tekan Ctrl+C untuk menyalin", true); }
};
$("#ai_satuan").onclick = () => {
  if (!izinAi("Kode satuan")) return;
  coba("AI memeriksa satuan…", async () => {
    const { usulan } = await mintaAi("ai-satuan");
    let n = 0;
    for (const [dari, ke] of usulan)
      if (confirm(`AI menganggap "${dari}" di IT sama dengan "${ke}" di CEISA.\nSamakan untuk seterusnya, di semua perusahaan?`)) {
        await api("/api/monum/satuan", { method: "PUT", json: { dari, ke } });
        n++;
      }
    if (n) await muat();
    pesan(n ? `${n} satuan disamakan` : usulan.length ? "Tidak ada yang disamakan" : "Tidak ada satuan asing yang dikenali");
  });
};
$("#lupa_satuan").onclick = () => confirm("Lupakan semua satuan tambahan?") && coba("Menghapus…", async () => {
  await api("/api/monum/satuan", { method: "DELETE" });
  await muat();
  pesan("Satuan tambahan dilupakan");
});
$("#ai_uraian").onclick = () => {
  if (!izinAi("Uraian barang yang berbeda")) return;
  coba(ai.cara === "api" ? "AI menilai uraian…" : "AI lokal menilai uraian… (bisa beberapa menit)", async () => {
    const r = await json(`${basis()}/ai-uraian`, { method: "POST", json: { setuju: ai.cara === "api" } });
    await muat();
    pesan(r.dinilai ? `${r.dinilai} uraian dinilai AI.${r.sisa ? ` Sisa ${r.sisa}, klik lagi.` : ""}` : r.sisa ? "AI belum memberi penilaian. Coba lagi." : "Semua uraian sudah dinilai.");
  });
};

function gambarLangkah() {
  const n = data.jenis.reduce((a, j) => a + j.perlu, 0), ada = data.berkas.length > 0;
  const set = (nama, teks, kelas = "") => {
    const b = $(`[data-tab=${nama}]`);
    b.querySelector("small").textContent = teks;
    b.className = kelas;
  };
  set("it", ada ? `${data.berkas.length} file` : "Belum ada file", ada ? "beres" : "");
  set("verifikasi", !ada ? "Menunggu file IT" : n ? `${n} belum diverifikasi` : "Selesai", !ada ? "" : n ? "perlu" : "beres");
  set("umum", !data.template ? "Belum ada template" : data.isian.pelaksanaan ? "Terisi" : "Perlu diisi", data.template && data.isian.pelaksanaan ? "beres" : "");
  set("unduh", !ada ? "Belum siap" : n ? "Belum siap" : "Siap", ada && !n ? "beres" : "");
  $("#syarat").textContent = !ada ? "Unggah file IT dulu." : n ? `Masih ada ${n} dokumen yang belum diverifikasi.`
    : data.template ? "Semua siap diunduh." : "Uji petik siap. Untuk laporan lengkap, unggah template pada langkah 3.";
  const total = data.jenis.reduce((a, j) => a + j.populasi, 0), sampel = data.jenis.reduce((a, j) => a + j.diperiksa, 0);
  $("#kartu_angka").replaceChildren(...[["Dokumen dipadankan", total], ["Belum diverifikasi", n], ["Masuk sampel laporan", sampel]].map(([t, v], i) =>
    el("div", { className: i === 1 && v ? "awas" : "" }, el("strong", {}, v.toLocaleString("id-ID")), t)));
}

function gambarRingkas() {
  const t = el("table", {}, el("tr", {}, ...["Jenis", "Dok. CEISA", "Dok. IT", "Populasi", "Diperiksa", "Belum diverifikasi"].map((h, i) =>
    el("th", { className: i ? "angka" : "" }, h))));
  for (const j of data.jenis)
    t.append(el("tr", {}, el("td", {}, j.jenis), ...[j.ceisa, j.it, j.populasi, j.diperiksa, j.perlu]
      .map((v) => el("td", { className: "angka" }, String(v)))));
  $("#ringkas").replaceChildren(t);
  const n = data.jenis.reduce((a, j) => a + j.perlu, 0);
  $("#x_lengkap").disabled = $("#x_umum").disabled = !data.template || !data.berkas.length || n > 0;
  $("#x_ujipetik").disabled = !data.berkas.length || n > 0;
}

const NAMA_HASIL = { konfirmasi: "Menunggu verifikasi", sesuai: "Sesuai", catatan: "Sesuai dengan catatan", tidak: "Tidak sesuai", hold: "Hold", batal: "Batal" };
const WARNA_HASIL = { hold: "kuning", tidak: "" }; // kosong = merah
function tampil() {
  const s = $("#saring").value, c = $("#nomor").value.trim();
  return data.dok.filter((d) => d.nopen.includes(c)).filter((d) => !s || (s === "belum" ? d.wajib : s.startsWith("status:") ? d.keputusan?.hasil === s.slice(7) : (d.masalah.length ? d.masalah : ["Cek uraian"]).includes(s)));
}
// Tiap dokumen masuk satu kelompok: temuan terberat menurut urutan ini.
const KELOMPOK = ["Tidak ada di IT Inventory", "Tidak ada di CEISA", "Jumlah atau satuan berbeda", "Selisih 1000x (cek titik ribuan)",
  "Satuan beda, konversi cocok", "Tanggal berbeda", "Status CEISA: pembatalan", "Verifikasi dengan catatan", "Hold", "Cek uraian"];
const kelompok = (d) => d.keputusan?.hasil === "hold" ? "Hold" : d.keputusan?.hasil === "catatan" ? "Verifikasi dengan catatan" : KELOMPOK.find((m) => d.masalah.includes(m)) || "Cek uraian";
const terbuka = new Set(); // semua kelompok tertutup dulu
const dicari = () => $("#saring").value || $("#nomor").value.trim();
const kelihatan = () => tampil().filter((d) => dicari() || terbuka.has(kelompok(d)));
function baris(d) {
  const cek = el("input", { type: "checkbox", checked: terpilih.has(d.kunci) });
  cek.onchange = () => { terpilih[cek.checked ? "add" : "delete"](d.kunci); gambarDaftar(); };
  const k = d.keputusan;
  return el("tr", {}, el("td", {}, cek), el("td", {}, d.jenis), el("td", {}, d.nopen),
    el("td", {}, ...(d.masalah.length ? d.masalah.map((m) => el("span", { className: "tag" }, m)) : [["sesuai", "catatan", "tidak"].includes(k?.hasil) ? el("span", { className: "redup" }, "Uraian sudah diperiksa") : el("span", { className: "tag kuning" }, "Cek uraian")]),
      d.ai ? el("span", { className: "tag ungu" }, NAMA_AI[d.ai]) : ""),
    el("td", {}, k ? el("span", { className: `tag ${WARNA_HASIL[k.hasil] ?? "hijau"}` }, NAMA_HASIL[k.hasil]) : "", k?.alasan || k?.penjelasan || ""),
    el("td", {}, el("button", { className: "polos", onclick: () => buka([d]) }, "Lihat")));
}
function gambarDaftar() {
  const isi = $("#daftar"), geser = isi.closest(".gulir").scrollTop, semuanya = tampil();
  isi.replaceChildren();
  for (const nama of KELOMPOK) {
    const docs = semuanya.filter((d) => kelompok(d) === nama);
    if (!docs.length) continue;
    const tampak = !!dicari() || terbuka.has(nama), n = docs.filter((d) => terpilih.has(d.kunci)).length;
    const cek = el("input", { type: "checkbox", checked: n === docs.length, indeterminate: n > 0 && n < docs.length,
      ariaLabel: `Pilih semua: ${nama}` });
    cek.onchange = () => { for (const d of docs) terpilih[cek.checked ? "add" : "delete"](d.kunci); gambarDaftar(); };
    const belum = docs.filter((d) => d.wajib).length;
    const judul = el("button", { type: "button", className: "lipat", disabled: !!dicari(), ariaExpanded: String(tampak),
      onclick: () => { terbuka[terbuka.has(nama) ? "delete" : "add"](nama); gambarDaftar(); } },
      `${nama} (${docs.length})`);
    isi.append(el("tr", { className: "kelompok" }, el("td", {}, cek), el("td", { colSpan: 5 }, judul,
      belum ? el("span", { className: "tag" }, `${belum} belum diverifikasi`) : "")));
    if (tampak) isi.append(...docs.map(baris));
  }
  if (!isi.children.length)
    isi.append(el("tr", {}, el("td", { colSpan: 6, className: "redup" }, "Tidak ada dokumen yang cocok dengan saringan.")));
  isi.closest(".gulir").scrollTop = geser;
  tombol();
}
const tombol = () => {
  $("#konfirmasi").disabled = !terpilih.size;
  $("#konfirmasi").textContent = terpilih.size ? `Catat konfirmasi / verifikasi (${terpilih.size})…` : "Catat konfirmasi / verifikasi…";
};

const angkaId = (v) => v.toLocaleString("id-ID", { maximumFractionDigits: 4 });
const jumlahkan = (baris) => baris.reduce((a, x) => a + x[1], 0);
// Barang dikelompokkan per padanan; tiap kelompok dan tiap satuan diberi total.
function isiRincian(tabel, grup) {
  const total = (label, c, i, kelas, ubah) => {
    const s = Math.round((c - i) * 10000) / 10000, cocok = Math.abs(s) <= (ubah ? Math.max(0.02, c * 0.005) : 0.02);
    return el("tr", { className: `${kelas} ${cocok ? "pas" : "beda"}` },
      el("td", {}, label), el("td", {}, angkaId(c)),
      el("td", {}, cocok ? "Cocok" : `Selisih ${angkaId(Math.abs(s))} (${s > 0 ? "IT kurang" : "IT lebih"})`),
      el("td", {}, angkaId(i)));
  };
  const perSatuan = new Map();
  const urut = [...grup].sort((a, b) => Math.abs(b.selisih) > 0.02 ? 1 : Math.abs(a.selisih) > 0.02 ? -1 : 0);
  for (const b of urut) {
    for (let n = 0; n < Math.max(b.c.length, b.i.length); n++) {
      const c = b.c[n], i = b.i[n];
      tabel.append(el("tr", { className: n ? "" : "awal" }, ...[c?.[0] || "", c ? `${angkaId(c[1])} ${c[2]}` : "",
        i?.[0] || "", i ? `${angkaId(i[1])} ${i[2]}` : ""].map((v) => el("td", {}, v))));
      if (b.konversi[n]) tabel.lastChild.children[3].append(el("div", { className: "catatan-konversi" }, b.konversi[n]));
      if (i?.[4]) tabel.lastChild.children[2].append(el("div", { className: "catatan-ai" }, `${NAMA_AI[i[4].nilai]}${i[4].ket ? ": " + i[4].ket : ""}`));
    }
    const setara = b.setara.map(([jml, sat]) => ["", jml, sat]), ubah = b.konversi.some(Boolean);
    const sat = [...new Set([...b.c, ...setara].map((x) => x[2]))];
    for (const [sisi, baris] of [[0, b.c], [1, setara]])
      for (const x of baris) {
        const t = perSatuan.get(x[2]) || perSatuan.set(x[2], [0, 0, false]).get(x[2]);
        t[sisi] += x[1];
        t[2] ||= ubah;
      }
    if (b.c.length > 1 || b.i.length > 1 || b.selisih)
      tabel.append(total(`Total ${sat.join("/")}`, jumlahkan(b.c), jumlahkan(setara), "sub", ubah));
  }
  tabel.append(el("tr", { className: "judul" }, el("td", { colSpan: 4 }, "Total seluruh dokumen per satuan")));
  for (const [s, [c, i, ubah]] of perSatuan) tabel.append(total(s, c, i, "akhir", ubah));
}

function buka(docs) {
  dibuka = docs.map((d) => d.kunci);
  const satu = docs.length === 1 ? docs[0] : null;
  $("#k_judul").textContent = satu ? `${satu.jenis} nomor ${satu.nopen}` : `${docs.length} dokumen sekaligus`;
  const tabel = el("table", { className: "rinci" }, el("tr", {}, ...(satu ? ["Uraian CEISA", "Jumlah", "Uraian IT", "Jumlah"] : ["Jenis", "Nomor", "Masalah"]).map((h) => el("th", {}, h))));
  if (satu) isiRincian(tabel, satu.baris);
  else for (const d of docs) tabel.append(el("tr", {}, el("td", {}, d.jenis), el("td", {}, d.nopen), el("td", {}, d.masalah.join(", ") || "Cek uraian")));
  $("#k_rincian").replaceChildren(
    satu ? el("p", {}, `Tanggal CEISA: ${satu.tgl_c || "tidak ada"} · Tanggal IT: ${satu.tgl_i || "tidak ada"}`) : "", tabel);
  const jelas = satu?.keputusan?.penjelasan;
  $("#k_penjelasan").hidden = !jelas;
  $("#k_penjelasan").textContent = jelas ? `Penjelasan perusahaan: ${jelas}` : "";
  $("#k_alasan").value = satu?.keputusan?.alasan || "";
  $("#k_alasan").placeholder = "Keterangan konfirmasi / hasil verifikasi";
  const urut = urutan(), i = satu ? urut.findIndex((d) => d.kunci === satu.kunci) : -1;
  $("#k_posisi").textContent = i < 0 ? "" : `${i + 1} dari ${urut.length}`;
  $("#k_mundur").hidden = $("#k_maju").hidden = i < 0;
  $("#k_mundur").disabled = i <= 0;
  $("#k_maju").disabled = i >= urut.length - 1;
  if (!$("#kotak").open) $("#kotak").showModal();
  $("#kotak").focus(); // supaya tombol angka tidak masuk ke kotak keterangan
  $("#k_rincian").scrollTop = 0;
}
const urutan = () => KELOMPOK.flatMap((n) => tampil().filter((d) => kelompok(d) === n));
function geser(arah) {
  const urut = urutan(), d = urut[urut.findIndex((x) => x.kunci === dibuka[0]) + arah];
  if (dibuka.length === 1 && d) buka([d]);
}
$("#k_mundur").onclick = () => geser(-1);
$("#k_maju").onclick = () => geser(1);
try { $("#k_lanjut").checked = localStorage.getItem("lanjut") !== "0"; } catch { $("#k_lanjut").checked = true; }
$("#k_lanjut").onchange = (e) => { try { localStorage.setItem("lanjut", e.target.checked ? "1" : "0"); } catch {} };
$("#kotak").addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.altKey || e.metaKey || e.repeat || dibuka.length !== 1 || e.target.matches("input[type=text]")) return;
  const hasil = { 1: "sesuai", 2: "catatan", 3: "tidak", 4: "konfirmasi", 5: "hold", 6: "batal" }[e.key];
  if (hasil) { e.preventDefault(); $(`#kotak [data-h="${hasil}"]`).click(); }
  else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); geser(e.key === "ArrowLeft" ? -1 : 1); }
});
let menyimpan = false;
for (const b of document.querySelectorAll("#kotak [data-h]"))
  b.onclick = () => {
    if (menyimpan) return; // cegah klik ganda mengenai dokumen berikutnya
    if (b.dataset.h === "catatan" && !$("#k_alasan").value.trim()) {
      $("#k_alasan").placeholder = "Wajib: tulis catatannya di sini, lalu klik tombol ini lagi";
      return $("#k_alasan").focus();
    }
    menyimpan = true;
    coba("Menyimpan…", async () => {
      const lanjut = dibuka.length === 1 && b.dataset.h && $("#k_lanjut").checked;
      const urut = lanjut ? urutan().map((d) => d.kunci) : [], i = urut.indexOf(dibuka[0]);
      await api(`${basis()}/keputusan`, { method: "PUT", json: { kunci: dibuka, hasil: b.dataset.h, alasan: $("#k_alasan").value } });
      await muat();
      if (!lanjut || !$("#kotak").open) return $("#kotak").close();
      // Berikutnya yang belum diverifikasi: setelah posisi tadi, lalu dari awal.
      const sisa = [...urut.slice(i + 1), ...urut.slice(0, i)];
      const berikut = sisa.map((k) => data.dok.find((d) => d.kunci === k)).find((d) => d?.wajib && d.keputusan?.hasil !== "konfirmasi");
      if (berikut) return buka([berikut]);
      $("#kotak").close();
      pesan("Tidak ada lagi dokumen yang menunggu di daftar ini");
    }).finally(() => (menyimpan = false));
  };
$("#k_tutup").onclick = () => $("#kotak").close();
$("#konfirmasi").onclick = () => buka(data.dok.filter((d) => terpilih.has(d.kunci)));
$("#saring").onchange = $("#nomor").oninput = () => { terpilih.clear(); $("#pilih_semua").checked = false; gambarDaftar(); };
$("#pilih_semua").onchange = (e) => { terpilih = new Set(e.target.checked ? kelihatan().map((d) => d.kunci) : []); gambarDaftar(); };

const SIPP = "https://sipp.pn-jakartapusat.go.id/list_perkara/search";
// Kata kunci pencarian: dua kata pertama nama PT tanpa "PT".
function linkSipp() {
  const nama = semua.find((x) => x.kunci === pt)?.nama || "";
  const kata = nama.replace(/^\s*PT\.?\s+/i, "").trim().split(/\s+/).slice(0, 2).join(" ").toLowerCase();
  return el("a", { className: "link-sipp", href: SIPP, target: "_blank", rel: "noopener", textContent: `Buka SIPP dan salin "${kata}"`,
    onclick: () => navigator.clipboard.writeText(kata).then(
      () => pesan(`"${kata}" tersalin, tempel di kotak cari SIPP`),
      () => pesan(`Gagal menyalin, ketik manual: ${kata}`, true)) });
}
function togelSipp() {
  const t = el("input", { type: "checkbox", role: "switch", className: "togel", checked: data.sipp });
  t.onchange = () => coba("Menyimpan…", async () => {
    await api(`${basis()}/sipp`, { method: "PUT", json: { sertakan: t.checked } });
    await muat();
  });
  return el("label", { className: "pilihan" }, t, data.sipp ? "Sertakan di laporan" : "Tidak disertakan");
}
function gambarFoto() {
  let grup = "";
  $("#foto").replaceChildren(...data.gambar.flatMap((g) => {
    const n = g.n, input = el("input", { type: "file", accept: "image/png,image/jpeg", hidden: true });
    input.onchange = () => input.files[0] && coba("Mengganti gambar…", async () => {
      await api(`${basis()}/gambar/${n}`, { method: "PUT", body: form(input.files) });
      await muat();
    });
    const sipp = g.label.startsWith("Cek perkara"), mati = sipp && !data.sipp;
    const kartu = el("figure", { className: mati ? "mati" : data.salinan.foto.includes(n) ? "lama" : data.foto.includes(n) ? "baru" : "" },
      el("img", { src: `${basis()}/gambar/${n}?v=${versi}`, alt: g.label, loading: "lazy" }),
      el("figcaption", {}, data.salinan.foto.includes(n) ? "Dari bulan lalu: " + g.label : g.label),
      ...(g.ket ? [el("p", { className: "ket-kartu" }, g.ket)] : []),
      ...(sipp ? [togelSipp()] : []),
      ...(mati ? [] : [...(sipp ? [linkSipp()] : []), el("label", { className: "tombol polos" }, "Ganti", input)]));
    if (g.grup === grup) return [kartu];
    grup = g.grup;
    return [el("h3", { textContent: grup }), kartu];
  }));
}

let antre = Promise.resolve();
$("#isian").addEventListener("change", () => {
  const url = `${basis()}/isian`, isi = { kesimpulan: "", ...Object.fromEntries(new FormData($("#isian"))) };
  $("#w_nomor").hidden = isi.kesimpulan !== "3";
  antre = antre.then(() => api(url, { method: "PUT", json: isi })).then(async () => { data.isian = isi; gambarLangkah(); tandaiSalinan(); await muatSemua(); pesan("Tersimpan"); }, (e) => pesan(e.message, true));
});
$("#isian").onsubmit = (e) => e.preventDefault();
const masihSama = () => Object.entries(data.salinan.isian).filter(([k, v]) => data.isian[k] === v).map(([k]) => k);
function tandaiSalinan() {
  const sama = masihSama();
  for (const w of document.querySelectorAll("[data-rentang]"))
    for (const k of w.querySelectorAll("input")) k.classList.toggle("lama", sama.includes(w.dataset.rentang));
  $("#isian .segmen").classList.toggle("lama", sama.includes("kesimpulan"));
  $("#isian").elements.nomor_cek.classList.toggle("lama", sama.includes("nomor_cek"));
  $("#ket_salin").hidden = !sama.length && !data.salinan.foto.length;
}
// Tanggal dipilih lewat kalender, disimpan sebagai teks seperti yang tertulis di laporan.
function teksTanggal(a, b) {
  const [x, y] = [a || b, b || a].sort();
  if (!x) return "";
  const p = (v) => [+v.slice(8), BULAN[+v.slice(5, 7) - 1], v.slice(0, 4)];
  const [h1, b1, t1] = p(x), [h2, b2, t2] = p(y);
  if (x === y) return `${h1} ${b1} ${t1}`;
  if (t1 !== t2) return `${h1} ${b1} ${t1} - ${h2} ${b2} ${t2}`;
  return b1 === b2 ? `${h1} - ${h2} ${b2} ${t2}` : `${h1} ${b1} - ${h2} ${b2} ${t2}`;
}
function tanggalTeks(teks) {
  const m = /^\s*(\d{1,2})(?:\s+([A-Za-z]+))?(?:\s+(\d{4}))?(?:\s*(?:-|–|s\.d\.)\s*(\d{1,2})(?:\s+([A-Za-z]+))?(?:\s+(\d{4}))?)?\s*$/.exec(teks || "");
  if (!m) return [];
  const [, h1, b1, t1, h2, b2, t2] = m;
  const iso = (h, b, t) => {
    const n = BULAN.findIndex((x) => x.toLowerCase() === (b || "").toLowerCase()) + 1;
    return n && t ? `${t}-${String(n).padStart(2, "0")}-${h.padStart(2, "0")}` : "";
  };
  if (!h2) return [iso(h1, b1, t1)];
  return [iso(h1, b1 || b2, t1 || t2), iso(h2, b2, t2)];
}
function isiForm() {
  const f = $("#isian").elements;
  for (const k of ["pelaksanaan", "tgl_cctv", "tgl_putar", "nomor_cek"]) f[k].value = data.isian[k] || "";
  for (const r of document.querySelectorAll("#isian [name=kesimpulan]")) r.checked = r.value === data.isian.kesimpulan;
  $("#w_nomor").hidden = data.isian.kesimpulan !== "3";
  const gagal = [];
  for (const w of document.querySelectorAll("[data-rentang]")) {
    const teks = data.isian[w.dataset.rentang] || "", nilai = tanggalTeks(teks);
    w.querySelectorAll("input").forEach((k, i) => (k.value = nilai[i] || nilai[0] || ""));
    if (teks && !nilai[0]) gagal.push(teks);
  }
  $("#tertulis").textContent = gagal.length ? `Tertulis di laporan: ${gagal.join("; ")}` : "";
  tandaiSalinan();
}
for (const w of document.querySelectorAll("[data-rentang]"))
  for (const k of w.querySelectorAll("input"))
    k.onchange = () => {
      const semuaInput = [...w.querySelectorAll("input")];
      if (semuaInput.some((x) => x.value && x.value < "2000")) return; // tahun masih diketik
      $("#isian").elements[w.dataset.rentang].value = teksTanggal(semuaInput[0].value, semuaInput.at(-1).value);
    };
$("#salin").onclick = () => coba("Menyalin…", async () => {
  await antre;
  await api(`${basis()}/salin`, { method: "POST" });
  await muat();
});

// ---------- dashboard semua PT ----------
let rekap = [];
async function muatSemua() {
  const p = periode;
  const hasil = p ? await json(`/api/monum/ringkasan/${p}`) : [];
  if (p !== periode) return;
  rekap = hasil;
  $("#s_semua").hidden = !rekap.length;
  $("#zip").hidden = !rekap.length;
  $("#daftar_kosong").hidden = !!rekap.length;
  const tag = (teks, kelas) => el("span", { className: `tag ${kelas}` }, teks);
  $("#semua_isi").replaceChildren(...rekap.map((r) => el("tr",
    { className: r.ada ? "bisa-buka" : "", onclick: () => r.ada && bukaPt(r.kunci) },
    el("td", {}, el("button", { className: "nama-pt", disabled: !r.ada }, r.nama)),
    el("td", {}, !r.ada ? tag("Tidak ada di master", "kuning") : r.file ? `${r.file} file` : tag("Belum", "")),
    el("td", { className: "angka" }, r.file ? r.dok.toLocaleString("id-ID") : "-"),
    el("td", {}, !r.file ? "-" : r.belum ? tag(`${r.belum} belum`, "") : tag("Selesai", "hijau"), r.tidak ? tag(`${r.tidak} tidak sesuai`, "kuning") : "",
      r.hold ? tag(`${r.hold} hold`, "kuning") : ""),
    el("td", {}, !r.template ? tag("Belum ada template", "kuning") : r.terisi ? tag("Terisi", "hijau") : tag("Perlu diisi", "")),
    el("td", { className: "aksi-pt", onclick: (e) => e.stopPropagation() },
      tombolAksi("unduh", "Unduh", !r.unduh.length, (t) => bukaMenu(t, r.unduh.map((j) => [NAMA_UNDUH[j], () => unduhPt(r, j)]))),
      tombolAksi("sampah", "Hapus", false, (t) => bukaMenu(t, [
        ...(r.tersimpan ? [[`Hapus data ${namaBulan(periode)}`, () => hapusBulan(r)]] : []),
        ["Hapus permanen", () => hapusPermanen(r), "merah"]])),
      tombolAksi("lepas", "Lepas dari daftar", false, () => lepas(r))))));
}
const NAMA_UNDUH = { lengkap: "Laporan Monum lengkap (Word)", umum: "Monitoring umum saja (Word)", ujipetik: "Uji petik (Excel)", padanan: "Padanan (Excel)", konfirmasi: "Daftar konfirmasi (Excel)" };
function tombolAksi(ikon, judul, sembunyi, klik) {
  const t = el("button", { type: "button", className: "ikon-saja", title: judul, ariaLabel: judul });
  t.dataset.ikon = ikon;
  t.style.visibility = sembunyi ? "hidden" : "";
  t.onclick = () => klik(t);
  return t;
}
// Menu kecil di bawah tombol; popover menutup sendiri saat klik di luar atau tekan Esc.
function bukaMenu(tombol, isi) {
  const m = $("#menu");
  m.replaceChildren(...isi.map(([teks, f, kelas]) => el("button", { type: "button", className: kelas || "", onclick: () => { m.hidePopover(); f(); } }, teks)));
  letakkan(m, tombol);
}
function letakkan(m, tombol) {
  m.showPopover();
  const k = tombol.getBoundingClientRect();
  m.style.left = `${Math.max(8, k.right - m.offsetWidth)}px`;
  m.style.top = `${k.bottom + m.offsetHeight + 8 > innerHeight ? k.top - m.offsetHeight - 4 : k.bottom + 4}px`;
}
$("#tanya").onclick = (e) => letakkan($("#bantuan"), e.currentTarget);
addEventListener("scroll", () => { $("#menu").hidePopover(); $("#bantuan").hidePopover(); }, true);
const BERTANDA = ["lengkap", "ujipetik"];
const unduhPt = async (r, jenis) => (!BERTANDA.includes(jenis) || await petugas.siap()) && coba("Menyusun file…", async () => {
  await antre;
  if (jenis !== "padanan" && jenis !== "konfirmasi") {
    if (r.tidak && !confirm(`${r.nama}: ada ${r.tidak} dokumen TIDAK SESUAI. Pastikan kesimpulan laporannya sudah sesuai. Lanjut unduh?`)) return;
    if (jenis !== "umum" && r.hold && !confirm(`${r.nama}: masih ada ${r.hold} dokumen HOLD (tertulis Hold di laporan). Tetap unduh?`)) return;
    if (jenis !== "ujipetik" && r.lama && !confirm(`${r.nama}: masih ada isian atau foto bulan lalu. Tetap unduh?`)) return;
  }
  await unduh(await api(`/api/monum/kerja/${periode}/${r.kunci}/ekspor/${jenis}`));
});

for (const b of document.querySelectorAll("[data-semua]"))
  b.onclick = async () => (b.dataset.semua !== "lengkap" || await petugas.siap()) && coba("Menyusun file semua perusahaan…", async () => {
    await antre;
    const tidak = rekap.filter((r) => r.tidak);
    if (b.dataset.semua === "lengkap" && tidak.length && !confirm("Ada hasil TIDAK SESUAI di:\n" +
      tidak.map((r) => `${r.nama}: ${r.tidak} dokumen`).join("\n") + "\n\nPastikan kesimpulan laporannya sudah sesuai. Lanjut unduh?")) return;
    const tahan = rekap.filter((r) => r.hold);
    if (b.dataset.semua === "lengkap" && tahan.length && !confirm("Masih ada dokumen HOLD (tertulis Hold di laporan):\n" +
      tahan.map((r) => `${r.nama}: ${r.hold} dokumen`).join("\n") + "\n\nTetap unduh?")) return;
    const lama = rekap.filter((r) => r.lama);
    if (b.dataset.semua === "lengkap" && lama.length && !confirm("Masih ada isian atau foto bulan lalu di:\n" +
      lama.map((r) => r.nama).join("\n") + "\n\nTetap unduh?")) return;
    await unduh(await api(`/api/monum/semua/${periode}/${b.dataset.semua}`));
  });
async function unduh(r) {
  const nama = /filename="(.+)"/.exec(r.headers.get("content-disposition"))[1];
  const a = el("a", { href: URL.createObjectURL(await r.blob()), download: nama });
  a.click();
  URL.revokeObjectURL(a.href);
}

pilihBerkas("#master", ([f]) => coba("Membaca file master, bisa sampai satu menit…", async () => {
  const r = await json("/api/monum/master", { method: "POST", body: form([f]) });
  await mulai(r.periode);
  pesan(r.peringatan.length ? r.peringatan.join("\n") : "File master terbaca", r.peringatan.length > 0);
}));
pilihBerkas("#it", (files) => coba("Membaca file IT…", async () => {
  const r = await json(`${basis()}/it`, { method: "POST", body: form(files) });
  await muat();
  antreanFormat = r.periksa;
  catatan = r.pesan;
  await formatBerikut();
}));
// ---------- pemeriksaan format IT ----------
let antreanFormat = [], catatan = [], f = null;
const NAMA_BIDANG = { jenis: "Jenis dokumen", nopen: "Nomor pendaftaran", tgl: "Tanggal pendaftaran",
  uraian: "Uraian barang", uraian2: "Uraian tambahan (opsional)", jumlah: "Jumlah", satuan: "Satuan" };
const DAFTAR_JENIS = ["1.6", "2.3", "2.5", "2.6.1", "2.6.2", "2.7 IN", "2.7 OUT", "2.8", "3.0", "3.3", "4.0", "4.1", "P3BET"];

async function formatBerikut() {
  f = antreanFormat.shift();
  if (!f) {
    $("#format").close();
    await muat();
    if (data.berkas.length) bukaTab("verifikasi");
    pesan(catatan.length ? catatan.join("\n") : "File IT terbaca", catatan.length > 0);
    return;
  }
  gambarFormat(await cobaFormat(f.peta));
  if (!$("#format").open) $("#format").showModal();
}
const cobaFormat = (peta, simpan) => json(`${basis()}/format/${f.token}`, { method: "POST", json: { peta, simpan } });
function gambarFormat(r) {
  f = r;
  $("#f_judul").textContent = `Periksa format: ${r.nama}`;
  $("#f_kepala").value = r.peta.kepala + 1;
  $("#f_tinggi").value = r.peta.tinggi;
  $("#f_turun").checked = r.peta.isi_turun;
  $("#f_angka").value = r.peta.angka;
  $("#f_atas").replaceChildren(...r.atas.map((t) => el("li", {}, t || "(kosong)")));
  const pilihan = () => [el("option", { value: "" }, "— tidak ada —"), ...r.kolom.map((k, i) =>
    el("option", { value: i }, `${k.judul || "Kolom " + (i + 1)}${k.contoh ? "  (" + k.contoh + ")" : ""}`))];
  const kotak = Object.entries(NAMA_BIDANG).map(([b, nama]) => {
    const s = el("select", {}, ...pilihan());
    s.value = r.peta.kolom[b] ?? "";
    s.onchange = () => ubahFormat((p) => { if (s.value === "") delete p.kolom[b]; else p.kolom[b] = +s.value; });
    return el("label", { className: "f" }, el("span", {}, nama), s);
  });
  if (r.peta.kolom.jenis === undefined) {
    const s = el("select", {}, el("option", { value: "" }, "— pilih —"), ...DAFTAR_JENIS.map((j) => el("option", { value: j }, j === "P3BET" ? j : `BC ${j}`)));
    s.value = r.peta.jenis_tetap;
    s.onchange = () => ubahFormat((p) => (p.jenis_tetap = s.value));
    kotak.splice(1, 0, el("label", { className: "f merah" }, el("span", {}, "Jenis untuk seluruh file"), s));
  }
  $("#f_kolom").replaceChildren(...kotak);
  $("#f_hasil").textContent = r.galat || `${r.total} baris terbaca (${r.jenis.join(", ") || "tidak ada"})` +
    (r.lewat ? `, ${r.lewat} baris dilewati` : "");
  $("#f_contoh").replaceChildren(...r.contoh.map((b) => el("tr", {}, ...[b[0], b[1], b[2], b[3] || b[4], b[5].toLocaleString("id-ID"), b[6]]
    .map((v, i) => el("td", { className: i === 4 ? "angka" : "" }, String(v))))));
  $("#f_simpan").disabled = !r.total;
}
function ubahFormat(ubah) {
  const peta = structuredClone(f.peta);
  ubah(peta);
  coba("Membaca ulang…", async () => gambarFormat(await cobaFormat(peta)));
}
$("#f_ai").onclick = () => {
  if (!izinAi("Judul kolom dan beberapa contoh isinya")) return;
  coba("AI menebak kolom…", async () => {
    const { kolom } = await mintaAi(`format/${f.token}/ai`, { peta: f.peta });
    gambarFormat(await cobaFormat({ ...f.peta, kolom }));
    pesan("Kolom ditebak AI. Periksa contoh di bawah sebelum dipakai.");
  });
};
$("#f_kepala").onchange = (e) => ubahFormat((p) => (p.kepala = e.target.value - 1));
$("#f_tinggi").onchange = (e) => ubahFormat((p) => (p.tinggi = +e.target.value));
$("#f_turun").onchange = (e) => ubahFormat((p) => (p.isi_turun = e.target.checked));
$("#f_angka").onchange = (e) => ubahFormat((p) => (p.angka = e.target.value));
$("#f_simpan").onclick = () => coba("Menyimpan…", async () => {
  const r = await cobaFormat(f.peta, true);
  if (r.pesan) catatan.push(r.pesan);
  await formatBerikut();
});
$("#f_lewati").onclick = () => coba("Memuat…", async () => { catatan.push(`${f.nama}: dilewati`); await formatBerikut(); });
$("#format").addEventListener("cancel", (e) => e.preventDefault());
$("#lupa").onclick = () => confirm("Lupakan semua format IT? Upload berikutnya akan diperiksa lagi.") && coba("Menghapus…", async () => {
  await api("/api/monum/format", { method: "DELETE" });
  pesan("Format IT dilupakan");
});

pilihBerkas("#jawaban", ([file]) => coba("Membaca jawaban…", async () => {
  const r = await json(`${basis()}/jawaban`, { method: "POST", body: form([file]) });
  await muat();
  pesan(`${r.masuk} penjelasan masuk` + (r.asing ? `, ${r.asing} baris tidak cocok dengan data ini` : ""), r.asing > 0);
}));
pilihBerkas("#template", ([f]) => coba("Menyimpan template…", async () => {
  if (data.template && !confirm("Ganti template lama? Foto pengganti yang sudah diunggah akan dikosongkan.")) return;
  await api(`/api/monum/template/${pt}`, { method: "PUT", body: form([f]) });
  await muat();
}));
pilihBerkas("#pulihkan", ([f]) => coba("Memulihkan…", async () => {
  if (!confirm("Data yang sama di komputer ini akan ditimpa dengan isi cadangan. Lanjutkan?")) return;
  await api("/api/monum/cadangan", { method: "POST", body: form([f]) });
  location.reload();
}));
$("#periode").onchange = (e) => coba("Memuat…", () => mulai(e.target.value));
// Ketik nama, klik saran: langsung masuk daftar.
const cocokNama = () => {
  const q = $("#cari").value.trim().toLowerCase();
  return q ? semua.filter((x) => !diawasi.includes(x.kunci) && x.nama.toLowerCase().includes(q)).slice(0, 8) : [];
};
function gambarSaran() {
  const hasil = cocokNama(), kotak = $("#saran");
  kotak.hidden = !$("#cari").value.trim();
  kotak.replaceChildren(...(hasil.length ? hasil.map((p) => el("button", { type: "button", onclick: () => tambahPt(p.kunci) }, p.nama))
    : [el("span", { className: "redup" }, "Tidak ada di file master, atau sudah di daftar")]));
}
const tambahPt = (kunci) => coba("Menyimpan…", async () => {
  if (!diawasi.includes(kunci)) diawasi.push(kunci);
  await api("/api/monum/diawasi", { method: "PUT", json: diawasi });
  $("#cari").value = "";
  $("#saran").hidden = true;
  await muat();
  $("#cari").focus();
  $("#saran").hidden = true;
});
function bukaCari(buka) {
  $("#baris_cari").hidden = !buka;
  $("#tambah_awal").hidden = buka;
  $("#saran").hidden = true;
  $("#cari").value = "";
  if (buka) $("#cari").focus();
}
$("#buka_cari").onclick = () => bukaCari($("#baris_cari").hidden);
$("#tambah_awal").onclick = () => bukaCari(true);
$("#cari").oninput = $("#cari").onfocus = gambarSaran;
$("#cari").onkeydown = (e) => {
  if (e.key === "Escape") bukaCari(false);
  if (e.key === "Enter" && cocokNama().length === 1) tambahPt(cocokNama()[0].kunci);
};
document.addEventListener("click", (e) => { if (!e.target.closest("#baris_cari, #buka_cari, #tambah_awal")) bukaCari(false); });
const lepas = (r) => confirm(`Lepas ${r.nama} dari daftar yang diawasi?\n\nDatanya tetap tersimpan.`) && coba("Menyimpan…", async () => {
  diawasi = diawasi.filter((k) => k !== r.kunci);
  await api("/api/monum/diawasi", { method: "PUT", json: diawasi });
  await muat();
});
// Hapus permanen: satu PT (semua bulan) atau seluruh data Monum.
let sasaran = "";
function tanyaBersih(kunci, judul, ket) {
  sasaran = kunci;
  $("#h_judul").textContent = judul;
  $("#h_ket").textContent = ket;
  $("#h_cadangan").checked = true;
  $("#h_template").checked = false;
  $("#setel").close();
  $("#bersih").showModal();
}
const hapusPermanen = (r) => tanyaBersih(r.kunci, `Hapus permanen ${r.nama}?`, "File IT, status verifikasi, isian, dan foto perusahaan ini di SEMUA bulan dihapus, termasuk yang ada di tempat sampah.");
$("#hapus_semua_bawah").onclick = () => tanyaBersih("", "Hapus semua data Monum?", "Seluruh data semua perusahaan di semua bulan dihapus: file master, file IT, verifikasi, foto, daftar diawasi, dan format tersimpan.");
$("#h_batal").onclick = () => $("#bersih").close();
$("#h_ya").onclick = () => {
  const isi = { pt: sasaran, cadangan: $("#h_cadangan").checked, template: $("#h_template").checked };
  $("#bersih").close();
  coba("Menghapus…", async () => {
    await antre;
    await api("/api/monum/bersihkan", { method: "POST", json: isi });
    location.reload();
  });
};

const hapusBulan = (r) => {
  if (!confirm(`Hapus data ${r.nama} untuk ${namaBulan(periode)}?\n\nFile IT, status verifikasi, isian, dan foto bulan ini dipindahkan ke tempat sampah (bisa dipulihkan selama 30 hari). Template Word tetap tersimpan.`)) return;
  coba("Menghapus…", async () => {
    await antre;
    await api(`/api/monum/kerja/${periode}/${r.kunci}`, { method: "DELETE" });
    await muat();
    pesan(`Data ${r.nama} bulan ${namaBulan(periode)} dipindah ke tempat sampah (Pengaturan)`);
  });
};
$("#acak").onclick = () => confirm("Pilih sampel baru secara acak?") && coba("Mengacak…", async () => {
  await api(`${basis()}/acak`, { method: "POST" });
  await muat();
});
for (const jenis of ["padanan", "konfirmasi", "lengkap", "umum", "ujipetik"])
  $(`#x_${jenis}`).onclick = async () => (!BERTANDA.includes(jenis) || await petugas.siap()) && coba("Menyusun file…", async () => {
    await antre;
    const tidak = data.dok.filter((d) => d.keputusan?.hasil === "tidak");
    if (["lengkap", "umum", "ujipetik"].includes(jenis) && tidak.length && !confirm(
      `Ada ${tidak.length} dokumen dengan hasil verifikasi TIDAK SESUAI:\n` +
      tidak.slice(0, 15).map((d) => `${d.jenis} ${d.nopen}`).join("\n") + (tidak.length > 15 ? "\n…" : "") +
      "\n\nSampel acak bisa saja tidak memuatnya. Pastikan poin 8 dan kesimpulan laporan sudah sesuai. Lanjut unduh?")) return;
    const tahan = data.dok.filter((d) => d.keputusan?.hasil === "hold").length;
    if ((jenis === "lengkap" || jenis === "ujipetik") && tahan && !confirm(
      `Masih ada ${tahan} dokumen HOLD. Di laporan tertulis "Hold", bukan sesuai atau tidak. Tetap unduh?`)) return;
    if ((jenis === "lengkap" || jenis === "umum") && (masihSama().length || data.salinan.foto.length) && !confirm(
      `Masih ada ${masihSama().length} isian dan ${data.salinan.foto.length} foto yang sama dengan bulan lalu. Tetap unduh?`)) return;
    await unduh(await api(`${basis()}/ekspor/${jenis}`));
  });

// ---------- pengaturan ----------
const waktu = (t) => new Date(t).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
const butirDaftar = (judul, ket, ...aksi) => el("li", {}, el("div", {}, el("strong", {}, judul), el("span", { className: "redup" }, ket)), ...aksi);
const isiDaftar = (id, butir, kosong) => $(id).replaceChildren(...(butir.length ? butir : [el("li", { className: "redup" }, kosong)]));
const tombolKecil = (teks, f) => el("button", { type: "button", className: "polos", onclick: f }, teks);
const ISI_PANEL = {
  async cadangan() {
    isiDaftar("#l_cadangan", (await json("/api/monum/otomatis")).map((c) => butirDaftar(
      c.nama === "sebelum-pulih.zip" ? "Keadaan sebelum pemulihan terakhir" : "Cadangan otomatis",
      `${waktu(c.waktu)} · ${(c.ukuran / 1048576).toLocaleString("id-ID", { maximumFractionDigits: 1 })} MB`,
      tombolKecil("Pulihkan", () => confirm(`Kembalikan data ke keadaan ${waktu(c.waktu)}?\n\nData yang sama akan ditimpa. Keadaan sekarang disimpan dulu.`) &&
        coba("Memulihkan…", async () => { await api(`/api/monum/otomatis/${c.nama}`, { method: "POST" }); location.reload(); })))),
      "Belum ada. Cadangan pertama dibuat setelah ada data monum.");
  },
  async sampah() {
    const isi = await json("/api/monum/sampah");
    $("#kosongkan").hidden = !isi.length;
    isiDaftar("#l_sampah", isi.map((x) => butirDaftar(x.nama, `Data ${namaBulan(x.periode)} · dihapus ${waktu(x.waktu)}`,
      tombolKecil("Pulihkan", () => coba("Memulihkan…", async () => {
        await api(`/api/monum/sampah/${x.id}`, { method: "POST" });
        await ISI_PANEL.sampah();
        await muat();
        pesan(`Data ${x.nama} dipulihkan`);
      })))), "Kosong.");
  },
  async gabung() {
    isiDaftar("#l_gabung", (await json("/api/monum/gabung")).map((g) => butirDaftar(g.nama_asal, `digabung ke ${g.nama}`,
      tombolKecil("Pisahkan", () => coba("Memisahkan…", async () => {
        await api(`/api/monum/gabung/${g.asal}`, { method: "DELETE" });
        await mulai(periode);
        await ISI_PANEL.gabung();
      })))), "Belum ada penggabungan manual.");
  },
};
function bukaPanel(nama) {
  for (const b of document.querySelectorAll("[data-setel]")) b.setAttribute("aria-current", b.dataset.setel === nama);
  for (const x of document.querySelectorAll("[data-panel]")) x.hidden = x.dataset.panel !== nama;
  if (ISI_PANEL[nama]) coba("Memuat…", ISI_PANEL[nama]);
}
for (const b of document.querySelectorAll("[data-setel]")) b.onclick = () => bukaPanel(b.dataset.setel);
$("#buka_setel").onclick = () => { $("#setel").showModal(); $("#setel").focus(); bukaPanel("cadangan"); };
$("#s_tutup").onclick = () => $("#setel").close();
$("#kosongkan").onclick = () => confirm("Hapus permanen semua isi tempat sampah? Tidak bisa dikembalikan.") &&
  coba("Menghapus…", async () => { await api("/api/monum/sampah", { method: "DELETE" }); await ISI_PANEL.sampah(); });
$("#g_simpan").onclick = () => coba("Menggabungkan…", async () => {
  const [a, k] = ["#g_asal", "#g_ke"].map((id) => semua.find((x) => x.nama === $(id).value));
  if (!a || !k || a === k) throw new Error("Pilih dua nama berbeda dari daftar saran");
  if (!confirm(`Gabungkan "${a.nama}" ke "${k.nama}"?`)) return;
  await api("/api/monum/gabung", { method: "POST", json: { periode, asal: a.kunci, ke: k.kunci } });
  diawasi = (await json("/api/monum/info")).diawasi;
  if (pt === a.kunci) pt = k.kunci;
  $("#g_asal").value = $("#g_ke").value = "";
  await mulai(periode);
  await ISI_PANEL.gabung();
  pesan("Perusahaan digabung");
});
$("#matikan").onclick = () => confirm("Tutup aplikasi Persuratan?") && coba("Menutup…", async () => {
  await antre;
  await api("/api/tutup", { method: "POST" });
  document.body.replaceChildren(el("p", { className: "kosong" }, "Aplikasi sudah ditutup. Tab ini boleh ditutup."));
});

(async () => {
  petugas.pasang("monum");
  await coba("Memuat…", () => mulai());
})().catch((e) => pesan(e.message, true));

// Akurasi IT-CEISA: pilih perusahaan yang laporannya sudah siap
const akPilihan = () => [...document.querySelectorAll("#ak_daftar input:checked")].map((x) => x.value);
function akSegar() {
  const boleh = [...document.querySelectorAll("#ak_daftar input:not(:disabled)")];
  $("#ak_semua").checked = boleh.length > 0 && boleh.every((x) => x.checked);
  $("#ak_semua").disabled = !boleh.length;
  $("#ak_lihat").disabled = !akPilihan().length;
}
$("#akurasi").onclick = () => coba("Memeriksa…", async () => {
  const d = await json(`/api/monum/akurasi/${periode}`);
  $("#ak_ket").textContent = `Cluster ${d.cluster} (diubah di menu Data KB). Penanda tangan mengikuti pilihan di menu pojok kanan atas.`;
  $("#ak_daftar").replaceChildren(...d.baris.map((r) => el("label", { className: "pilihan" },
    el("input", { type: "checkbox", role: "switch", className: "togel", value: r.kunci, checked: !r.alasan, disabled: !!r.alasan, onchange: akSegar }),
    el("span", { className: r.alasan ? "redup" : "" }, r.alasan ? `${r.nama} (${r.alasan})` : r.nama))));
  akSegar();
  $("#ak").showModal();
});
$("#ak_semua").onchange = (e) => {
  for (const x of document.querySelectorAll("#ak_daftar input:not(:disabled)")) x.checked = e.target.checked;
  akSegar();
};
$("#ak_tutup").onclick = () => $("#ak").close();
$("#ak_lihat").onclick = async () => await petugas.siap(["nama"]) && coba("Menyusun pratinjau…", async () => {
  const dasar = `/api/monum/akurasi/${periode}`, pilih = akPilihan().join(",");
  const r = await json(`${dasar}/pratinjau?pt=${pilih}`);
  const ambil = (j) => () => coba("Menyusun file…", async () => unduh(await api(`${dasar}/${j}?pt=${pilih}`)));
  $("#ak").close();
  tampilPratinjau("Akurasi IT-CEISA", r.halaman, [["Unduh Excel", ambil("excel")], ["Unduh PDF", ambil("pdf")]], "Sama dengan PDF yang diunduh.",
    async () => (await json(`${dasar}/pratinjau?pt=${pilih}`)).halaman);
});
