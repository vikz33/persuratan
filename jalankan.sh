#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
PY="$HOME/.local/share/persuratan/venv/bin/python"
[ -x "$PY" ] || { echo "Belum dipasang. Jalankan dulu: bash pasang.sh"; read -r; exit 1; }
PORT="${PORT:-8765}"
# Pustaka baru setelah pembaruan dipasang otomatis (butuh internet sekali).
"$PY" -c "import openpyxl, xlrd" 2>/dev/null || "$PY" -m pip install -r requirements.txt

# Cetak keadaan port: kosong | persuratan | lain
cek() {
  "$PY" - "$1" <<'PY'
import socket, sys, urllib.request
port = int(sys.argv[1])
with socket.socket() as s:
    s.settimeout(1)
    if s.connect_ex(("127.0.0.1", port)):
        print("kosong"); raise SystemExit
try:
    buka = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
    isi = buka(f"http://127.0.0.1:{port}/", timeout=2).read(2000)
    print("persuratan" if b"<title>Persuratan</title>" in isi else "lain")
except Exception:
    print("lain")
PY
}

for _ in $(seq 20); do
  case "$(cek "$PORT")" in
    persuratan)
      echo "Persuratan sudah berjalan di http://127.0.0.1:$PORT"
      xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true
      exit 0 ;;
    lain) echo "Port $PORT dipakai program lain, coba berikutnya."; PORT=$((PORT + 1)) ;;
    *) break ;;
  esac
done

( sleep 2; xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true ) &
echo "Persuratan di http://127.0.0.1:$PORT  (Ctrl+C untuk berhenti)"
exec "$PY" -B -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
