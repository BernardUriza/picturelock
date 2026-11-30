# audiotee — captura de audio del sistema (para videopipe)

Captura el **stream digital de salida** de la Mac vía **Core Audio Process Taps**
(API nativa de Apple, macOS 14.2+). Es el complemento de audio a los proyectos de
captura de pantalla de `videopipe` (autorecorder, picturelock, recorder): sirve para
grabar cualquier audio que no se puede descargar (notas de voz de WhatsApp Web,
players sin botón de descarga, audio de una llamada, etc.) **sin driver virtual**
(nada de BlackHole) y **sin tocar la salida de audio** — funciona con audífonos o
bocinas porque toma el stream digital, no el aire.

Upstream: https://github.com/makeusabrew/audiotee (ver `README.md`).

## Máquina objetivo
Apple **M1, macOS 26 Tahoe**. Binario compilado listo en `bin/audiotee` (arm64).

## Rebuild (si hace falta)
```bash
swift build -c release        # requiere Swift 6.x (ya instalado)
cp .build/arm64-apple-macosx/release/audiotee bin/audiotee
```

## Receta: bajar una nota de voz de WhatsApp Web a archivo
1. **Arrancar captura** (pipe a ffmpeg evita el buffering de stdout que deja el .pcm en 0 bytes):
   ```bash
   bin/audiotee --sample-rate 16000 | ffmpeg -y -f s16le -ar 16000 -ac 1 -i pipe:0 out.wav
   ```
   (16 kHz mono = ideal para ASR / transcripción.)
2. **Reproducir** el audio con **click REAL** (el `.click()` de JS no cuenta como gesto
   de usuario y no arranca Web Audio → hay que usar un click de CDP/hardware). Apuntar
   SOLO a la nota **entrante** (message-in, lado izquierdo), nunca a una saliente.
3. **Detener** ~N+3 s después: `pkill -INT -f "audiotee --sample-rate"` → ffmpeg cierra el wav.
4. **Recortar** el segmento hablado:
   ```bash
   ffmpeg -i out.wav -af silencedetect=noise=-40dB:d=0.6 -f null -   # ubica [start→end]
   ffmpeg -y -i out.wav -ss <start> -to <end> -c copy nota.wav
   ffmpeg -y -i nota.wav -ar 16000 -ac 1 -b:a 64k nota.mp3
   ```
5. **Verificar ALIVE**: `ffmpeg -i nota.wav -af volumedetect -f null -` (no silencio, max ~0 dB)
   + duración correcta. Veredicto final = los oídos / el transcriptor.

## Flags útiles
- `--include-processes <PID...>` / `--exclude-processes <PID...>` — tapear solo/excepto procesos.
- `--sample-rate 8000|16000|22050|24000|32000|44100|48000` — resamplear (16k para voz).
- `--stereo`, `--mute`, `--chunk-duration <seg>`.

## Por qué esto y no extraer el blob de WhatsApp
WhatsApp Web está blindado: reproduce por Web Audio (sin `<audio>` con blob fetcheable),
el webpack no expone módulos (sin Store/DownloadManager) y el `mediaKey` para
desencriptar el `.enc` vive en el Store interno. Las 3 vías de extracción programática
están muertas; grabar la salida de hardware es la ruta que SÍ entrega archivo.
