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
  $("#versi").textContent = `Versi ${i.versi}`;
  $("#masukan").hidden = !i.form;
  if (i.form) $("#masukan").href = i.form;
  $("#cek").hidden = !i.repo;
  $("#impor").hidden = (await json("/api/template")).ada;
}
$("#cek").onclick = async () => {
  $("#cek").disabled = true;
  status("Memeriksa…");
  try {
    const c = await json("/api/online/cek");
    if (!c.ada) return status("Sudah versi terbaru.");
    if (!confirm(`Ada versi ${c.versi}\n\n${c.catatan}\n\nPasang sekarang?`)) return status(`Versi ${c.versi} tersedia.`);
    status("Memasang update…");
    const h = await json("/api/online/update", { method: "POST" });
    status(`Versi ${h.versi} terpasang. Tutup jendela aplikasi, lalu jalankan lagi.`);
  } catch (e) {
    status(e.message);
  } finally {
    $("#cek").disabled = false;
  }
};
$("#impor input").onchange = async (e) => {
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
    document.querySelector("main").textContent = "Aplikasi sudah ditutup. Tab ini boleh ditutup.";
  } catch (e) {
    status(e.message);
  }
};
muat().catch((e) => status(e.message));
