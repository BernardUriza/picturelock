#!/usr/bin/env bash
# Voz de una persona privada (asesora) para un video: engrosada y sin reversión simple.
# Baja tono Y formantes juntos (rubberband formant=shifted): subirle el tono después no devuelve el timbre original.
# Uso: voz_anonima.sh <entrada.ogg|mp3|wav> <salida.wav> [desde_s] [hasta_s]
# Regla: corpus/casos/como-te-venden/marco-legal-preventa.md § «Publicar las notas de voz de una asesora».
set -euo pipefail
in=$1; out=$2; from=${3:-0}; to=${4:-}
trim=(-ss "$from"); [ -n "$to" ] && trim+=(-to "$to")
ffmpeg -v error -y "${trim[@]}" -i "$in" -ac 1 -ar 48000 \
  -af "rubberband=pitch=0.74:formant=shifted:pitchq=quality,equalizer=f=140:t=q:w=1:g=3,highpass=f=70,lowpass=f=6500,acompressor=threshold=-18dB:ratio=3,loudnorm=I=-16:TP=-2" \
  "$out"
