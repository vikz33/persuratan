"use strict";
const $ = (s) => document.querySelector(s);
const el = (tag, attr = {}, ...anak) => {
  const e = Object.assign(document.createElement(tag), attr);
  e.append(...anak);
  return e;
};
const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];
const KOLOM = ["awal_wna", "awal_tetap", "awal_tidak", "jalan_wna", "jalan_tetap", "jalan_tidak", "impor", "ekspor30", "ekspor27", "masuk27"];
const namaBulan = (p) => `${BULAN[+p.slice(5) - 1]} ${p.slice(0, 4)}`;
const angkaId = (v) => (v === null || v === undefined ? "" : v.toLocaleString("id-ID", { maximumFractionDigits: 2 }));
let periode = "", data = null, jeda;

async function api(url, opsi = {}) {
  if (opsi.json !== undefined) {
    opsi.body = JSON.stringify(opsi.json);
    opsi.headers = { "Content-Type": "application/json" };
  }
  const r = await fetch(url, opsi);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r;
}
function pesan(t, gagal) {
  const p = $("#pesan");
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
  $("#sibuk").hidden = false;
  try { await f(); }
  catch (e) { pesan(e.message, true); }
  finally { $("#sibuk").hidden = true; }
}
async function unduh(url) {
  const r = await api(url);
  const a = el("a", { href: URL.createObjectURL(await r.blob()), download: /filename="(.+)"/.exec(r.headers.get("content-disposition"))[1] });
  a.click();
  URL.revokeObjectURL(a.href);
}
let antre = Promise.resolve();

async function muat() {
  const p = periode, d = await (await api(`/api/kb/info/${p}`)).json();
  if (p !== periode) return;
  data = d;
  const s = data.setelan;
  $("#pakai_monum").checked = s.pakai_monum;
  for (const k of ["cluster", "judul"]) if (document.activeElement !== $(`#s_${k}`)) $(`#s_${k}`).value = s[k];
  const adaData = data.baris.filter((r) => r.ada).length;
  $("#kosong").hidden = data.baris.length > 0;
  $("#arti").hidden = !adaData;
  $("#unduh").disabled = !adaData;
  $("#unduh").textContent = adaData ? `Pratinjau gabungan (${adaData} PT)` : "Pratinjau";
  $("#isi").replaceChildren(...data.baris.map(baris));
}
function sel(r, c, i) {
  const rupiah = i > 5, kelas = r.salah.includes(c) ? "salah" : c in r.turun ? "turun" : r.asli[c] ? "rapi" : r.nilai[c] === null ? "kurang" : "";
  const k = el("input", { value: r.salah.includes(c) ? r.asli[c] : angkaId(r.nilai[c]), className: `${kelas} ${rupiah ? "uang" : ""}`,
    ariaLabel: `${r.nama} ${c}`, inputMode: "decimal",
    title: r.salah.includes(c) ? `Tidak terbaca: ${r.asli[c]}` : [r.asli[c] && `Ditulis PT: ${r.asli[c]}`,
      c in r.turun && `Bulan lalu: ${angkaId(r.turun[c])}`, r.nilai[c] === null && "Belum diisi"].filter(Boolean).join("\n") });
  k.onchange = () => {
    antre = antre.then(() => api(`/api/kb/${periode}/pt/${r.kunci}`, { method: "PUT", json: { kolom: c, teks: k.value } }))
      .then(muat).catch((e) => { pesan(e.message, true); k.classList.add("salah"); });
  };
  return el("td", {}, k);
}
function tombol(ikon, judul, klik) {
  const t = el("button", { type: "button", className: "ikon-saja", title: judul, ariaLabel: judul, onclick: klik });
  t.dataset.ikon = ikon;
  return t;
}
function baris(r) {
  const aksi = el("td", { className: "aksi-pt" });
  if (r.entri) aksi.append(tombol("sampah", `Hapus data ${namaBulan(periode)}`, () => confirm(`Hapus data ${r.nama} bulan ${namaBulan(periode)}?`) && coba("Menghapus…", async () => {
    await api(`/api/kb/${periode}/pt/${r.kunci}`, { method: "DELETE" });
    await muat();
  })));
  if (!data.setelan.pakai_monum && r.di_daftar) aksi.append(tombol("lepas", "Lepas dari daftar", () => confirm(`Lepas ${r.nama} dari daftar?`) && coba("Menyimpan…", () =>
    setel({ daftar: data.setelan.daftar.filter((n) => kunciNama(n) !== r.kunci) }))));
  const nama = el("td", { className: "pt" }, el("strong", {}, r.nama));
  if (!r.ada) nama.append(el("span", { className: "tag kuning" }, "Belum kirim"));
  return el("tr", {}, nama, ...KOLOM.map((c, i) => sel(r, c, i)), aksi);
}
const kunciNama = (n) => n.toUpperCase().replace(/\bPT\b\.?|\(.*?\)/g, " ").replace(/[^A-Z0-9]/g, "");
async function setel(isi) {
  await api("/api/kb/setelan", { method: "PUT", json: isi });
  await muat();
}
$("#pakai_monum").onchange = (e) => coba("Menyimpan…", () => setel({ pakai_monum: e.target.checked }));
$("#tambah").onclick = () => {
  if ($("#nama_baru")) return $("#nama_baru").focus();
  const input = el("input", { id: "nama_baru", placeholder: "Nama perusahaan, lalu Enter" });
  const tr = el("tr", {}, el("td", { colSpan: 12 }, input));
  input.onkeydown = (e) => {
    if (e.key === "Escape") tr.remove();
    if (e.key === "Enter") coba("Menyimpan…", async () => {
      await api(`/api/kb/${periode}/pt`, { method: "POST", json: { nama: input.value } });
      await muat();
    });
  };
  $("#kosong").hidden = true;
  $("#isi").append(tr);
  input.focus();
};
for (const k of ["cluster", "judul"])
  $(`#s_${k}`).onchange = (e) => (antre = antre.then(() => setel({ [k]: e.target.value })).then(() => { $("#s_judul").value = data.setelan.judul; pesan("Tersimpan"); }, (x) => pesan(x.message, true)));
