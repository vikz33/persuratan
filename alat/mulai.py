"""Menjalankan Persuratan dan membuka browser (dipakai jalankan.sh dan jalankan.bat)."""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent


def keadaan(port):
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)):
            return "kosong"
    try:
        buka = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        isi = buka(f"http://127.0.0.1:{port}/", timeout=2).read(2000)
        return "persuratan" if b"<title>Persuratan</title>" in isi else "lain"
    except Exception:
        return "lain"


def usang(port):
    from app.sidik import sidik
    try:
        buka = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        return json.load(buka(f"http://127.0.0.1:{port}/api/sidik", timeout=5))["sidik"] != sidik()
    except Exception:
        return True  # server lama belum punya penanda


def matikan(port):
    """Hentikan server Persuratan lama di port ini."""
    try:
        buka = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        buka(urllib.request.Request(f"http://127.0.0.1:{port}/api/tutup", method="POST"), timeout=5)
    except Exception:
        try:
            matikan_paksa(port)
        except Exception as e:
            print(f"Server lama tidak bisa dihentikan: {e}")
    for _ in range(30):
        if keadaan(port) == "kosong":
            return True
        time.sleep(0.2)
    return False


def matikan_paksa(port):
    if os.name == "nt":
        for baris in subprocess.check_output(["netstat", "-ano", "-p", "tcp"], text=True, errors="ignore").splitlines():
            x = baris.split()
            if len(x) == 5 and x[1] == f"127.0.0.1:{port}" and x[2] == "0.0.0.0:0":
                subprocess.run(["taskkill", "/PID", x[4], "/F"], capture_output=True)
    else:
        for p in Path("/proc").glob("[0-9]*"):
            try:
                x = (p / "cmdline").read_bytes().decode(errors="ignore").split("\0")
            except OSError:
                continue
            if "app.main:app" in x and str(port) in x:
                os.kill(int(p.name), signal.SIGTERM)


def main():
    os.chdir(AKAR)
    sys.path.insert(0, str(AKAR))
    port = int(os.environ.get("PORT", 8765))
    for port in range(port, port + 20):
        k = keadaan(port)
        if k == "persuratan" and usang(port):
            print("Mengganti server Persuratan versi lama...")
            if matikan(port):
                break
            continue
        if k == "persuratan":
            print(f"Persuratan sudah berjalan di http://127.0.0.1:{port}")
            webbrowser.open(f"http://127.0.0.1:{port}")
            return
        if k == "kosong":
            break
    else:
        sys.exit("Tidak ada port kosong.")
    import uvicorn
    alamat = f"http://127.0.0.1:{port}"
    print(f"Persuratan di {alamat}\nBiarkan jendela ini terbuka. Tutup jendela untuk berhenti.")
    threading.Timer(2, webbrowser.open, [alamat]).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
