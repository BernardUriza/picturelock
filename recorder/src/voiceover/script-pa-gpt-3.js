/**
 * Script data for clip pa-gpt-3: Programación Aumentada, episodio 04
 * (GPT personalizado 3/3), «Instrucciones en ChatGPT: dale alma a tu gato satánico». Remake of Bernard's
 * personal-channel video uu3mfwN0vY4 «¡Listo, cabrón! Dale vida a tu GPT con instrucciones chuscas y oscuras» (4:47),
 * updated to ChatGPT as of 2026-11-16: custom GPTs retire on 2026-12-11 and
 * personal accounts can no longer create them, so the cat is rebuilt as a
 * project (and packaged as a plugin in part 3). Bernard records it in his OWN voice.
 *
 * Source: ~/Documents/videopipe-ideas/canal-claude-code/rehechos-gpt.md. `text`
 * is only what he says out loud; screen directions and checks live in `cue`.
 *
 * Total runtime: 197s (3:17). Each phrase gets words/2.5 s + 0.3 s, with
 * 0.5 s between phrases and 1.5 s when the beat (and the screen) changes.
 * Pace target: ~2.5 words/sec. No beat grid (not a satirical video).
 *
 * Gancho: 15 words / 6.3s
 * Beat 1 · Dónde van: 35 words / 15.1s
 * Beat 2 · Dictar: 38 words / 16.3s
 * Beat 3 · Cómo se escriben bien: 62 words / 26.7s
 * Beat 4 · El gato, reescrito: 57 words / 24.7s
 * Beat 5 · Probar: 59 words / 25.5s
 * Beat 6 · Compartir: 39 words / 16.7s
 * Beat 7 · De proyecto a plugin: 38 words / 16.3s
 * Beat 8 · Puente al canal: 33 words / 14.3s
 * Beat 9 · Cierre y tarea: 43 words / 19.1s
 */
