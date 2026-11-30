/**
 * Script data for clip pa-gpt-2: Programación Aumentada, episodio 03
 * (GPT personalizado 2/3), «Archivos en ChatGPT: alimenta a tu bot con grimorios». Remake of Bernard's
 * personal-channel video cgNlRwEaK0g «Sube de nivel, mortal: alimenta a tu GPT con grimorios y PDF satánicos» (2:44),
 * updated to ChatGPT as of 2026-11-16: custom GPTs retire on 2026-12-11 and
 * personal accounts can no longer create them, so the cat is rebuilt as a
 * project (and packaged as a plugin in part 3). Bernard records it in his OWN voice.
 *
 * Source: ~/Documents/videopipe-ideas/canal-claude-code/rehechos-gpt.md. `text`
 * is only what he says out loud; screen directions and checks live in `cue`.
 *
 * Total runtime: 162s (2:42). Each phrase gets words/2.5 s + 0.3 s, with
 * 0.5 s between phrases and 1.5 s when the beat (and the screen) changes.
 * Pace target: ~2.5 words/sec. No beat grid (not a satirical video).
 *
 * Gancho: 15 words / 6.3s
 * Beat 1 · Qué es conocimiento: 43 words / 18.3s
 * Beat 2 · Subir los grimorios: 60 words / 25.9s
 * Beat 3 · Qué archivos sirven: 37 words / 15.9s
 * Beat 4 · Lo que NO se le da de comer: 40 words / 17.1s
 * Beat 5 · Herramientas: 56 words / 24.3s
 * Beat 6 · Prueba: 40 words / 17.1s
 * Beat 7 · Puente al canal: 21 words / 8.7s
 * Beat 8 · Cierre y tarea: 31 words / 13.5s
 */
