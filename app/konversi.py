"""Word -> PDF di komputer ini (tanpa internet): Microsoft Word (Windows), LibreOffice, atau WordCraft."""
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

KUNCI = threading.Lock()  # satu konversi sekali jalan
WORDCRAFT = "ai.storyteller.wordcraft"
TANPA_JENDELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Lokasi berkas dikirim lewat variabel lingkungan, tidak disisipkan ke dalam perintah.
SKRIP_WORD = """
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
try {
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $word.AutomationSecurity = 3
  $dok = $word.Documents.Open($env:PS_DOCX, $false, $true)
  try { $dok.ExportAsFixedFormat($env:PS_PDF, 17) } finally { $dok.Close(0) }
} finally { $word.Quit(0) }
"""


def _word():
    if os.name != "nt":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
        return True
    except OSError:
        return False


def _libreoffice():
    for nama in ("soffice", "libreoffice"):
        if p := shutil.which(nama):
            return p
    for akar in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
        p = Path(os.environ.get(akar, "-")) / "LibreOffice" / "program" / "soffice.exe"
        if p.is_file():
            return str(p)
    return None


def _wordcraft():
    """Awalan perintah wordcraft-cli (dipasang biasa atau lewat Flatpak), atau None."""
    if p := shutil.which("wordcraft-cli"):
        return [p]
    if flatpak := shutil.which("flatpak"):
        try:
            subprocess.run([flatpak, "info", WORDCRAFT], capture_output=True, check=True, timeout=10)
            return [flatpak, "run", "--command=wordcraft-cli", WORDCRAFT]
        except (OSError, subprocess.SubprocessError):
            pass
    return None


# urutan "Otomatis": yang pertama terpasang dipakai, sisanya cadangan
NAMA = {"word": "Microsoft Word", "libreoffice": "LibreOffice", "wordcraft": "WordCraft"}


def mesin():
    """Mesin PDF yang terpasang: {id: nama}."""
    ada = {"word": _word(), "libreoffice": _libreoffice(), "wordcraft": _wordcraft()}
    return {k: NAMA[k] for k, v in ada.items() if v}


def tersedia():
    return bool(mesin())


def _perintah(nama, folder, docx, pdf):
    if nama == "word":
        return (["powershell", "-NoProfile", "-NonInteractive", "-Command", SKRIP_WORD],
                {**os.environ, "PS_DOCX": str(docx), "PS_PDF": str(pdf)})
    if nama == "libreoffice":
        # profil sendiri: tetap jalan walau LibreOffice sedang dibuka pengguna
        return ([_libreoffice(), f"-env:UserInstallation={(folder / 'profil').as_uri()}", "--headless",
                 "--convert-to", "pdf", "--outdir", str(folder), str(docx)], None)
    awal = _wordcraft()
    if "run" in awal:  # Flatpak tidak bisa membaca folder tanpa diizinkan
        awal = [*awal[:2], f"--filesystem={folder}", *awal[2:]]
    return ([*awal, "convert", str(docx), str(pdf)], None)


def ke_pdf(isi: bytes, pilih: str = "") -> bytes:
    """Ubah isi berkas .docx menjadi PDF. pilih = id mesin, kosong = otomatis. RuntimeError bila tidak bisa."""
    ada = list(mesin())
    if not ada:
        raise RuntimeError("PDF butuh Microsoft Word, LibreOffice, atau WordCraft di komputer ini.")
    urutan = [pilih] if pilih in ada else ada
    # bukan /tmp: Flatpak punya /tmp sendiri
    induk = Path.home() / ".cache" / "persuratan"
    induk.mkdir(parents=True, exist_ok=True)
    with KUNCI, tempfile.TemporaryDirectory(dir=induk, ignore_cleanup_errors=True) as t:
        folder = Path(t).resolve()
        docx, pdf = folder / "lembar.docx", folder / "lembar.pdf"
        docx.write_bytes(isi)
        for nama in urutan:
            perintah, lingkungan = _perintah(nama, folder, docx, pdf)
            try:
                subprocess.run(perintah, env=lingkungan, timeout=120, check=True,
                               capture_output=True, creationflags=TANPA_JENDELA)
            except (OSError, subprocess.SubprocessError):
                continue
            if pdf.is_file() and pdf.stat().st_size:
                return pdf.read_bytes()
        raise RuntimeError("Gagal mengubah ke PDF. Unduh Word tetap bisa dipakai.")
