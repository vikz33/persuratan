import io
import json
import os
import re
import shutil
import threading
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import ai, datakb, dokumen, konversi, ocr, online, pejabat, pratinjau
from .monum import akurasi
from .sidik import sidik
from .ekstraktor import PEMBACA
from .monum import arsip, rute as monum

AKAR = Path(__file__).parent
DATA = Path(os.environ.get("PERSURATAN_DATA", AKAR.parent / "data"))
BERKAS = DATA / "berkas"
BERKAS.mkdir(parents=True, exist_ok=True)
PEMBACA_AKTIF = os.environ.get("PERSURATAN_PEMBACA", "aturan")
AI = DATA / "ai.json"
MESIN_PDF = DATA / "pdf.json"
MAKS_PDF = 25 * 1024 * 1024
MAKS_FOTO = 10 * 1024 * 1024

app = FastAPI(title="Persuratan", docs_url=None, redoc_url=None, openapi_url=None)
# Belum ada login: hanya boleh dibuka dari komputer ini.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def tolak_lintas_situs(request: Request, lanjut):
    asal = request.headers.get("origin")
    if request.method != "GET" and asal and asal.split("//")[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "Ditolak"}, status_code=403)
    jawab = await lanjut(request)
    jawab.headers.setdefault("Cache-Control", "no-cache")  # setelah update, browser tidak memakai file lama
    return jawab


app.include_router(monum.router)
app.include_router(akurasi.router)
app.include_router(datakb.router)
app.include_router(pejabat.router)
app.include_router(online.router)
arsip.mulai_rutin()
online.mulai_rutin()  # cek versi baru saat server menyala
SIDIK = sidik()  # keadaan kode saat server ini dinyalakan


@app.get("/api/sidik")
def sidik_server():
    return {"sidik": SIDIK}


@app.post("/api/tutup")
def tutup():
    threading.Timer(0.5, os._exit, [0]).start()
    return {}


def baca_json(p: Path, default):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def tulis_json(p: Path, isi):
    sementara = p.with_suffix(".tmp")
    sementara.write_text(json.dumps(isi, ensure_ascii=False, indent=1), "utf-8")
    sementara.replace(p)


