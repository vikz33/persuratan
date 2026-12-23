// Kerangka bersama: menu samping dan tombol terang/gelap (ikut sistem sampai dipilih sendiri).
(() => {
  const ambil = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
  const simpan = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
  const akar = document.documentElement;
  akar.dataset.tema = ambil("tema") || (matchMedia("(prefers-color-scheme: dark)").matches ? "gelap" : "terang");
  akar.classList.toggle("ciut", ambil("ciut") === "1");
  addEventListener("DOMContentLoaded", () => {
    const nav = document.createElement("nav");
    nav.id = "samping";
    nav.setAttribute("aria-label", "Menu utama");
    const halaman = location.pathname.split("/").pop() || "index.html";
    nav.innerHTML = '<a class="merek" href="index.html" data-ikon="beranda" title="Beranda" aria-label="Beranda"><span>Persuratan</span></a>' +
      [["pembetulan.html", "surat", "Pembetulan"], ["monum.html", "grafik", "Monum"], ["kb.html", "tabel", "Data KB"]]
        .map(([url, ikon, teks]) => `<a href="${url}" data-ikon="${ikon}" title="${teks}"${url === halaman ? ' aria-current="page"' : ""}><span>${teks}</span></a>`).join("") +
      '<button type="button" data-ikon="panel" title="Lebarkan atau ciutkan menu"><span>Ciutkan menu</span></button>';
    nav.querySelector("button").onclick = () => simpan("ciut", akar.classList.toggle("ciut") ? "1" : "0");
    // Di beranda, kartu sudah menjadi menu: sidebar baru muncul setelah masuk.
    if (halaman !== "index.html") document.body.prepend(nav);
    else akar.classList.add("tanpa-samping");

    if (nav.isConnected) fetch("/api/online/status").then((r) => r.json()).then((s) => {
      const m = nav.querySelector(".merek");
      m.classList.toggle("titik", !!s.ada);
      if (s.ada) m.title = `Versi ${s.versi} tersedia, buka beranda`;
    }).catch(() => {});

    const b = document.createElement("button");
    b.type = "button";
    b.id = "tombol_tema";
    b.className = "ikon-saja";
    const tulis = () => {
      const gelap = akar.dataset.tema === "gelap";
      b.dataset.ikon = gelap ? "matahari" : "bulan";
      b.title = gelap ? "Ganti ke mode terang" : "Ganti ke mode gelap";
      b.setAttribute("aria-label", b.title);
    };
    b.onclick = () => { akar.dataset.tema = akar.dataset.tema === "gelap" ? "terang" : "gelap"; simpan("tema", akar.dataset.tema); tulis(); };
    tulis();
    (document.querySelector("header .kanan") || document.querySelector("header"))?.append(b);
  });
})();
