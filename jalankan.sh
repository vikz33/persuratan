#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
PY="$HOME/.local/share/persuratan/venv/bin/python"
[ -x "$PY" ] || { echo "Belum dipasang. Jalankan dulu: bash pasang.sh"; read -r; exit 1; }
PORT="${PORT:-8765}"
# Pustaka baru setelah pembaruan dipasang otomatis (butuh internet sekali).
"$PY" -c "import openpyxl, xlrd, reportlab" 2>/dev/null || "$PY" -m pip install -r requirements.txt

# Peluncur yang sama dengan Windows: cari port, ganti server lama, buka browser.
PORT="$PORT" exec "$PY" -B alat/mulai.py