function unggah(files) {
  if (!files.length) return;
  const f = new FormData();
  for (const x of files) f.append("berkas", x);
  coba("Membaca file…", async () => {
    const r = await (await api(`/api/kb/${periode}/unggah`, { method: "POST", body: f })).json();
    await muat();
    $("#gagal").hidden = !r.gagal.length;
    $("#gagal").textContent = r.gagal.join("\n");
    if (r.masuk.length) pesan(`${r.masuk.length} data perusahaan masuk`);
  });
}
$("#berkas").onchange = (e) => { unggah([...e.target.files]); e.target.value = ""; };
const z = $("#seret");
z.ondragover = (e) => { e.preventDefault(); z.classList.add("di-atas"); };
z.ondragleave = () => z.classList.remove("di-atas");
z.ondrop = (e) => { e.preventDefault(); z.classList.remove("di-atas"); unggah([...e.dataTransfer.files]); };
$("#unduh").onclick = async () => await petugas.siap(["nama", "nip"]) && coba("Menyusun pratinjau…", async () => {
  await antre;
  const p = periode, r = await (await api(`/api/kb/${p}/pratinjau`)).json();
  const kurang = data.baris.filter((x) => x.ada && KOLOM.some((c) => x.nilai[c] === null)).map((x) => x.nama);
  tampilPratinjau(`Data Kawasan Berikat ${namaBulan(p)}`, r.halaman, [["Unduh Excel", () => coba("Menyusun Excel…", () => unduh(`/api/kb/${p}/excel`))], ["Unduh PDF", () => coba("Menyusun PDF…", () => unduh(`/api/kb/${p}/pdf`))]],
    kurang.length ? `Masih ada kolom kosong atau tidak terbaca: ${kurang.join(", ")}.` : "Isi dan susunan Excel. Huruf dan lebar kolom di Excel bisa sedikit berbeda.",
    async () => (await (await api(`/api/kb/${p}/pratinjau`)).json()).halaman);
});
$("#template").onclick = () => coba("Menyiapkan template…", () => unduh(`/api/kb/${periode}/template`));
$("#periode").onchange = (e) => {
  if (!/^20\d\d-\d\d$/.test(e.target.value)) return;
  periode = e.target.value;
  $("#gagal").hidden = true;
  coba("Memuat…", muat);
};
const kini = new Date();
periode = $("#periode").value = `${kini.getFullYear()}-${String(kini.getMonth() + 1).padStart(2, "0")}`;
coba("Memuat…", muat);
petugas.pasang("kb");
