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
  $("#masukan").hidden = !i.form;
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
const aiStatus = (t) => { $("#ai_status").textContent = t; };
async function gambarAi(a) {
  $("#ai_aktif").checked = a.aktif;
  $("#ai_isi").hidden = !a.aktif;
  $("#ai_cara").value = a.cara;
  $("#w_lokal").hidden = a.cara !== "lokal";
  $("#w_api").hidden = a.cara !== "api";
  $("#ai_penyedia").replaceChildren(...Object.entries(a.pilihan).map(([v, t]) => new Option(t, v)));
  $("#ai_penyedia").value = a.penyedia;
  $("#w_alamat").hidden = a.penyedia !== "lain";
  $("#ai_alamat").value = a.alamat;
  $("#ai_model").value = a.model_api;
  $("#ai_kunci").placeholder = a.ada_kunci ? "Sudah tersimpan. Isi untuk mengganti." : "Tempel API key di sini";
  $("#ai_hapus").hidden = !a.ada_kunci;
  aiStatus(a.siap ? "Siap dipakai." : a.alasan);
  if (a.aktif && a.cara === "lokal") {
    const { model } = await json("/api/ai/lokal");
    $("#ai_lokal").replaceChildren(new Option(model.length ? "— pilih model —" : "Tidak ada model", ""), ...model.map((m) => new Option(m, m)));
    $("#ai_lokal").value = model.includes(a.model_lokal) ? a.model_lokal : "";
  }
  if (a.aktif && a.cara === "api" && (a.ada_kunci || a.alamat)) {
    const { model } = await json("/api/ai/daftar");
    $("#ai_daftar").replaceChildren(...model.map((m) => new Option(m)));
  } else $("#ai_daftar").replaceChildren();
}
async function setelAi(isi) {
  try {
    await gambarAi(await json("/api/ai", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(isi) }));
  } catch (e) {
    aiStatus(e.message);
  }
}
$("#ai_aktif").onchange = (e) => setelAi({ aktif: e.target.checked });
$("#ai_cara").onchange = (e) => setelAi({ cara: e.target.value });
$("#ai_lokal").onchange = (e) => setelAi({ model_lokal: e.target.value });
$("#ai_model").onchange = (e) => setelAi({ model_api: e.target.value });
$("#ai_penyedia").onchange = (e) => setelAi({ penyedia: e.target.value });
$("#ai_alamat").onchange = (e) => setelAi({ alamat: e.target.value });
$("#ai_kunci").onchange = async (e) => { await setelAi({ kunci: e.target.value }); e.target.value = ""; };
$("#ai_hapus").onclick = () => confirm("Hapus API key dari komputer ini?") && setelAi({ hapus_kunci: true });
$("#ai_tes").onclick = async () => {
  $("#ai_tes").disabled = true;
  aiStatus("Mencoba…");
  try {
    await json("/api/ai/tes", { method: "POST" });
    aiStatus("Tersambung.");
  } catch (e) {
    aiStatus(e.message);
  } finally {
    $("#ai_tes").disabled = false;
  }
};
async function gambarMesin(r) {
  const ada = Object.entries(r.ada);
  $("#b_pdf").hidden = !ada.length;
  $("#mesin_pdf").replaceChildren(new Option("Otomatis", ""), ...ada.map(([v, t]) => new Option(t, v)));
  $("#mesin_pdf").value = r.pilih;
}
$("#mesin_pdf").onchange = async (e) => {
  const r = await fetch("/api/mesin-pdf", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pilih: e.target.value }) });
  if (r.ok) gambarMesin(await r.json());
};
$("#buka_setel").onclick = async () => {
  fetch("/api/mesin-pdf").then((r) => r.ok && r.json()).then((r) => r && gambarMesin(r));
  status("");
  $("#setel").showModal();
  $("#setel").focus();
  try {
    await gambarAi(await json("/api/ai"));
  } catch (e) {
    // Halaman sudah baru tetapi server masih yang lama (belum dijalankan ulang).
    $("#ai_aktif").checked = false;
    $("#ai_aktif").disabled = true;
    $("#ai_isi").hidden = true;
    status(e.message === "Not Found" ? "Tutup lalu jalankan lagi aplikasinya untuk memakai Bantuan AI." : `Bantuan AI tidak bisa dimuat (${e.message}). Tutup lalu jalankan lagi aplikasinya.`);
  }
};
$("#s_tutup").onclick = () => $("#setel").close();
muat().catch((e) => status(e.message));
