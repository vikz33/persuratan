"""Menjalankan Persuratan dan membuka browser (dipakai jalankan.bat)."""
import os
import socket
import sys
import threading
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


def main():
    os.chdir(AKAR)
    sys.path.insert(0, str(AKAR))
    port = int(os.environ.get("PORT", 8765))
    for port in range(port, port + 20):
        k = keadaan(port)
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
