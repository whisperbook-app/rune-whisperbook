#!/bin/bash
# Mac side of the Kitten TTS 2 Mini phone check. Waits until nobody is using the phone (screen off,
# nothing running from /data/local/tmp, thermal status 0, battery at or below MAX_TEMP tenths of a
# degree) before each block, so the runs neither disturb the owner nor start on a warm phone.
#   ANDROID_SERIAL=<device> phone/kitten_mini_drive.sh OUT.txt "int4:2 int8:2 int4:4"
# A block is WEIGHTS:THREADS[:LABEL]; the label (default: the weights) names the output folder and
# prefixes each line, so a repeated block keeps its own takes. CPUS=<hex mask> pins every block to
# those cores with taskset (e.g. CPUS=c for cpu2-3, the 3.0 GHz cores of the Snapdragon 8s Gen 4).
set -u
OUT=$1; BLOCKS=$2; MAX_TEMP=${MAX_TEMP:-310}; PIN=${CPUS:+taskset $CPUS}
D=/data/local/tmp/wb-kitten-mini
A() { adb -s "$ANDROID_SERIAL" "$@"; }
quiet() {
  A shell 'dumpsys power | grep -q "mWakefulness=Awake" && exit 1
           ps -A -o ARGS | grep -v grep | grep -q /data/local/tmp && exit 1
           [ "$(dumpsys thermalservice | grep -m1 "Thermal Status" | tr -dc 0-9)" = 0 ] || exit 1
           [ "$(dumpsys battery | grep temperature | tr -dc 0-9)" -le '"$MAX_TEMP"' ] || exit 1' 2>/dev/null
}
: > "$OUT"
for b in $BLOCKS; do
  IFS=: read -r w t l <<< "$b"; l=${l:-$w}
  until quiet; do sleep 60; done
  echo "QUIET $(date +%H:%M:%S) block=$b cpus=${CPUS:-any}" >> "$OUT"
  A shell "cd $D; mkdir -p out/$l-t$t; echo TEMP_BEFORE weights=$w threads=$t \$(dumpsys battery | grep temperature) \$(dumpsys thermalservice | grep -m1 'Thermal Status');
           LD_LIBRARY_PATH=$D $PIN ./kitten_mini_bench model-$w.onnx inputs.bin out/$l-t$t $t 3 | sed 's/^/$l /';
           echo TEMP_AFTER \$(dumpsys battery | grep temperature) \$(dumpsys thermalservice | grep -m1 'Thermal Status')" >> "$OUT" 2>&1
done
echo DRIVE_DONE >> "$OUT"
