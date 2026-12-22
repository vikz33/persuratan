"""Satu-satunya bagian yang memakai internet: cek dan pasang update dari GitHub, hanya saat tombol diklik."""
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from fastapi import APIRouter, HTTPException

AKAR = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PERSURATAN_DATA", AKAR / "data"))
# Hanya file aplikasi yang boleh ditimpa. data/ dan template lokal tidak pernah disentuh.
BOLEH = re.compile(r"(app/(?!templates/)[\w./-]+|alat/[\w.-]+|[\w-]+\.(bat|ps1|sh|md|txt|json)|\.gitignore|\.gitattributes)")
MAKS = 30 * 1024 * 1024

router = APIRouter(prefix="/api/online")
JEDA = 3 * 3600  # server yang dibiarkan menyala tetap memeriksa lagi
hasil = {"diperiksa": False, "ada": False, "versi": "", "catatan": ""}  # hasil pemeriksaan terakhir


def baca(nama):
    try:
        return json.loads((AKAR / nama).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def repo():
    r = str(baca("app/online.json").get("repo", ""))
    return r if re.fullmatch(r"[\w.-]+/[\w.-]+", r) else ""


def angka(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def ambil(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            isi = r.read(MAKS + 1)
    except Exception:
        raise HTTPException(502, "Tidak bisa menghubungi GitHub. Periksa internet lalu coba lagi.")
    if len(isi) > MAKS:
        raise HTTPException(502, "File update terlalu besar")
    return isi


@router.get("/info")
def info():
    versi = baca("versi.json").get("versi", "?")
    form = str(baca("app/online.json").get("form", ""))
    return {"versi": versi, "repo": repo(),
            "form": form.replace("VERSI", str(versi)) if form.startswith("https://") else ""}


@router.get("/cek")
def cek():
    if not repo():
        raise HTTPException(400, "Alamat GitHub belum diatur")
    try:
        baru = json.loads(ambil(f"https://raw.githubusercontent.com/{repo()}/main/versi.json"))
    except ValueError:
        raise HTTPException(502, "Info versi di GitHub tidak terbaca")
    hasil.update(diperiksa=True, versi=str(baru.get("versi"))[:20], catatan=str(baru.get("catatan", ""))[:1000])
    return status()


@router.get("/status")
def status():
    """Tanpa internet: hasil pemeriksaan terakhir, dibandingkan dengan versi yang terpasang sekarang."""
    lama = baca("versi.json").get("versi", "0")
    return {**hasil, "ada": hasil["diperiksa"] and angka(hasil["versi"]) > angka(lama)}


def _rutin():
    while True:
        try:
            cek()
        except Exception:  # tidak ada internet: coba lagi nanti, jangan ganggu aplikasi
            pass
        time.sleep(JEDA if hasil["diperiksa"] else 600)


def mulai_rutin():
    if repo():
        threading.Thread(target=_rutin, daemon=True).start()


def pasang(isi_zip: bytes, tujuan: Path):
    """Pasang zip dari GitHub ke folder aplikasi; file lama dicadangkan. -> versi baru"""
    z = zipfile.ZipFile(io.BytesIO(isi_zip))
    berkas = {}
    for n in z.namelist():
        rel = n.partition("/")[2]  # buang folder "persuratan-main/"
        if rel and not rel.endswith("/") and ".." not in rel.split("/") and BOLEH.fullmatch(rel):
            berkas[rel] = z.read(n)
    if not {"app/main.py", "app/online.py", "versi.json", "requirements.txt"} <= set(berkas):
        raise HTTPException(502, "Isi update tidak lengkap, dibatalkan")
    req = tujuan / "requirements.txt"
    if not req.exists() or req.read_bytes().split() != berkas["requirements.txt"].split():
        sementara = DATA / "requirements-baru.txt"
        sementara.write_bytes(berkas["requirements.txt"])
        if subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(sementara)]).returncode:
            raise HTTPException(500, "Gagal memasang komponen baru, update dibatalkan")
    DATA.mkdir(parents=True, exist_ok=True)
    lama = baca("versi.json").get("versi", "lama")
    with zipfile.ZipFile(DATA / f"cadangan-aplikasi-{lama}.zip", "w") as c:
        for rel in berkas:
            if (tujuan / rel).is_file():
                c.write(tujuan / rel, rel)
    # versi.json ditulis terakhir: kalau terputus di tengah, update masih ditawarkan lagi.
    for rel in sorted(berkas, key=lambda r: r == "versi.json"):
        p = tujuan / rel
        if p.is_file() and p.read_bytes() == berkas[rel]:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        s = p.with_name(p.name + ".baru")
        s.write_bytes(berkas[rel])
        if p.suffix == ".sh":
            s.chmod(0o755)
        s.replace(p)
    return json.loads(berkas["versi.json"]).get("versi")


@router.post("/update")
def update():
    if (AKAR / ".git").exists():
        raise HTTPException(400, "Folder ini sumber kodenya (ada .git). Perbarui dengan git pull.")
    if not cek()["ada"]:
        raise HTTPException(400, "Sudah versi terbaru")
    return {"versi": pasang(ambil(f"https://codeload.github.com/{repo()}/zip/refs/heads/main"), AKAR)}
