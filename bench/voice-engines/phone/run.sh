#!/system/bin/sh
# Phone side of the voice-engine benchmark. Runs under adb shell.
#   run.sh ENGINE LANG THREADS [REPEATS] [KEEP_AUDIO]
# Synthesizes every sentence in txt/LANG_NN.txt, one process per sentence, and
# prints one ROW line per sentence. Each process loads the model afresh, so
# "gen_s" is the generation time the tool reports and "proc_cs" is the whole
# process in hundredths of a second (the shell has 32-bit arithmetic).
D=/data/local/tmp/wb-bench
E=$1; L=$2; T=$3; REP=${4:-1}; KEEP=${5:-0}
# The runtime library path applies to the synthesizer only, not to helper commands.
# lib/ holds libc++_shared.so from Android NDK r30 (the binary needs a recent one).
BIN=$D/bin/sherpa-onnx-offline-tts
M=$D/models

case $E in
  pocket-steps5|pocket-steps2)
    P=$M/pocket
    if [ "$L" = fr ]; then REF=$P/fr10.wav; else REF=$P/bria10.wav; fi
    if [ "$E" = pocket-steps2 ]; then S=2; else S=5; fi
    ARGS="--pocket-lm-flow=$P/lm_flow.int8.onnx --pocket-lm-main=$P/lm_main.int8.onnx --pocket-encoder=$P/encoder.onnx --pocket-decoder=$P/decoder.int8.onnx --pocket-text-conditioner=$P/text_conditioner.onnx --pocket-vocab-json=$P/vocab.json --pocket-token-scores-json=$P/token_scores.json --reference-audio=$REF --num-steps=$S" ;;
  kokoro-v1.0)
    K=$M/kokoro
    if [ "$L" = fr ]; then SID=30; else SID=3; fi
    ARGS="--kokoro-model=$K/model.int8.onnx --kokoro-voices=$K/voices.bin --kokoro-tokens=$K/tokens.txt --kokoro-lexicon=$K/lexicon-us-en.txt,$K/lexicon-zh.txt --sid=$SID" ;;
  supertonic3-steps5)
    S=$M/supertonic
    ARGS="--supertonic-duration-predictor=$S/duration_predictor.int8.onnx --supertonic-text-encoder=$S/text_encoder.int8.onnx --supertonic-vector-estimator=$S/vector_estimator.int8.onnx --supertonic-vocoder=$S/vocoder.int8.onnx --supertonic-tts-json=$S/tts.json --supertonic-unicode-indexer=$S/unicode_indexer.bin --supertonic-voice-style=$S/voice.bin --lang=$L --num-steps=5 --sid=0" ;;
  *) echo "unknown engine $E"; exit 2 ;;
esac

temp() { dumpsys battery | grep temperature | tr -dc 0-9; }
status() { dumpsys thermalservice 2>/dev/null | grep -m1 "Thermal Status" | tr -dc 0-9; }

echo "BEGIN engine=$E lang=$L threads=$T battery_temp=$(temp) thermal_status=$(status) t=$(date +%s)"
r=0
while [ $r -lt $REP ]; do
  for f in $D/txt/${L}_*.txt; do
    i=${f##*_}; i=${i%.txt}
    TXT="$(cat $f)"
    OUT=$D/out/$E-$L-t$T-$i.wav
    LOG=$D/out/log-$E-$L-$T.txt
    read u0 _ < /proc/uptime; c0=${u0%.*}${u0#*.}
    LD_LIBRARY_PATH=$D/lib $BIN $ARGS --num-threads=$T --output-filename=$OUT "$TXT" > $LOG 2>&1 &
    pid=$!
    hwm=0
    while kill -0 $pid 2>/dev/null; do
      v=$(grep VmHWM /proc/$pid/status 2>/dev/null | tr -dc 0-9)
      [ -n "$v" ] && hwm=$v
      sleep 0.1
    done
    wait $pid; rc=$?
    read u1 _ < /proc/uptime; c1=${u1%.*}${u1#*.}
    gen=$(grep "Elapsed seconds" $LOG | sed 's/[^0-9.]//g')
    aud=$(grep "Audio duration" $LOG | sed 's/[^0-9.]//g')
    echo "ROW engine=$E lang=$L threads=$T rep=$r i=$i chars=$(wc -m < $f) rc=$rc proc_cs=$(( c1 - c0 )) gen_s=$gen audio_s=$aud hwm_kb=$hwm"
    [ "$KEEP" = 1 ] || rm -f $OUT
  done
  r=$((r + 1))
done
echo "END engine=$E lang=$L threads=$T battery_temp=$(temp) thermal_status=$(status) t=$(date +%s)"