export const PA_GPT_3 = {
  id: "pa-gpt-3",
  title: "Programación Aumentada · GPT personalizado 3/3",
  videoFile: "pa-gpt-3-demo.mp4",
  videoDuration: 197,
  phrases: [
    {
      id: 1,
      start: 0,
      end: 6.3,
      cue: "Beat 0 · Gancho · Pantalla: Proyecto El Gato Ocultista con sus tres PDFs; el cursor abre ••• → Project settings",
      text: "Ya tiene grimorios. Ahora le falta lo importante, cabrón: el alma. O sea, las instrucciones."
    },
    {
      id: 2,
      start: 7.8,
      end: 14.9,
      cue: "Beat 1 · Dónde van · Pantalla: Project settings → campo de instrucciones vacío; texto en pantalla: «Las instrucciones del proyecto mandan sobre tus instrucciones globales»",
      text: "En el proyecto abres los tres puntitos, configuración del proyecto, y ahí está la caja de instrucciones."
    },
    {
      id: 3,
      start: 15.4,
      end: 22.9,
      cue: "Beat 1 · Dónde van · Pantalla: Project settings → campo de instrucciones vacío; texto en pantalla: «Las instrucciones del proyecto mandan sobre tus instrucciones globales»",
      text: "Lo que escribas ahí manda solo dentro del proyecto, y le gana a tus instrucciones personalizadas de siempre."
    },
    {
      id: 4,
      start: 24.4,
      end: 31.9,
      cue: "Beat 2 · Dictar · Pantalla: Ícono del micrófono en el dictado; la voz de Bernard dictando y el texto apareciendo (acelerado 2×)",
      text: "Yo dicto, porque me da hueva escribir. Le hablo al micrófono como si le explicara a un amigo."
    },
    {
      id: 5,
      start: 32.4,
      end: 40.7,
      cue: "Beat 2 · Dictar · Pantalla: Ícono del micrófono en el dictado; la voz de Bernard dictando y el texto apareciendo (acelerado 2×)",
      text: "Eres un gato ocultista que contesta con emojis de gatito, lee el tarot, dibuja pentagramas y hace amarres de mentiritas."
    },
    {
      id: 6,
      start: 42.2,
      end: 50.1,
      cue: "Beat 3 · Cómo se escriben bien · Pantalla: Help center «Writing effective instructions»: resaltar «When X happens → do Y», «Prefer positive, concrete instructions» y «include brief examples»",
      text: "Ahora, el dictado sale como sale. La ayuda de OpenAI da cuatro reglas para que tus instrucciones sí funcionen."
    },
    {
      id: 7,
      start: 50.6,
      end: 58.9,
      cue: "Beat 3 · Cómo se escriben bien · Pantalla: Help center «Writing effective instructions»: resaltar «When X happens → do Y», «Prefer positive, concrete instructions» y «include brief examples»",
      text: "Uno, pasos explícitos: cuando pase esto, haz aquello. Dos, di qué hacer, en vez de una lista eterna de prohibiciones."
    },
    {
      id: 8,
      start: 59.4,
      end: 68.9,
      cue: "Beat 3 · Cómo se escriben bien · Pantalla: Help center «Writing effective instructions»: resaltar «When X happens → do Y», «Prefer positive, concrete instructions» y «include brief examples»",
      text: "Tres, pon ejemplos de una respuesta buena y una mala. Y cuatro, usa títulos y listas para que se note qué va primero."
    },
    {
      id: 9,
      start: 70.4,
      end: 76.3,
      cue: "Beat 4 · El gato, reescrito · Pantalla: Las instrucciones del gato en pantalla, con títulos: PERSONALIDAD · CUANDO PIDAN TAROT · CUANDO PREGUNTEN DE SATANISMO · CUANDO LLEGUE UN PERRITO",
      text: "Así queda el gato. Personalidad: tierno, oscuro y un poquito mamón, como todo gato."
    },
    {
      id: 10,
      start: 76.8,
      end: 85.9,
      cue: "Beat 4 · El gato, reescrito · Pantalla: Las instrucciones del gato en pantalla, con títulos: PERSONALIDAD · CUANDO PIDAN TAROT · CUANDO PREGUNTEN DE SATANISMO · CUANDO LLEGUE UN PERRITO",
      text: "Cuando te pidan tarot, saca tres cartas y explícalas con ternura. Cuando pregunten de satanismo, consulta tus archivos y di cuál usaste."
    },
    {
      id: 11,
      start: 86.4,
      end: 95.1,
      cue: "Beat 4 · El gato, reescrito · Pantalla: Las instrucciones del gato en pantalla, con títulos: PERSONALIDAD · CUANDO PIDAN TAROT · CUANDO PREGUNTEN DE SATANISMO · CUANDO LLEGUE UN PERRITO",
      text: "Y cuando llegue un perrito, te esponjas pero no huyes. Ese detalle lo agregué en el video viejo y se quedó."
    },
    {
      id: 12,
      start: 96.6,
      end: 104.5,
      cue: "Beat 5 · Probar · Pantalla: Chat nuevo en el proyecto: «Soy un perrito y te voy a perseguir» → respuesta del gato con emojis y la cita del grimorio",
      text: "El constructor viejo te llenaba cuatro sugerencias de prueba. Aquí no, así que guarda tú tus cuatro preguntas favoritas."
    },
    {
      id: 13,
      start: 105,
      end: 112.9,
      cue: "Beat 5 · Probar · Pantalla: Chat nuevo en el proyecto: «Soy un perrito y te voy a perseguir» → respuesta del gato con emojis y la cita del grimorio",
      text: "Y la de siempre: soy un perrito y te voy a perseguir. A ver qué opina el gato satánico."
    },
    {
      id: 14,
      start: 113.4,
      end: 122.1,
      cue: "Beat 5 · Probar · Pantalla: Chat nuevo en el proyecto: «Soy un perrito y te voy a perseguir» → respuesta del gato con emojis y la cita del grimorio",
      text: "Si no cita sus archivos o se sale del personaje, no le agregues más herramientas: mejora las instrucciones y ponle ejemplos."
    },
    {
      id: 15,
      start: 123.6,
      end: 131.9,
      cue: "Beat 6 · Compartir · Pantalla: Botón Share del proyecto → acceso de chat / de edición. Luego el FAQ: «custom GPTs and their GPT pages become inaccessible»",
      text: "En el original lo publiqué en la tienda de GPTs, en la categoría de educación. Esa puerta ya está cerrada."
    },
    {
      id: 16,
      start: 132.4,
      end: 140.3,
      cue: "Beat 6 · Compartir · Pantalla: Botón Share del proyecto → acceso de chat / de edición. Luego el FAQ: «custom GPTs and their GPT pages become inaccessible»",
      text: "Un proyecto lo compartes con un enlace o invitando gente, y escoges si pueden solo chatear o también editar."
    },
    {
      id: 17,
      start: 141.8,
      end: 149.3,
      cue: "Beat 7 · De proyecto a plugin · Pantalla: Plugins → Add (+) → chat con @plugin-creator; prompt en pantalla: «Hazme un plugin del Gato Ocultista: estas instrucciones como skill y estos PDFs como referencia» [verificar el día de grabar que Plugin Creator está disponible en su plan personal; si no, grabar solo el camino de proyecto y decirlo]",
      text: "Y si lo quieres empaquetar para otros, abres Plugin Creator y le pides el plugin del Gato Ocultista."
    },
    {
      id: 18,
      start: 149.8,
      end: 158.1,
      cue: "Beat 7 · De proyecto a plugin · Pantalla: Plugins → Add (+) → chat con @plugin-creator; prompt en pantalla: «Hazme un plugin del Gato Ocultista: estas instrucciones como skill y estos PDFs como referencia» [verificar el día de grabar que Plugin Creator está disponible en su plan personal; si no, grabar solo el camino de proyecto y decirlo]",
      text: "Le das sus instrucciones como skill y sus PDFs como referencia. Para hacerlo público hay un proceso de envío aparte."
    },
    {
      id: 19,
      start: 159.6,
      end: 165.9,
      cue: "Beat 8 · Puente al canal · Pantalla: Plantilla de terminal: la palabra «skill» en la página de OpenAI junto a `.claude/skills/` de Claude Code",
      text: "Y fíjate qué palabra escogió OpenAI para las instrucciones del plugin: skill. Instrucciones con archivos."
    },
    {
      id: 20,
      start: 166.4,
      end: 173.9,
      cue: "Beat 8 · Puente al canal · Pantalla: Plantilla de terminal: la palabra «skill» en la página de OpenAI junto a `.claude/skills/` de Claude Code",
      text: "Es la misma idea que un skill de Claude Code, que es de lo que va este canal."
    },
    {
      id: 21,
      start: 175.4,
      end: 182.5,
      cue: "Beat 9 · Cierre y tarea · Pantalla: `$ > tu tarea`: «Reescribe tus instrucciones con cuando-pase-esto-haz-aquello y prueba con tus cuatro preguntas». Luego la firma del canal",
      text: "Tu tarea: reescribe tus instrucciones con cuando pase esto, haz aquello, y pruébalas con tus cuatro preguntas."
    },
    {
      id: 22,
      start: 183,
      end: 188.9,
      cue: "Beat 9 · Cierre y tarea · Pantalla: `$ > tu tarea`: «Reescribe tus instrucciones con cuando-pase-esto-haz-aquello y prueba con tus cuatro preguntas». Luego la firma del canal",
      text: "Déjame en los comentarios qué criatura hiciste. Y no, no soy furro. Ya basta."
    },
    {
      id: 23,
      start: 189.4,
      end: 194.5,
      cue: "Beat 9 · Cierre y tarea · Pantalla: `$ > tu tarea`: «Reescribe tus instrucciones con cuando-pase-esto-haz-aquello y prueba con tus cuatro preguntas». Luego la firma del canal",
      text: "Porque un mundo con más gente técnica es un mundo más habitable."
    }
  ]
};
