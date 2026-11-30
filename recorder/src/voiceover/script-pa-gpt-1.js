/**
 * Script data for clip pa-gpt-1: Programación Aumentada, episodio 02
 * (GPT personalizado 1/3), «GPT personalizado en 2026: murió y esto lo reemplaza». Remake of Bernard's
 * personal-channel video GzJwZLWyec0 «¿Qué demonios es un GPT personalizado y por dónde empiezo, carajo?» (2:54),
 * updated to ChatGPT as of 2026-11-16: custom GPTs retire on 2026-12-11 and
 * personal accounts can no longer create them, so the cat is rebuilt as a
 * project (and packaged as a plugin in part 3). Bernard records it in his OWN voice.
 *
 * Source: ~/Documents/videopipe-ideas/canal-claude-code/rehechos-gpt.md. `text`
 * is only what he says out loud; screen directions and checks live in `cue`.
 *
 * Total runtime: 174s (2:54). Each phrase gets words/2.5 s + 0.3 s, with
 * 0.5 s between phrases and 1.5 s when the beat (and the screen) changes.
 * Pace target: ~2.5 words/sec. No beat grid (not a satirical video).
 *
 * Gancho: 24 words / 9.9s
 * Beat 1 · Qué demonios es: 59 words / 25.5s
 * Beat 2 · Qué cambió: 68 words / 29.9s
 * Beat 3 · Si ya tienes GPTs: 59 words / 25.5s
 * Beat 4 · Por dónde empiezo hoy: 74 words / 32.3s
 * Beat 5 · Manos a la obra: 37 words / 15.9s
 * Beat 6 · Puente al canal: 22 words / 9.1s
 * Beat 7 · Cierre y tarea: 30 words / 13.1s
 */
