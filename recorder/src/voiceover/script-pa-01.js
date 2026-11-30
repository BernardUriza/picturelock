/**
 * Script data for clip pa-01 — Programación Aumentada, episodio 01:
 * «Claude Code: un agente hace mi noticiero entero». Bernard records this one
 * in his OWN voice (not Arbor).
 *
 * Source: ~/Documents/videopipe-ideas/canal-claude-code/episodio-01.md,
 * sections «Gancho» and «Guion por beats». `text` is only what he says out
 * loud, word for word; screen directions and open questions live in `cue`.
 *
 * Total runtime: 440s (7:20). Timings follow the plan's beat windows; inside
 * each beat every phrase gets words/2.5 s and the beat's leftover screen time
 * is left as equal pauses after each phrase.
 * Pace target: ~2.5 words/sec. No beat grid (not a satirical video).
 *
 * Gancho: 16 words / 5s = 3.20 wps
 * Beat 1 · La promesa: 86 words / 35s = 2.46 wps
 * Beat 2 · Chat contra agente: 68 words / 50s = 1.36 wps
 * Beat 3 · CLAUDE.md: 103 words / 70s = 1.47 wps
 * Beat 4 · Hooks: 105 words / 70s = 1.50 wps
 * Beat 5 · Skills: 96 words / 60s = 1.60 wps
 * Beat 6 · Míralo trabajar: 67 words / 60s = 1.12 wps
 * Beat 7 · Lo que el agente NO hace: 89 words / 50s = 1.78 wps
 * Beat 8 · Cierre y tarea: 62 words / 40s = 1.55 wps
 */
