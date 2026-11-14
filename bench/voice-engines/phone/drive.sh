#!/bin/bash
# Mac side: runs the phone benchmark matrix over adb and stores the raw rows.
#   ANDROID_SERIAL=<device> phone/drive.sh results/phone-raw.txt
set -u
OUT=${1:-results/phone-raw.txt}
D=/data/local/tmp/wb-bench
: > "$OUT"
run() { adb shell "sh $D/run.sh $*" >> "$OUT" 2>&1; }
for t in 2 4; do
  keep=0; [ "$t" = 2 ] && keep=1
  run supertonic3-steps5 en $t 1 $keep
  run kokoro-v1.0 en $t 1 $keep
  run pocket-steps5 en $t 1 $keep
done
run supertonic3-steps5 fr 2 1 1
run pocket-steps5 fr 2 1 1
# Sustained pass: the same twelve sentences four times, to see whether speed drops with heat.
run supertonic3-steps5 en 4 4 0
echo "MATRIX_DONE" >> "$OUT"