export const PA_GPT_1 = {
  id: "pa-gpt-1",
  title: "Programación Aumentada · GPT personalizado 1/3",
  videoFile: "pa-gpt-1-demo.mp4",
  videoDuration: 174,
  phrases: [
    {
      id: 1,
      start: 0,
      end: 9.9,
      cue: "Beat 0 · Gancho · Pantalla: El Gato Ocultista viejo en el builder de 2025 (de la grabación original, p1-lo.mp4); corte seco a la página de ayuda de OpenAI con «December 11, 2026» resaltado",
      text: "Hace un año le hice a ChatGPT un gato satánico que lee el tarot. El once de diciembre lo matan, y no fui yo."
    },
    {
      id: 2,
      start: 11.4,
      end: 18.9,
      cue: "Beat 1 · Qué demonios es · Pantalla: Plantilla de terminal: tres cajas que se encienden una por una: INSTRUCCIONES · ARCHIVOS · HERRAMIENTAS",
      text: "Bienvenido, mortal. Un GPT personalizado era ChatGPT con tres cosas pegadas encima, y las tres te sirven todavía."
    },
    {
      id: 3,
      start: 19.4,
      end: 28.1,
      cue: "Beat 1 · Qué demonios es · Pantalla: Plantilla de terminal: tres cajas que se encienden una por una: INSTRUCCIONES · ARCHIVOS · HERRAMIENTAS",
      text: "Instrucciones, que dicen cómo se porta. Archivos, que son lo que consulta. Y herramientas, como buscar en internet o hacer imágenes."
    },
    {
      id: 4,
      start: 28.6,
      end: 36.9,
      cue: "Beat 1 · Qué demonios es · Pantalla: Plantilla de terminal: tres cajas que se encienden una por una: INSTRUCCIONES · ARCHIVOS · HERRAMIENTAS",
      text: "Con eso hacías un bot para tu chamba, para jugar o para platicar con alguien que ya sabe tu contexto."
    },
    {
      id: 5,
      start: 38.4,
      end: 46.7,
      cue: "Beat 2 · Qué cambió · Pantalla: Navegador limpio: help.openai.com «Creating and editing GPTs», resaltar «New GPT creation and publishing are not available on personal ChatGPT accounts, including Free, Go, Plus, and Pro»; luego el FAQ de retiro con «Dec 11, 2026»",
      text: "Ahora la mala noticia. Según la ayuda de OpenAI, las cuentas personales ya no pueden crear ni publicar GPTs nuevos."
    },
    {
      id: 6,
      start: 47.2,
      end: 51.5,
      cue: "Beat 2 · Qué cambió · Pantalla: Navegador limpio: help.openai.com «Creating and editing GPTs», resaltar «New GPT creation and publishing are not available on personal ChatGPT accounts, including Free, Go, Plus, and Pro»; luego el FAQ de retiro con «Dec 11, 2026»",
      text: "Eso incluye Free, Go, Plus y Pro. Ni pagando, cabrón."
    },
    {
      id: 7,
      start: 52,
      end: 60.3,
      cue: "Beat 2 · Qué cambió · Pantalla: Navegador limpio: help.openai.com «Creating and editing GPTs», resaltar «New GPT creation and publishing are not available on personal ChatGPT accounts, including Free, Go, Plus, and Pro»; luego el FAQ de retiro con «Dec 11, 2026»",
      text: "Y los que ya existen se retiran el once de diciembre de dos mil veintiséis. Sus páginas dejan de abrir."
    },
    {
      id: 8,
      start: 60.8,
      end: 68.3,
      cue: "Beat 2 · Qué cambió · Pantalla: Navegador limpio: help.openai.com «Creating and editing GPTs», resaltar «New GPT creation and publishing are not available on personal ChatGPT accounts, including Free, Go, Plus, and Pro»; luego el FAQ de retiro con «Dec 11, 2026»",
      text: "Lo que los reemplaza se llama plugin, y por dentro tiene lo mismo: instrucciones, archivos y apps conectadas."
    },
    {
      id: 9,
      start: 69.8,
      end: 78.1,
      cue: "Beat 3 · Si ya tienes GPTs · Pantalla: My GPTs en la cuenta de Bernard (perfil sin GPTs de clientes en la barra) · menú del Gato Ocultista → «Migrate to plugin» [verificar el día de grabar que el botón ya aparece en su cuenta personal]",
      text: "Si tú ya hiciste GPTs, entra a My GPTs y busca la opción de migrar a plugin antes del once."
    },
    {
      id: 10,
      start: 78.6,
      end: 87.3,
      cue: "Beat 3 · Si ya tienes GPTs · Pantalla: My GPTs en la cuenta de Bernard (perfil sin GPTs de clientes en la barra) · menú del Gato Ocultista → «Migrate to plugin» [verificar el día de grabar que el botón ya aparece en su cuenta personal]",
      text: "Las instrucciones se vuelven un skill y los archivos pasan como referencia. Las acciones con APIs no pasan: esas se rehacen."
    },
    {
      id: 11,
      start: 87.8,
      end: 95.3,
      cue: "Beat 3 · Si ya tienes GPTs · Pantalla: My GPTs en la cuenta de Bernard (perfil sin GPTs de clientes en la barra) · menú del Gato Ocultista → «Migrate to plugin» [verificar el día de grabar que el botón ya aparece en su cuenta personal]",
      text: "Tus conversaciones viejas se quedan en el historial. Lo que se muere es el GPT, no tus chats."
    },
    {
      id: 12,
      start: 96.8,
      end: 103.5,
      cue: "Beat 4 · Por dónde empiezo hoy · Pantalla: Barra lateral de ChatGPT: «New project» y, aparte, «Plugins» → Add (+) → Plugin Creator. Dos flechas: PARA TI / PARA COMPARTIR",
      text: "Entonces, ¿por dónde empiezo, carajo? Hoy hay dos caminos, y los dos hacen el mismo truco."
    },
    {
      id: 13,
      start: 104,
      end: 112.3,
      cue: "Beat 4 · Por dónde empiezo hoy · Pantalla: Barra lateral de ChatGPT: «New project» y, aparte, «Plugins» → Add (+) → Plugin Creator. Dos flechas: PARA TI / PARA COMPARTIR",
      text: "El primero es un proyecto. Tiene instrucciones y archivos, existe en todos los planes y es para tu propio uso."
    },
    {
      id: 14,
      start: 112.8,
      end: 120.7,
      cue: "Beat 4 · Por dónde empiezo hoy · Pantalla: Barra lateral de ChatGPT: «New project» y, aparte, «Plugins» → Add (+) → Plugin Creator. Dos flechas: PARA TI / PARA COMPARTIR",
      text: "El segundo es un plugin, que armas platicando con Plugin Creator, y sirve para compartir tu criatura con otros."
    },
    {
      id: 15,
      start: 121.2,
      end: 129.1,
      cue: "Beat 4 · Por dónde empiezo hoy · Pantalla: Barra lateral de ChatGPT: «New project» y, aparte, «Plugins» → Add (+) → Plugin Creator. Dos flechas: PARA TI / PARA COMPARTIR",
      text: "En esta mini serie revivimos al Gato Ocultista como proyecto, y en la tercera parte lo convertimos en plugin."
    },
    {
      id: 16,
      start: 130.6,
      end: 138.9,
      cue: "Beat 5 · Manos a la obra · Pantalla: New project → nombre «El Gato Ocultista» → icono y color. Cursor lento, sin prisa",
      text: "Le pico a nuevo proyecto, le pongo de nombre El Gato Ocultista, y escojo un icono y un color oscurito."
    },
    {
      id: 17,
      start: 139.4,
      end: 146.5,
      cue: "Beat 5 · Manos a la obra · Pantalla: New project → nombre «El Gato Ocultista» → icono y color. Cursor lento, sin prisa",
      text: "Antes ChatGPT le dibujaba un retrato infernal con velitas. Ahora es icono y color. Te aguantas, mortal."
    },
    {
      id: 18,
      start: 148,
      end: 157.1,
      cue: "Beat 6 · Puente al canal · Pantalla: Plantilla de terminal: `.claude/skills/<nombre>/SKILL.md` junto a la caja INSTRUCCIONES + ARCHIVOS; dos segundos, sin más",
      text: "Y ya que estamos: instrucciones más archivos es justo lo que en Claude Code se llama skill. De eso va este canal."
    },
    {
      id: 19,
      start: 158.6,
      end: 165.3,
      cue: "Beat 7 · Cierre y tarea · Pantalla: Plantilla de terminal `$ > tu tarea` con: «Un proyecto con nombre y una sola regla escrita». Luego «PARTE 2: GRIMORIOS»",
      text: "Tu tarea: crea un proyecto con nombre y escríbele una sola regla, la que tú quieras."
    },
    {
      id: 20,
      start: 165.8,
      end: 171.7,
      cue: "Beat 7 · Cierre y tarea · Pantalla: Plantilla de terminal `$ > tu tarea` con: «Un proyecto con nombre y una sola regla escrita». Luego «PARTE 2: GRIMORIOS»",
      text: "En la segunda parte le damos de tragar grimorios en PDF. Nos vemos, mortal."
    }
  ]
};
