"""Cadangan (manual dan otomatis), tempat sampah, dan penggabungan nama perusahaan."""
import io
import re
import shutil
import threading
import time
import zipfile
from datetime import date, datetime

from fastapi import Body, File, HTTPException, UploadFile

from .rute import DATA, M, cek, kerja, master, muat, router, tulis, unduhan

OTOMATIS = DATA / "cadangan-otomatis"
SAMPAH = M / "sampah"
SIMPAN_CADANGAN, UMUR_SAMPAH = 7, 30  # berkas terakhir, hari
BOLEH = re.compile(r"pengaturan\.json|lembar_analisis\.docx|monum/(diawasi|format|gabung|satuan)\.json|monum/template/[A-Z0-9]+\.docx|"
                   r"monum/master/\d{4}-\d\d\.json\.gz|monum/kerja/\d{4}-\d\d/[A-Z0-9]+/"
                   r"(it|keputusan|isian|salin)\.json|monum/kerja/\d{4}-\d\d/[A-Z0-9]+/foto/\d+\.img")


# ---------- cadangan ----------
def _isi():
    for p in DATA.rglob("*"):
        n = p.relative_to(DATA).as_posix()
        if p.is_file() and BOLEH.fullmatch(n):
            yield p, n


def _zip(tujuan):
    with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as z:
        for p, n in _isi():
            z.write(p, n)


def cadangan_harian():
    """Satu cadangan per hari: keadaan saat aplikasi pertama kali jalan hari itu."""
    tujuan = OTOMATIS / f"cadangan-{date.today().isoformat()}.zip"
    if tujuan.exists() or not any(n.startswith("monum/") for _, n in _isi()):
        return
    OTOMATIS.mkdir(parents=True, exist_ok=True)
    sementara = tujuan.with_suffix(".tmp")
    _zip(sementara)
    sementara.replace(tujuan)
    for lama in sorted(OTOMATIS.glob("cadangan-*.zip"))[:-SIMPAN_CADANGAN]:
        lama.unlink()


def _pulihkan(sumber):
    try:
        z = zipfile.ZipFile(sumber)
        nama = [n for n in z.namelist() if BOLEH.fullmatch(n)]
        if not nama or sum(z.getinfo(n).file_size for n in nama) > 1024 ** 3:
            raise ValueError
        isi = {n: z.read(n) for n in nama}
    except (ValueError, OSError, zipfile.BadZipFile):
        raise HTTPException(400, "Bukan file cadangan yang valid")
    OTOMATIS.mkdir(parents=True, exist_ok=True)
    _zip(OTOMATIS / "sebelum-pulih.zip")  # jalan mundur kalau salah pilih
    for n, b in isi.items():
        (DATA / n).parent.mkdir(parents=True, exist_ok=True)
        (DATA / n).write_bytes(b)
    return {"jumlah": len(isi)}


@router.get("/cadangan")
def cadangkan():
    keluar = io.BytesIO()
    _zip(keluar)
    return unduhan(keluar.getvalue(), "application/zip", f"Cadangan Monum {date.today().isoformat()}.zip")


@router.post("/cadangan")
def pulihkan(berkas: UploadFile = File(...)):
    return _pulihkan(berkas.file)


@router.get("/otomatis")
def daftar_otomatis():
    return [{"nama": p.name, "waktu": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="minutes"),
             "ukuran": p.stat().st_size} for p in sorted(OTOMATIS.glob("*.zip"), key=lambda p: -p.stat().st_mtime)]


@router.post("/otomatis/{nama}")
def pulihkan_otomatis(nama: str):
    if not re.fullmatch(r"cadangan-\d{4}-\d\d-\d\d\.zip|sebelum-pulih\.zip", nama) or not (OTOMATIS / nama).is_file():
        raise HTTPException(404, "Cadangan tidak ditemukan")
    return _pulihkan(io.BytesIO((OTOMATIS / nama).read_bytes()))


# ---------- tempat sampah ----------
def buang(periode, pt):
    w = kerja(periode, pt)
    if not w.is_dir():
        return
    try:
        nama = master(periode).get(pt, {}).get("nama", pt)
    except HTTPException:
        nama = pt
    SAMPAH.mkdir(parents=True, exist_ok=True)
    tujuan = SAMPAH / f"{time.time_ns() // 1_000_000}_{periode}_{pt}"
    shutil.move(w, tujuan)
    tulis(tujuan / "sampah.json", {"nama": nama})


