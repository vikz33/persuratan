#!/usr/bin/env bash
# Pemasangan sekali saja (Ubuntu).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
sudo apt-get update
sudo apt-get install -y python3-venv tesseract-ocr tesseract-ocr-ind tesseract-ocr-eng
# venv disimpan di home: disk data (/run/media) bisa melarang eksekusi.
VENV="$HOME/.local/share/persuratan/venv"
python3 -m venv "$VENV"
"$VENV/bin/pip" install -r requirements.txt
chmod +x jalankan.sh
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/persuratan.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Persuratan
Exec=bash "$PWD/jalankan.sh"
Terminal=true
Categories=Office;
DESKTOP
echo "Selesai. Jalankan: bash jalankan.sh  (atau cari 'Persuratan' di menu aplikasi)"
