#!/bin/bash
# Slices every input 3MF with one OrcaSlicer build and pulls the G-code out.
# usage: run_slices.sh <package dir> <tag> <input glob>
PKG="$1"; TAG="$2"; shift 2
OUT=/work/bench/out/$TAG
mkdir -p "$OUT"
for f in "$@"; do
  name=$(basename "$f" .3mf)
  work=$(mktemp -d)
  start=$(date +%s.%N)
  timeout 900 "$PKG/orca-slicer" --datadir "$work/datadir" --slice 0 --outputdir "$work" --export-3mf out.3mf "$f" > "$OUT/$name.log" 2>&1
  rc=$?
  end=$(date +%s.%N)
  if [ -f "$work/out.3mf" ]; then
    python3 -c "import zipfile,sys; open(sys.argv[2],'wb').write(zipfile.ZipFile(sys.argv[1]).read('Metadata/plate_1.gcode'))" "$work/out.3mf" "$OUT/$name.gcode"
  fi
  echo "$name rc=$rc slice_seconds=$(echo "$end - $start" | bc)" | tee -a "$OUT/runs.txt"
  rm -rf "$work"
done