def _butir(id):
    m = re.fullmatch(r"(\d+)_(\d{4}-\d\d)_([A-Z0-9]+)", id)
    if not m or not (SAMPAH / id).is_dir():
        raise HTTPException(404, "Tidak ada di tempat sampah")
    return SAMPAH / id, m


@router.delete("/kerja/{periode}/{pt}")
def hapus_data(periode: str, pt: str):
    """Pindahkan file IT, status verifikasi, isian, dan foto ke tempat sampah. Template tetap ada."""
    buang(periode, pt)
    return {}


@router.get("/sampah")
def daftar_sampah():
    hasil = []
    for p in sorted(SAMPAH.glob("*_*_*"), reverse=True):
        _, m = _butir(p.name)
        hasil.append({"id": p.name, "periode": m[2], "nama": muat(p / "sampah.json", {}).get("nama", m[3]),
                      "waktu": datetime.fromtimestamp(int(m[1]) / 1000).isoformat(timespec="minutes")})
    return hasil


@router.post("/sampah/{id}")
def kembalikan(id: str):
    p, m = _butir(id)
    buang(m[2], m[3])  # data yang sekarang (kalau ada) tidak ditimpa, ikut masuk sampah
    tujuan = kerja(m[2], m[3])
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(p, tujuan)
    (tujuan / "sampah.json").unlink(missing_ok=True)
    return {}


@router.delete("/sampah")
def kosongkan():
    shutil.rmtree(SAMPAH, ignore_errors=True)
    return {}


def bersihkan_sampah():
    batas = (time.time() - UMUR_SAMPAH * 86400) * 1000
    for p in SAMPAH.glob("*_*_*"):
        if int(p.name.split("_")[0]) < batas:
            shutil.rmtree(p, ignore_errors=True)


# ---------- gabung nama perusahaan ----------
@router.get("/gabung")
def daftar_gabung():
    return [{"asal": k, **v} for k, v in muat(M / "gabung.json", {}).items()]


@router.post("/gabung")
def gabungkan(isi: dict = Body(...)):
    periode, asal, ke = (str(isi.get(k, "")) for k in ("periode", "asal", "ke"))
    cek(periode, asal)
    cek(periode, ke)
    daftar = master(periode)
    if asal == ke or asal not in daftar or ke not in daftar:
        raise HTTPException(400, "Pilih dua perusahaan berbeda yang ada di data bulan ini")
    peta = muat(M / "gabung.json", {})
    for v in peta.values():
        if v["ke"] == asal:
            v["ke"], v["nama"] = ke, daftar[ke]["nama"]
    peta[asal] = {"ke": ke, "nama": daftar[ke]["nama"], "nama_asal": daftar[asal]["nama"]}
    # Disalin (bukan dipindah), jadi membatalkan gabungan mengembalikan keadaan semula.
    for w in (M / "kerja").glob(f"*/{asal}"):
        if not (w.parent / ke).exists():
            shutil.copytree(w, w.parent / ke)
    templat = M / "template" / f"{asal}.docx"
    if templat.exists() and not (M / "template" / f"{ke}.docx").exists():
        shutil.copyfile(templat, M / "template" / f"{ke}.docx")
    awas = muat(M / "diawasi.json", [])
    tulis(M / "diawasi.json", list(dict.fromkeys(ke if k == asal else k for k in awas)))
    tulis(M / "gabung.json", peta)
    return {}


@router.delete("/gabung/{asal}")
def pisahkan(asal: str):
    peta = muat(M / "gabung.json", {})
    peta.pop(asal, None)
    tulis(M / "gabung.json", peta)
    return {}


def _rutin():
    while True:
        try:
            cadangan_harian()
            bersihkan_sampah()
        except Exception as e:  # cadangan gagal tidak boleh menghentikan aplikasi
            print(f"Cadangan otomatis gagal: {e}")
        time.sleep(3600)


def mulai_rutin():
    threading.Thread(target=_rutin, daemon=True).start()