export const PA_01 = {
  id: "pa-01",
  title: "Programación Aumentada · Ep. 01",
  videoFile: "pa-01-demo.mp4",
  videoDuration: 440,
  phrases: [
    {
      id: 1,
      start: 0,
      end: 5,
      cue: "Gancho · Pantalla: cuadrícula del canal PlusvalíaLeaks pasando rápido; corte seco a terminal negra donde se escribe `$ > claude` · Variante si «ninguno lo edité yo» no es exacto: «Yo nada más digo qué sí y qué no: el resto lo hace esta terminal.» Recontar «casi treinta» el día de la toma.",
      text: "Este canal tiene casi treinta videos en YouTube. Ninguno lo edité yo: lo hizo esta terminal.",
    },
    {
      id: 2,
      start: 5,
      end: 7.8,
      cue: "Beat 1 · La promesa · Pantalla: terminal en ~/videopipe: `git log --oneline | wc -l` (831) y el primer commit del 2026-05-26",
      text: "Este repo nació el veintiséis de mayo.",
    },
    {
      id: 3,
      start: 7.9,
      end: 17.9,
      cue: "Beat 1 · La promesa · Pantalla: terminal en ~/videopipe: `git log --oneline | wc -l` (831) y el primer commit del 2026-05-26",
      text: "Lleva ochocientos y pico commits, y la mayoría no los escribí yo con el teclado: los escribió Claude Code mientras yo le decía qué quería.",
    },
    {
      id: 4,
      start: 18,
      end: 26.4,
      cue: "Beat 1 · La promesa · Pantalla: terminal en ~/videopipe: `git log --oneline | wc -l` (831) y el primer commit del 2026-05-26",
      text: "Hoy te enseño las tres piezas que hacen que un agente no se descarrile cuando le das un proyecto de verdad:",
    },
    {
      id: 5,
      start: 26.6,
      end: 34.2,
      cue: "Beat 1 · La promesa · Pantalla: terminal en ~/videopipe: `git log --oneline | wc -l` (831) y el primer commit del 2026-05-26",
      text: "un archivo que se llama CLAUDE.md, unos guardias que se llaman hooks y unas recetas que se llaman skills.",
    },
    {
      id: 6,
      start: 34.3,
      end: 39.9,
      cue: "Beat 1 · La promesa · Pantalla: terminal en ~/videopipe: `git log --oneline | wc -l` (831) y el primer commit del 2026-05-26",
      text: "No necesitas saber de video. Lo que necesitas es un proyecto que te importe.",
    },
    {
      id: 7,
      start: 40,
      end: 45.2,
      cue: "Beat 2 · Chat contra agente · Pantalla: `claude` se abre en el repo, prompt «¿qué hace este repo, en tres líneas?», respuesta a 4×; split con ventana de chat genérica copiando y pegando código. Diagrama flow: Tú → CLAUDE.md → agente → hooks → skills → video",
      text: "La mayoría usa la IA así: copias, pegas, te equivocas, vuelves a copiar.",
    },
    {
      id: 8,
      start: 50.9,
      end: 59.3,
      cue: "Beat 2 · Chat contra agente · Pantalla: `claude` se abre en el repo, prompt «¿qué hace este repo, en tres líneas?», respuesta a 4×; split con ventana de chat genérica copiando y pegando código. Diagrama flow: Tú → CLAUDE.md → agente → hooks → skills → video",
      text: "Un agente es otra cosa. Vive dentro de tu carpeta, lee tus archivos, corre comandos, los prueba y se equivoca solito.",
    },
    {
      id: 9,
      start: 65,
      end: 70.2,
      cue: "Beat 2 · Chat contra agente · Pantalla: `claude` se abre en el repo, prompt «¿qué hace este repo, en tres líneas?», respuesta a 4×; split con ventana de chat genérica copiando y pegando código. Diagrama flow: Tú → CLAUDE.md → agente → hooks → skills → video",
      text: "Tú dejas de ser el que teclea y te vuelves el que dirige.",
    },
    {
      id: 10,
      start: 75.9,
      end: 84.3,
      cue: "Beat 2 · Chat contra agente · Pantalla: `claude` se abre en el repo, prompt «¿qué hace este repo, en tres líneas?», respuesta a 4×; split con ventana de chat genérica copiando y pegando código. Diagrama flow: Tú → CLAUDE.md → agente → hooks → skills → video",
      text: "El problema es que un agente sin reglas es un becario con acceso a producción. Por eso existen las tres piezas.",
    },
    {
      id: 11,
      start: 90,
      end: 98,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper)",
      text: "CLAUDE.md es un archivo de texto en la raíz del repo, y Claude lo lee cada vez que abre sesión.",
    },
    {
      id: 12,
      start: 102.1,
      end: 107.7,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper)",
      text: "Ahí no van buenos deseos: van cosas que ya te dolieron. Esta, por ejemplo.",
    },
    {
      id: 13,
      start: 111.8,
      end: 117.8,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper)",
      text: "Al principio los subtítulos salían de Whisper, que es el modelo que transcribe el audio.",
    },
    {
      id: 14,
      start: 121.9,
      end: 125.1,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper) · Después de esta frase, la mascota Cursor aparte (no es tu voz): «Engine X. Me encanta.»",
      text: "Y Whisper oía \"nginx\" y escribía \"engine X\".",
    },
    {
      id: 15,
      start: 129.3,
      end: 135.7,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper)",
      text: "Ahora la regla dice que los subtítulos salen del guion y Whisper solo da los tiempos.",
    },
    {
      id: 16,
      start: 139.8,
      end: 143.8,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper)",
      text: "Desde que está escrita, no he tenido que repetirla nunca.",
    },
    {
      id: 17,
      start: 147.9,
      end: 155.9,
      cue: "Beat 3 · CLAUDE.md · Pantalla: `wc -l CLAUDE.md` (269); `sed` de «Hard-learned rules» con zoom a la regla 2 (Build SRT from the SCRIPT, not Whisper)",
      text: "Esa es la prueba de que una regla sirve: la escribes una vez y ya no la vuelves a escribir.",
    },
    {
      id: 18,
      start: 160,
      end: 164.8,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "El cuatro de noviembre se me llenó el disco a media sesión.",
    },
    {
      id: 19,
      start: 168.8,
      end: 177.6,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "Estaba bajando un video de casi tres gigas y de repente ningún comando funcionaba, porque cada comando escribe primero un archivo temporal.",
    },
    {
      id: 20,
      start: 181.6,
      end: 187.6,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "Yo ya le había dicho a Claude que revisara el disco, y se le olvidó.",
    },
    {
      id: 21,
      start: 191.6,
      end: 195.6,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "Un CLAUDE.md es un consejo: el agente lo puede olvidar.",
    },
    {
      id: 22,
      start: 199.6,
      end: 206.4,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "Un hook es un guardia: un script que corre ANTES de cada comando y lo puede bloquear.",
    },
    {
      id: 23,
      start: 210.4,
      end: 216.8,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "Este mide el disco, y si quedan menos de veinte gigas no deja descargar ni renderizar.",
    },
    {
      id: 24,
      start: 220.8,
      end: 226,
      cue: "Beat 4 · Hooks · Pantalla: `jq '.hooks | keys' .claude/settings.json`, `ls .claude/hooks/`, docstring de disco-antes-de-trabajar.py, `df -h /`; tarjeta naranja «regla que se olvida → hook que bloquea»",
      text: "Ya no se le olvida, porque ya no depende de que se acuerde.",
    },
    {
      id: 25,
      start: 230,
      end: 237.6,
      cue: "Beat 5 · Skills · Pantalla: `ls .claude/skills/satirical-tiktok/scripts/`; `grep -n \"^## \"` del SKILL.md con los pasos 0 a 7; `wc -l` (850)",
      text: "Los primeros ocho videos los hice a mano con el agente, y cada uno reconstruyó medio proceso desde cero.",
    },
    {
      id: 26,
      start: 241.2,
      end: 248.8,
      cue: "Beat 5 · Skills · Pantalla: `ls .claude/skills/satirical-tiktok/scripts/`; `grep -n \"^## \"` del SKILL.md con los pasos 0 a 7; `wc -l` (850) · [Confirmar cómo nació el skill antes de grabar]",
      text: "Entonces le dije: escribe la receta. Un skill es eso, una receta en Markdown con sus scripts al lado.",
    },
    {
      id: 27,
      start: 252.4,
      end: 259.2,
      cue: "Beat 5 · Skills · Pantalla: `ls .claude/skills/satirical-tiktok/scripts/`; `grep -n \"^## \"` del SKILL.md con los pasos 0 a 7; `wc -l` (850)",
      text: "Ahora cuando digo \"otro video sobre tal tema\", Claude la abre y sigue los pasos en orden.",
    },
    {
      id: 28,
      start: 262.8,
      end: 270.4,
      cue: "Beat 5 · Skills · Pantalla: `ls .claude/skills/satirical-tiktok/scripts/`; `grep -n \"^## \"` del SKILL.md con los pasos 0 a 7; `wc -l` (850)",
      text: "Primero los hechos con recibos, luego el guion, las imágenes, la música, la voz, la mezcla y la subida.",
    },
    {
      id: 29,
      start: 274,
      end: 277.6,
      cue: "Beat 5 · Skills · Pantalla: `ls .claude/skills/satirical-tiktok/scripts/`; `grep -n \"^## \"` del SKILL.md con los pasos 0 a 7; `wc -l` (850)",
      text: "Fíjate en el paso cero: los hechos van primero.",
    },
    {
      id: 30,
      start: 281.2,
      end: 286.4,
      cue: "Beat 5 · Skills · Pantalla: `ls .claude/skills/satirical-tiktok/scripts/`; `grep -n \"^## \"` del SKILL.md con los pasos 0 a 7; `wc -l` (850)",
      text: "Un agente que escribe rápido y verifica después es una máquina de inventar.",
    },
    {
      id: 31,
      start: 290,
      end: 292.4,
      cue: "Beat 6 · Míralo trabajar · Pantalla: `uv run picturelock --help`; timelapse 20× de una sesión real pidiendo el Short de un video ya público (golf o fibras); llamadas a herramientas pasando; termina con el MP4 abriéndose",
      text: "Esto ya es el agente solito.",
    },
    {
      id: 32,
      start: 300.7,
      end: 310.3,
      cue: "Beat 6 · Míralo trabajar · Pantalla: `uv run picturelock --help`; timelapse 20× de una sesión real pidiendo el Short de un video ya público (golf o fibras); llamadas a herramientas pasando; termina con el MP4 abriéndose",
      text: "Lee la receta, busca las imágenes primero en mi galería, arma los cortes sobre el ritmo de la música, mezcla la voz y masteriza.",
    },
    {
      id: 33,
      start: 318.6,
      end: 329.8,
      cue: "Beat 6 · Míralo trabajar · Pantalla: `uv run picturelock --help`; timelapse 20× de una sesión real pidiendo el Short de un video ya público (golf o fibras); llamadas a herramientas pasando; termina con el MP4 abriéndose",
      text: "Cuando algo es largo y de investigación, lanza un subagente, que es otro Claude con su propia tarea, para que la conversación principal no se llene de basura.",
    },
    {
      id: 34,
      start: 338.1,
      end: 341.7,
      cue: "Beat 6 · Míralo trabajar · Pantalla: `uv run picturelock --help`; timelapse 20× de una sesión real pidiendo el Short de un video ya público (golf o fibras); llamadas a herramientas pasando; termina con el MP4 abriéndose",
      text: "Yo aquí no estoy haciendo nada. Bueno, estoy viendo.",
    },
    {
      id: 35,
      start: 350,
      end: 357.6,
      cue: "Beat 7 · Lo que el agente NO hace · Pantalla: `ls .claude/rules/` mostrando solo disco.md, security.md e ideas-se-anotan-ya.md; `sed -n 1,12p .claude/rules/private/ideas-se-anotan-ya.md`",
      text: "Lo que no delego es decidir. Qué tema, qué sí es cierto, qué se publica y qué tono lleva.",
    },
    {
      id: 36,
      start: 360.5,
      end: 368.5,
      cue: "Beat 7 · Lo que el agente NO hace · Pantalla: `ls .claude/rules/` mostrando solo disco.md, security.md e ideas-se-anotan-ya.md; `sed -n 1,12p .claude/rules/private/ideas-se-anotan-ya.md`",
      text: "Cada regla de esta carpeta nació de un error, y casi siempre el error fue mío por no haberlo escrito.",
    },
    {
      id: 37,
      start: 371.4,
      end: 378.2,
      cue: "Beat 7 · Lo que el agente NO hace · Pantalla: `ls .claude/rules/` mostrando solo disco.md, security.md e ideas-se-anotan-ya.md; `sed -n 1,12p .claude/rules/private/ideas-se-anotan-ya.md`",
      text: "Esta, por ejemplo, dice que si le doy una idea, la anota antes de ponerse a investigar.",
    },
    {
      id: 38,
      start: 381,
      end: 389.8,
      cue: "Beat 7 · Lo que el agente NO hace · Pantalla: `ls .claude/rules/` mostrando solo disco.md, security.md e ideas-se-anotan-ya.md; `sed -n 1,12p .claude/rules/private/ideas-se-anotan-ya.md`",
      text: "¿Por qué? Porque una vez le di una idea, se quedó en el contexto, el contexto se compactó y la idea desapareció.",
    },
    {
      id: 39,
      start: 392.7,
      end: 397.1,
      cue: "Beat 7 · Lo que el agente NO hace · Pantalla: `ls .claude/rules/` mostrando solo disco.md, security.md e ideas-se-anotan-ya.md; `sed -n 1,12p .claude/rules/private/ideas-se-anotan-ya.md`",
      text: "El agente no tiene memoria si tú no se la construyes.",
    },
    {
      id: 40,
      start: 400,
      end: 404.8,
      cue: "Beat 8 · Cierre y tarea · Pantalla: plantilla de terminal con `$ > tu tarea` y las 3 líneas; luego recuadro naranja «[ LIVE ] > JUEVES 8:00 PM (MX)» y rojo «_ VEN, TE ESPERO.»",
      text: "Tu tarea: abre tu proyecto, crea un CLAUDE.md y escríbele tres reglas.",
    },
    {
      id: 41,
      start: 407.8,
      end: 411,
      cue: "Beat 8 · Cierre y tarea · Pantalla: plantilla de terminal con `$ > tu tarea` y las 3 líneas; luego recuadro naranja «[ LIVE ] > JUEVES 8:00 PM (MX)» y rojo «_ VEN, TE ESPERO.»",
      text: "No reglas bonitas, reglas que ya te costaron.",
    },
    {
      id: 42,
      start: 414.1,
      end: 419.7,
      cue: "Beat 8 · Cierre y tarea · Pantalla: plantilla de terminal con `$ > tu tarea` y las 3 líneas; luego recuadro naranja «[ LIVE ] > JUEVES 8:00 PM (MX)» y rojo «_ VEN, TE ESPERO.»",
      text: "En el siguiente video lo instalamos desde cero, para quien todavía no lo tiene.",
    },
    {
      id: 43,
      start: 422.7,
      end: 429.1,
      cue: "Beat 8 · Cierre y tarea · Pantalla: plantilla de terminal con `$ > tu tarea` y las 3 líneas; luego recuadro naranja «[ LIVE ] > JUEVES 8:00 PM (MX)» y rojo «_ VEN, TE ESPERO.»",
      text: "Y el jueves a las ocho estoy en vivo: trae tu proyecto y lo armamos juntos.",
    },
    {
      id: 44,
      start: 432.2,
      end: 437,
      cue: "Beat 8 · Cierre y tarea · Pantalla: plantilla de terminal con `$ > tu tarea` y las 3 líneas; luego recuadro naranja «[ LIVE ] > JUEVES 8:00 PM (MX)» y rojo «_ VEN, TE ESPERO.»",
      text: "Porque un mundo con más gente técnica es un mundo más habitable.",
    },
  ],
};
