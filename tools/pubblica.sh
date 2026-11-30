#!/bin/bash
# Pubblica su GitHub la versione corrente: generatore + plugin + release/ (plugin, dashboard, latest.json).
# Uso: tools/pubblica.sh "note della versione"     (prima alzare VersionText in plugin/DTPlugin/DTPlugin.cs)
# Serve: python3 + Pillow, PowerShell 7 (pwsh, contiene il compilatore C#), assembly di riferimento .NET 4.8
# (git clone https://github.com/mono/reference-assemblies, cartella v4.8) -> variabili PWSH e REFS.
set -e
REPO=$(cd "$(dirname "$0")/.." && pwd)
PWSH=${PWSH:-/home/claude/tc/pwsh/pwsh}
REFS=${REFS:-/home/claude/mono/reference-assemblies/v4.8}
VER=$(grep -oP 'VersionText = "\K[0-9.]+' $REPO/plugin/DTPlugin/DTPlugin.cs)
NOTES="$1"
cd $REPO
git pull -q --rebase origin main || true
cd generatore
python3 gen_cs.py ../plugin/DTPlugin/Catalog.generated.cs >/dev/null
python3 gen_dash.py >/dev/null
python3 gen_rally.py out >/dev/null
python3 gen_lapbox.py out >/dev/null
python3 - <<PY
import os, zipfile
root='build'
with zipfile.ZipFile('out/DT Dashboard.simhubdash','w',zipfile.ZIP_DEFLATED) as z:
    for dd,_,fs in os.walk(root):
        for f in fs:
            full=os.path.join(dd,f); z.write(full, os.path.relpath(full,root).replace('/','\\\\'))
PY
cd $REPO
$PWSH -NoProfile -File tools/build.ps1 -Refs "$REFS" -Out "$REPO/build_dll" | tail -1
OUT=$REPO/generatore/out
cp "$OUT/DT Dashboard.simhubdash" release/DT.Dashboard.simhubdash
cp "$OUT/DT Rally.simhubdash" release/DT.Rally.simhubdash
cp "$OUT/DT LapBox.simhubdash" release/DT.LapBox.simhubdash
cp build_dll/DTPlugin.dll release/DTPlugin.dll
# cartella della versione (tengo solo l'ultima)
for d in release/[0-9]*; do [ -d "$d" ] && [ "$d" != "release/$VER" ] && git mv -f "$d" "release/$VER" 2>/dev/null || true; done
mkdir -p release/$VER
cp release/DT.Dashboard.simhubdash release/DT.Rally.simhubdash release/DT.LapBox.simhubdash release/DTPlugin.dll release/$VER/
# pacchetto completo
rm -rf /tmp/dt_pacchetto && mkdir -p /tmp/dt_pacchetto
cp release/DTPlugin.dll /tmp/dt_pacchetto/DTPlugin.dll
cp "$OUT/DT Dashboard.simhubdash" "$OUT/DT Rally.simhubdash" "$OUT/DT LapBox.simhubdash" ISTRUZIONI.txt /tmp/dt_pacchetto/
rm -f release/DT-Dashboard.zip
(cd /tmp/dt_pacchetto && zip -q -9 $REPO/release/DT-Dashboard.zip DTPlugin.dll "DT Dashboard.simhubdash" "DT Rally.simhubdash" "DT LapBox.simhubdash" ISTRUZIONI.txt)
python3 - "$VER" "$NOTES" <<'PY'
import json, sys, datetime
json.dump({"version": sys.argv[1], "notes": sys.argv[2], "date": datetime.date.today().isoformat()},
          open("release/latest.json", "w"), indent=2, ensure_ascii=False)
PY
git add -A
git commit -q -m "DT Plugin $VER" -m "$NOTES" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_019heq4KxWpgVJLLPtVg4Nb4"
git push -q origin main
echo "pubblicata versione $VER"
