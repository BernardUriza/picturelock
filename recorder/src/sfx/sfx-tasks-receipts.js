/**
 * SFX session "receipts" — foley for the PlusvalíaLeaks receipt cards (every
 * video shows documents: a page turns, a sheet slides in, a stamp lands).
 *
 * Task shape (copy this file for a new session, register it in
 * sessions-registry.js):
 *   id            snake_case, soundbank-style — becomes the folder in the zip
 *                 and the sample name in unborn (`sample:<id>`). Never rename
 *                 a task once takes exist: the takes are stored under it.
 *   title         Spanish, short.
 *   instructions  Spanish, one string per step.
 *   takes         how many takes to keep (default 6).
 *   maxSeconds    optional: the take auto-stops at this length.
 *
 * Shared advice for every task lives in `tips` (shown once at the top).
 */
export const RECEIPTS = {
  id: "receipts",
  title: "Recibos: foley de papelería",
  purpose:
    "Sonidos de documentos para las tarjetas de recibos de PlusvalíaLeaks. Cada toma buena se vuelve un sample de unborn y suena sobre el grid del video.",
  tips: [
    "Cuarto callado: apaga ventilador, aire acondicionado y refri si se escucha. Cierra la ventana.",
    "Micrófono a 20–30 cm del objeto, siempre a la misma distancia en todas las tomas.",
    "Deja ~0.5 s de silencio antes y después del sonido. Graba, espera, haz el sonido, espera, detén.",
    "Un solo gesto por toma. Si se te cruzó otro ruido, márcala como descartada y graba otra.",
    "Si sale el aviso de SATURACIÓN, aléjate un poco o hazlo más suave; una toma saturada no se puede arreglar.",
  ],
  tasks: [
    {
      id: "paper_flip",
      title: "Vuelta de página",
      instructions: [
        "Una hoja de un cuaderno o un libro con papel normal (no cartulina).",
        "Toma la esquina y voltea UNA sola página con decisión, sin arrastrarla.",
        "Varía un poco la velocidad entre tomas: unas rápidas, unas más lentas.",
      ],
      takes: 6,
      maxSeconds: 4,
    },
    {
      id: "paper_slide",
      title: "Hoja deslizada sobre la mesa",
      instructions: [
        "Una hoja suelta bocabajo sobre una mesa de madera o melamina.",
        "Con la palma plana, deslízala unos 20–30 cm hacia el micrófono en un solo movimiento.",
        "Termina el gesto quieto: no levantes la hoja al final.",
      ],
      takes: 6,
      maxSeconds: 4,
    },
    {
      id: "stamp_hit",
      title: "Golpe de sello",
      instructions: [
        "Un sello de goma sobre una hoja encima de la mesa. Si no tienes sello: un libro cerrado y golpéalo con el puño.",
        "UN golpe seco, firme, sin rebote. Deja la mano quieta después del golpe.",
        "Es el sonido más fuerte de la sesión: revisa el medidor en la primera toma y aléjate si satura.",
      ],
      takes: 6,
      maxSeconds: 3,
    },
    {
      id: "folder_drop",
      title: "Carpeta que cae sobre la mesa",
      instructions: [
        "Una carpeta o cuaderno de pasta, sostenido plano a ~20 cm sobre la mesa.",
        "Suéltalo de modo que caiga plano (que pegue toda la superficie a la vez, un solo golpe).",
        "No lo atrapes ni lo acomodes después; deja que se asiente solo.",
      ],
      takes: 6,
      maxSeconds: 3,
    },
    {
      id: "paper_tear_short",
      title: "Rasgado corto",
      instructions: [
        "Una hoja de papel bond. Haz un pequeño corte inicial en la orilla para que el rasgado arranque limpio.",
        "Rasga unos 5–10 cm en un solo tirón corto, cerca del micrófono.",
        "Usa una hoja (o una orilla nueva) para cada toma.",
      ],
      takes: 6,
      maxSeconds: 3,
    },
    {
      id: "pen_click",
      title: "Clic de pluma",
      instructions: [
        "Una pluma retráctil (de botón).",
        "Acércala a ~10 cm del micrófono: el clic es muy suave.",
        "UN clic por toma (solo bajar el botón). Si quieres el par bajar/subir, haz otra toma aparte.",
      ],
      takes: 6,
      maxSeconds: 2,
    },
  ],
};