def folder(id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", id) or not (BERKAS / id).is_dir():
        raise HTTPException(404, "Berkas tidak ditemukan")
    return BERKAS / id


def jenis_dokumen():
    return baca_json(AKAR / "jenis_dokumen.json", {})


@app.get("/api/info")
def info():
    return {"jenis": list(jenis_dokumen()), "pdf": konversi.tersedia()}


@app.get("/api/ai")
def status_ai():
    return {**ai.status(AI), "pilihan": {k: v[0] for k, v in ai.PENYEDIA.items()}}


@app.put("/api/ai")
def simpan_ai(isi: dict = Body(...)):
    ai.simpan(AI, isi)
    return status_ai()


@app.get("/api/ai/lokal")
def daftar_model():
    return {"model": ai.model_lokal() or []}


@app.get("/api/ai/daftar")
def daftar_model_api():
    return {"model": ai.model_api(ai.baca(AI))}


@app.post("/api/ai/tes")
def tes_ai():
    ai.tes(AI)
    return {}


@app.post("/api/berkas/{id}/ai")
def bantu_ai(id: str, isi: dict = Body(...)):
    d = baca_json(folder(id) / "data.json", {})
    ai.siap(AI, isi.get("setuju"))
    teks = "\n".join(b["teks"] for b in ocr.baris_teks(d["halaman"]))
    usulan, ditolak = ai.bantu(AI, teks, d["isian"], list(jenis_dokumen()))
    return {"usulan": usulan, "ditolak": ditolak}


@app.post("/api/berkas/{id}/ai-analisis")
def analisis_ai(id: str, isi: dict = Body(...)):
    d = baca_json(folder(id) / "data.json", {})
    ai.siap(AI, isi.get("setuju"))
    return {"teks": ai.draf_analisis(AI, d["isian"])}


@app.get("/api/template")
def status_template():
    return {"ada": bool(dokumen.template())}


@app.post("/api/template")
def impor_template(berkas: UploadFile = File(...)):
    isi = berkas.file.read(MAKS_FOTO + 1)
    try:
        with zipfile.ZipFile(io.BytesIO(isi)) as z:
            sah = b"{{perusahaan}}" in z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        sah = False
    if not sah or len(isi) > MAKS_FOTO:
        raise HTTPException(400, "Bukan template lembar analisis")
    (DATA / "lembar_analisis.docx").write_bytes(isi)
    return {}


@app.get("/api/berkas")
def daftar_berkas():
    hasil = []
    for f in BERKAS.iterdir():
        d = baca_json(f / "data.json", None)
        if d:
            hasil.append({"id": f.name, "perusahaan": d["isian"].get("perusahaan", ""),
                          "nomor": d["isian"].get("nomor_surat", ""), "dibuat": d["dibuat"]})
    return sorted(hasil, key=lambda x: x["dibuat"], reverse=True)


@app.post("/api/berkas")
def unggah(pdf: UploadFile = File(...)):
    isi = pdf.file.read(MAKS_PDF + 1)
    if len(isi) > MAKS_PDF or not isi.startswith(b"%PDF"):
        raise HTTPException(400, "Harus PDF, maksimal 25 MB")
    id = uuid.uuid4().hex
    f = BERKAS / id
    f.mkdir()
    try:
        (f / "surat.pdf").write_bytes(isi)
        halaman = ocr.baca(f / "surat.pdf", f)
        isian = PEMBACA[PEMBACA_AKTIF](halaman)
    except Exception as e:
        shutil.rmtree(f, ignore_errors=True)
        raise HTTPException(400, f"Gagal membaca PDF: {e}")
    tulis_json(f / "data.json", {"dibuat": datetime.now().isoformat(timespec="seconds"),
                                 "halaman": halaman, "isian": isian})
    return {"id": id}


@app.get("/api/berkas/{id}")
def ambil(id: str):
    f = folder(id)
    return {**baca_json(f / "data.json", {}), "foto": sorted(p.name for p in f.glob("foto-*"))}


@app.put("/api/berkas/{id}")
def simpan(id: str, isian: dict = Body(...)):
    f = folder(id)
    d = baca_json(f / "data.json", {})
    d["isian"] = isian
    tulis_json(f / "data.json", d)
    return {}


@app.delete("/api/berkas/{id}")
def hapus(id: str):
    shutil.rmtree(folder(id))
    return {}


@app.get("/api/berkas/{id}/hal/{n}")
def gambar(id: str, n: int):
    p = folder(id) / f"hal-{n}.jpg"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.post("/api/berkas/{id}/foto")
def tambah_foto(id: str, foto: UploadFile = File(...)):
    f = folder(id)
    isi = foto.file.read(MAKS_FOTO + 1)
    akhiran = "jpg" if isi.startswith(b"\xff\xd8") else "png" if isi.startswith(b"\x89PNG") else None
    if not akhiran or len(isi) > MAKS_FOTO:
        raise HTTPException(400, "Foto harus JPG/PNG, maksimal 10 MB")
    (f / f"foto-{uuid.uuid4().hex[:8]}.{akhiran}").write_bytes(isi)
    return {}


@app.delete("/api/berkas/{id}/foto")
def kosongkan_foto(id: str):
    for p in folder(id).glob("foto-*"):
        p.unlink()
    return {}


def lembar(id: str, belum: list | None = None):
    """(isi .docx, nama berkas tanpa akhiran) untuk satu surat."""
    f = folder(id)
    if not dokumen.template():
        raise HTTPException(400, "Template lembar analisis belum diimpor (tombol di halaman awal)")
    isian = baca_json(f / "data.json", {})["isian"]
    hasil = dokumen.buat(isian, jenis_dokumen(), pejabat.penanda("pembetulan"),
                         [p.read_bytes() for p in sorted(f.glob("foto-*"))], belum)
    pt = re.sub(r"[^A-Za-z0-9 ]", "", isian.get("perusahaan", "")).strip() or "tanpa nama"
    return hasil, f"Lembar Analisis {pt}"


def lembar_pdf(isi: bytes):
    try:
        return konversi.ke_pdf(isi, baca_json(MESIN_PDF, {}).get("pilih", ""))
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.get("/api/mesin-pdf")
def mesin_pdf():
    ada = konversi.mesin()
    pilih = baca_json(MESIN_PDF, {}).get("pilih", "")
    return {"pilih": pilih if pilih in ada else "", "ada": ada}


@app.put("/api/mesin-pdf")
def pilih_mesin_pdf(isi: dict = Body(...)):
    pilih = isi.get("pilih", "")
    if pilih and pilih not in konversi.mesin():
        raise HTTPException(400, "Mesin PDF itu tidak terpasang di komputer ini")
    MESIN_PDF.write_text(json.dumps({"pilih": pilih}), encoding="utf-8")
    return mesin_pdf()


def unduhan(isi: bytes, nama: str, tipe: str):
    return Response(isi, media_type=tipe, headers={"Content-Disposition": f'attachment; filename="{nama}"'})


@app.get("/api/berkas/{id}/word")
def word(id: str):
    isi, nama = lembar(id)
    return unduhan(isi, f"{nama}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.get("/api/berkas/{id}/pdf")
def unduh_pdf(id: str):
    belum = []
    isi, nama = lembar(id, belum)
    if belum:
        raise HTTPException(400, f"PDF belum bisa diunduh, masih merah: {', '.join(belum)}.")
    return unduhan(lembar_pdf(isi), f"{nama}.pdf", "application/pdf")


@app.get("/api/berkas/{id}/pratinjau")
def lihat(id: str):
    belum = []
    isi, _ = lembar(id, belum)
    return {**pratinjau.halaman(lembar_pdf(isi)), "belum": belum}


app.mount("/", StaticFiles(directory=AKAR / "static", html=True))
