const $ = (s) => document.querySelector(s);
const status = (t) => { $("#status").textContent = t; };
async function json(url, opsi) {
  const r = await fetch(url, opsi);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || "Gagal");
  return d;
}
async function muat() {
  const i = await json("/api/online/info");
  $("#versi").textContent = $("#versi_pojok").textContent = `Versi ${i.versi}`;
  $("#b_masukan").hidden = !i.form;
  if (i.form) $("#masukan").href = i.form;
  $("#cek").hidden = !i.repo;
  if (i.repo) otomatis();
  $("#st_template").textContent = (await json("/api/template")).ada ? "Sudah tersimpan di PC ini." : "Belum ada. Perlu diimpor sekali.";
}
function kabar(judul, teks = "", bisaPasang = false) {
  $("#pembaruan").hidden = false;
  $("#p_judul").textContent = judul;
  $("#p_teks").textContent = teks;
  $("#pasang").hidden = !bisaPasang;
  $("#p_tutup").textContent = bisaPasang ? "Nanti" : "Tutup";
}
function tampilkan(c) {
  $("#cek").classList.toggle("titik", c.ada);
  if (c.ada) kabar(`Versi ${c.versi} tersedia`, c.catatan, true);
}
// Server memeriksa sendiri saat menyala; di sini tinggal menunggu hasilnya.
async function otomatis(sisa = 5) {
  const c = await json("/api/online/status");
  if (c.diperiksa) tampilkan(c);
  else if (sisa) setTimeout(() => otomatis(sisa - 1), 3000);
}
$("#p_tutup").onclick = () => ($("#pembaruan").hidden = true);
$("#cek").onclick = async () => {
  $("#cek").disabled = true;
  kabar("Memeriksa…");
  try {
    const c = await json("/api/online/cek");
    tampilkan(c);
    if (!c.ada) kabar("Sudah versi terbaru");
  } catch (e) {
    kabar("Belum bisa memeriksa", e.message);
  } finally {
    $("#cek").disabled = false;
  }
};
$("#pasang").onclick = async () => {
  if (!confirm("Pasang update sekarang?")) return;
  $("#pasang").disabled = true;
  kabar("Memasang update…");
  try {
    const h = await json("/api/online/update", { method: "POST" });
    $("#cek").classList.remove("titik");
    kabar(`Versi ${h.versi} terpasang`, "Jalankan lagi aplikasinya untuk memakai versi baru.");
  } catch (e) {
    kabar("Update gagal", e.message, true);
  } finally {
    $("#pasang").disabled = false;
  }
};
$("#impor").onchange = async (e) => {
  const isi = new FormData();
  isi.append("berkas", e.target.files[0]);
  try {
    await json("/api/template", { method: "POST", body: isi });
    status("Template tersimpan di PC ini.");
    await muat();
  } catch (x) {
    status(x.message);
  }
  e.target.value = "";
};
$("#matikan").onclick = async () => {
  if (!confirm("Tutup aplikasi Persuratan?")) return;
  try {
    await json("/api/tutup", { method: "POST" });
    const p = document.createElement("p");
    p.className = "kosong";
    p.textContent = "Aplikasi sudah ditutup. Tab ini boleh ditutup.";
    document.body.replaceChildren(p);
  } catch (e) {
    status(e.message);
  }
};
$("#buka_setel").onclick = () => { status(""); $("#setel").showModal(); $("#setel").focus(); };
$("#s_tutup").onclick = () => $("#setel").close();
muat().catch((e) => status(e.message));