export const PA_GPT_2 = {
  id: "pa-gpt-2",
  title: "Programación Aumentada · GPT personalizado 2/3",
  videoFile: "pa-gpt-2-demo.mp4",
  videoDuration: 162,
  phrases: [
    {
      id: 1,
      start: 0,
      end: 6.3,
      cue: "Beat 0 · Gancho · Pantalla: El proyecto El Gato Ocultista vacío; zoom a «Add files»",
      text: "Un gato sin grimorios es nomás un gato. Hoy le damos de tragar PDFs satánicos."
    },
    {
      id: 2,
      start: 7.8,
      end: 16.1,
      cue: "Beat 1 · Qué es conocimiento · Pantalla: Help center «Creating and editing GPTs» → sección Knowledge, resaltar «Use knowledge for reference material, not rules or behavior»",
      text: "Primero lo que sí es. Los archivos son material de consulta: lo que tu bot lee cuando le preguntas algo."
    },
    {
      id: 3,
      start: 16.6,
      end: 26.1,
      cue: "Beat 1 · Qué es conocimiento · Pantalla: Help center «Creating and editing GPTs» → sección Knowledge, resaltar «Use knowledge for reference material, not rules or behavior»",
      text: "No son reglas. La propia ayuda de OpenAI lo dice: el tono y las reglas van en las instrucciones, no en los archivos."
    },
    {
      id: 4,
      start: 27.6,
      end: 35.1,
      cue: "Beat 2 · Subir los grimorios · Pantalla: Proyecto → Add files → selector con una carpeta limpia GRIMORIOS (solo los PDFs de satanismo, nada más en la carpeta) [grabar en usuario limpio: el original mostraba archivos personales en el selector]",
      text: "En el proyecto le picas a agregar archivos. Aguanta PDFs, documentos, hojas de cálculo, imágenes, o texto pegado."
    },
    {
      id: 5,
      start: 35.6,
      end: 44.7,
      cue: "Beat 2 · Subir los grimorios · Pantalla: Proyecto → Add files → selector con una carpeta limpia GRIMORIOS (solo los PDFs de satanismo, nada más en la carpeta) [grabar en usuario limpio: el original mostraba archivos personales en el selector]",
      text: "Le subo sus lecturas: un PDF sobre la Iglesia de Satán, uno de satanismo ateo y los once puntos del poder luciferino."
    },
    {
      id: 6,
      start: 45.2,
      end: 53.5,
      cue: "Beat 2 · Subir los grimorios · Pantalla: Proyecto → Add files → selector con una carpeta limpia GRIMORIOS (solo los PDFs de satanismo, nada más en la carpeta) [grabar en usuario limpio: el original mostraba archivos personales en el selector]",
      text: "Cuántos archivos le caben depende de tu plan. En el video viejo dije diez; en los GPTs ya eran veinte."
    },
    {
      id: 7,
      start: 55,
      end: 62.9,
      cue: "Beat 3 · Qué archivos sirven · Pantalla: Split: un PDF con columnas y tablas contra un .txt limpio con el mismo texto; marcar el limpio con ✓",
      text: "Truco de brujo viejo: el texto limpio se lee mejor que un PDF lleno de columnas, tablas y dibujitos."
    },
    {
      id: 8,
      start: 63.4,
      end: 70.9,
      cue: "Beat 3 · Qué archivos sirven · Pantalla: Split: un PDF con columnas y tablas contra un .txt limpio con el mismo texto; marcar el limpio con ✓",
      text: "Yo antes imprimía desde Word a PDF. Funciona, pero un texto plano le cuesta menos trabajo al modelo."
    },
    {
      id: 9,
      start: 72.4,
      end: 79.9,
      cue: "Beat 4 · Lo que NO se le da de comer · Pantalla: Plantilla de terminal en rojo: «NO: capturas con datos de otras personas · NO: denuncias ajenas · NO: contraseñas»",
      text: "Y una corrección mía. En el original les dije que subieran evidencias y hasta denuncias. Mejor no, mortal."
    },
    {
      id: 10,
      start: 80.4,
      end: 89.5,
      cue: "Beat 4 · Lo que NO se le da de comer · Pantalla: Plantilla de terminal en rojo: «NO: capturas con datos de otras personas · NO: denuncias ajenas · NO: contraseñas»",
      text: "Lo que subes lo lee una empresa. Nada de capturas con datos de otras personas ni nada que no quieras ver filtrado."
    },
    {
      id: 11,
      start: 91,
      end: 98.9,
      cue: "Beat 5 · Herramientas · Pantalla: Composer del proyecto → menú + con búsqueda web y creación de imágenes",
      text: "Las herramientas siguen ahí: búsqueda en internet, creación de imágenes, canvas. En un proyecto se usan desde el más."
    },
    {
      id: 12,
      start: 99.4,
      end: 106.5,
      cue: "Beat 5 · Herramientas · Pantalla: Composer del proyecto → menú + con búsqueda web y creación de imágenes",
      text: "Mi consejo de siempre: la búsqueda web a veces lo distrae y se le olvida su grimorio."
    },
    {
      id: 13,
      start: 107,
      end: 115.3,
      cue: "Beat 5 · Herramientas · Pantalla: Composer del proyecto → menú + con búsqueda web y creación de imágenes",
      text: "Por eso en las instrucciones le vamos a decir que consulte primero sus archivos y luego, si hace falta, internet."
    },
    {
      id: 14,
      start: 116.8,
      end: 124.3,
      cue: "Beat 6 · Prueba · Pantalla: Chat nuevo dentro del proyecto: «¿Qué dice LaVey de los perros?» → la respuesta citando el PDF",
      text: "Ahora la prueba de fuego: le pregunto algo que solo está en sus archivos, y no en internet."
    },
    {
      id: 15,
      start: 124.8,
      end: 133.9,
      cue: "Beat 6 · Prueba · Pantalla: Chat nuevo dentro del proyecto: «¿Qué dice LaVey de los perros?» → la respuesta citando el PDF",
      text: "Si te responde con el grimorio, ya comió. Si te inventa, revisa que el archivo sea texto y no una foto escaneada."
    },
    {
      id: 16,
      start: 135.4,
      end: 144.1,
      cue: "Beat 7 · Puente al canal · Pantalla: Plantilla de terminal: árbol de una carpeta de skill con `SKILL.md` y `references/`; dos segundos",
      text: "Esto mismo, en Claude Code, son los archivos de referencia de un skill: lo que el agente lee cuando le toca."
    },
    {
      id: 17,
      start: 145.6,
      end: 152.3,
      cue: "Beat 8 · Cierre y tarea · Pantalla: `$ > tu tarea`: «Tres archivos de texto limpio + una pregunta que solo esté ahí». Luego «PARTE 3: EL ALMA»",
      text: "Tu tarea: súbele tres archivos de texto limpio y pregúntale algo que solo esté en ellos."
    },
    {
      id: 18,
      start: 152.8,
      end: 159.1,
      cue: "Beat 8 · Cierre y tarea · Pantalla: `$ > tu tarea`: «Tres archivos de texto limpio + una pregunta que solo esté ahí». Luego «PARTE 3: EL ALMA»",
      text: "En la tercera parte le ponemos alma, o sea instrucciones, y lo soltamos al mundo."
    }
  ]
};
