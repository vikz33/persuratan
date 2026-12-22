#!/usr/bin/env bash
# Unggah aplikasi ke GitHub (repo publik). Pakai: bash unggah.sh "catatan perubahan"
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
command -v gh >/dev/null && command -v git >/dev/null || { sudo apt-get update; sudo apt-get install -y git gh; }
gh auth status >/dev/null 2>&1 || gh auth login --web --git-protocol https
gh auth setup-git
AKUN=$(gh api user -q .login)
ID=$(gh api user -q .id)
# Disk di /run/media sering dianggap milik pengguna lain oleh git.
git config --global --get-all safe.directory | grep -qxF "$PWD" || git config --global --add safe.directory "$PWD"
[ -d .git ] || git init -q -b main
git config core.filemode false
# Alamat noreply supaya email asli tidak tampil di repo publik.
git config user.name "$AKUN"
git config user.email "$ID+$AKUN@users.noreply.github.com"
ADA_REMOTE=$(git remote | grep -x origin || true)

FORM=$(python3 -c 'import json;print(json.load(open("app/online.json")).get("form",""))')
if [ -z "$FORM" ]; then
  read -rp "Tempel link Google Form (Enter untuk lewati): " FORM
fi
python3 - "$AKUN/persuratan" "$FORM" <<'PY'
import json, sys
open("app/online.json", "w").write(json.dumps({"repo": sys.argv[1], "form": sys.argv[2].strip()}) + "\n")
PY

# Isi alamat repo di skrip pemasang dan petunjuk.
sed -i "s#^\$repo = '.*'#\$repo = '$AKUN/persuratan'#" pasang.ps1
sed -i "s#^REPO=.*#REPO=$AKUN/persuratan#" pasang-online.sh
sed -i "s#AKUN/persuratan#$AKUN/persuratan#g" README.md

git add -A
if git diff --cached --quiet; then
  echo "Tidak ada perubahan."
  [ -n "$ADA_REMOTE" ] && git push -u origin main
  exit 0
fi
# Versi naik otomatis, kecuali untuk unggahan pertama.
if [ -n "$ADA_REMOTE" ]; then
  python3 - "${1:-Perbaikan}" <<'PY'
import json, sys
v = json.load(open("versi.json"))["versi"].split(".")
v[-1] = str(int(v[-1]) + 1)
open("versi.json", "w").write(json.dumps({"versi": ".".join(v), "catatan": sys.argv[1]}, ensure_ascii=False) + "\n")
PY
  git add versi.json
fi
echo "File yang akan diunggah (TERBUKA UNTUK UMUM):"
git diff --cached --name-status
read -rp "Lanjut? (y/t) " JAWAB
[ "$JAWAB" = y ] || { git reset -q 2>/dev/null || true; git checkout -q -- versi.json 2>/dev/null || true; echo "Dibatalkan."; exit 1; }
git commit -q -m "${1:-Versi pertama}"
if [ -n "$ADA_REMOTE" ]; then
  git push -u origin main
elif gh repo view "$AKUN/persuratan" >/dev/null 2>&1; then
  # Repo sudah dibuat lewat web (harus kosong).
  git remote add origin "https://github.com/$AKUN/persuratan.git"
  git push -u origin main
else
  gh repo create persuratan --public --source . --remote origin --push
fi
echo "Selesai: https://github.com/$AKUN/persuratan"
echo "Pasang di Windows (PowerShell): irm https://raw.githubusercontent.com/$AKUN/persuratan/main/pasang.ps1 | iex"
echo "Pasang di Ubuntu (Terminal)   : curl -fsSL https://raw.githubusercontent.com/$AKUN/persuratan/main/pasang-online.sh | bash"
