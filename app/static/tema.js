// Terang/gelap: ikut sistem sampai pengguna memilih sendiri.
(() => {
  let pilihan;
  try { pilihan = localStorage.getItem("tema"); } catch {}
  let tema = pilihan || (matchMedia("(prefers-color-scheme: dark)").matches ? "gelap" : "terang");
  const akar = document.documentElement;
  akar.dataset.tema = tema;
  addEventListener("DOMContentLoaded", () => {
    const b = document.createElement("button");
    b.id = "tombol_tema";
    b.type = "button";
    const tulis = () => (b.textContent = tema === "gelap" ? "☀ Mode terang" : "☾ Mode gelap");
    b.onclick = () => {
      tema = akar.dataset.tema = tema === "gelap" ? "terang" : "gelap";
      try { localStorage.setItem("tema", tema); } catch {}
      tulis();
    };
    tulis();
    document.body.append(b);
  });
})();
