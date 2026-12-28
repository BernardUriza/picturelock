---
name: satirical-tiktok
description: Make a ~63 s satirical, sourced TikTok for the PlusvalíaLeaks series (@plusvalialeaks) end to end — fact base with receipts, script on the 72 BPM grid, Wikimedia stills turned into vertical Ken Burns clips, an unborn music bed, ONE Arbor voice take, mix, master, captions, cover, caption text and upload. Use when Bernard asks for "otro video", "uno sobre <tema/empresa>", a TikTok for the series, or hands over a news link to turn into a video.
---

# Satirical TikTok (PlusvalíaLeaks) — the whole line, once

Previous videos (burbuja, especulación, gentri, pacto, tulum, vidanta, cambiazo, denuncia)
each rebuilt half of this inline. Don't. Every step below has its command; the inline parts now live in
`scripts/`. Reference implementations: `picturelock/{sources,script,description,credits}-tulum.md|js`
and the `-vidanta` set (vidanta also has `shots/vidanta.json` and `music/vidanta.json`).

All paths are relative to `picturelock/` unless they start with `~` or `.claude`.
`<id>` = the short video id (`tulum`, `vidanta`); the voiceover bundle is `<id>-demo`.

## 0. Facts first — the video is only as good as its receipts

A news link is a lead, not a fact. Before writing one line of script:

1. Read the link, then look for **what happened next**: the company's reply, a lawsuit, a
   ruling, a PROFEPA/SEMARNAT act. Research it yourself (web search, research agents) and
   open every URL. **Gemini is read-only since 2026-10-26** (Bernard: "ya ve deprecando gemini
   para siempre, fue un asco… hazlo solo lectura"): its old threads may be READ as leads
   (`gemini.mjs read` / `list`), never asked again (no `ask`). Images are the one exception
   (`gemini.mjs image`, Nano Banana; Bernard, same day: "nano banana entonces solo escritura ahí").
2. Write `corpus/casos/<tema>/sources-<id>.md` with **Verified / Fragile / Unchecked** (copy
   sources-tulum.md's shape; the theme directory is shared by every video on that topic, see
   `corpus/README.md`). Only Verified lines are narrated or put on cards.
3. Contested claims go to Fragile and are narrated as "X lo acusó; Y lo niega y lo demandó",
   never as fact. If the subject sued the outlet for saying it (Vidanta v. MCCI, daño
   moral), the channel would inherit that suit.
4. Primary documents beat press. A **punto de acuerdo in the Cámara's SIL**
   (`sil.gobernacion.gob.mx/Archivos/Documentos/...pdf`) quoted PROFEPA's order, resolution
   number, fines and the scientific estimate — search `site:sil.gobernacion.gob.mx`. Fetch PDFs
   with `curl -s -o <scratch>/x.pdf` + `pdftotext` (WebFetch chokes on its certificate).
5. Name exactly what the source names: the fined companies (not "Vidanta" when PROFEPA fined
   two subsidiaries), the species (the dead birds were **vencejos**, not golondrinas), the
   date precision the source supports. Arithmetic of your own ("~700 pesos por ave") is
   labelled as derived in sources.
6. Images are illustrative: no logo, property or identifiable person of the subject over a
   line it is not about; the caption says so.
7. **The channel holds evidence; it is never the victim.** Even when the receipts are Bernard's
   own (the cambiazo lease), the voice says "tenemos las pruebas de una inmobiliaria que lo
   hizo", not "a este canal se lo hicieron" (Bernard, 2026-10-07: "no decir que me lo
   hicieron"). Same for intent: narrate what the documents show, never why someone did it.
8. **A coagent draft is a lead too.** Its framing ("monopolio", "protege a los estafadores",
   naming the agency in the pinned comment) goes through Verified/Fragile like any headline.
9. **Private documents as receipts** (contracts, chats): quote each claim from the document
   that PROVES it, not from a summary or a third document. The cambiazo evidence file compared
   the PDF against a convenio's transcription; "12 meses forzosos" was only Verified after it
   was found in the SIGNED scan. Scans have no text layer: `pdftoppm -r 200 -png` +
   `tesseract <page> stdout -l spa` (`tsv` gives the line boxes the receipt crop needs).
   sources-<id>.md names the files by size + SHA256 prefix; the documents never enter the repo.
10. **An interviewed source is a lead too** (Morelia, 2026-10-18: a friend who lived there gave
    the whole map, and 3 of his concrete claims failed — the river "moved in the 70s–80s" was
    rectified in 1934–39; the Ramírez "amparos" against the road had no record; Cinemex never
    owned Altozano). Ask for places, years and names, search each one, and send the source back
    what the documents say (he corrected himself on FAME). His lived scenes ("el cerro en llamas
    desde la ventana") are testimony: quoted, anonymous ("un exvecino de <colonia>"), with his
    written OK to be quoted and his review of the quotes before the take. A homicide or crime
    claim about a named person goes to Never unless a court record backs it.
11. **Public databases first, transparency for the gaps.** Most receipts are already online:
    Semarnat MIA PDFs (`apps1.semarnat.gob.mx:8443/dgiraDocs/documentos/<edo>/…`, key in the
    Gaceta Ecológica), ASF audits (`asf.gob.mx/Trans/Informes/IR<año>…`), the state Periódico
    Oficial (Michoacán: POST to `periodicooficial.segob.michoacan.gob.mx/periodico/portal/
    ajax_busqueda_archivo_digital.php` with `texto=`, then `ajax_carga_expedientes.php` →
    `pdfperiodico.php?<periodico_url>`), Conagua REPDA, `ordenjuridico.gob.mx` for municipal
    rules. A PNT request takes 20 + 10 business days and appeals were 99.6% dismissed in 2025
    (Artículo 19): draft the requests into a file for Bernard to file; never wait on them.
12. **Check the defamation law of the state the video is about.** Michoacán punishes "ataques
    al honor" with 3–5 years (CP arts. 192–193; first arrest Dec 2025 for Facebook posts about
    an official). Under it: no crime attributed to a named person or company, no intent, "según
    X", the source's name off screen when the step is the riskiest, and sources-<id>.md kept as
    the verification file. SCJN protects harsh criticism on public-interest topics (actual
    malice), but the bar drops for private companies.

## 1. Script on the grid

- 72 BPM (beat = 25 frames at 30 fps), 19 bars = 76 beats = **63.333 s**. Intro 2 beats of
  picture + music with no voice; outro 4 beats where the music plays a register more and dies.
- **The ChatGPT coagent writes the script; Claude feeds it and audits it.** Bernard, 2026-10-20:
  "no lo escribas tú! pon a pensar a [otro modelo], tú sólo dale todo: recibos, imágenes y datos".
  Until 2026-10-26 that was Gemini Pro (marcha, imss, torrepatria); Gemini is now read-only (its
  canned refusals sank the sanmiguel package, chat 9bbc2fb97b46b0e4). Claude's job is the
  expediente: `sources-<id>.md` (Verified/Never), the Inserts table with verbatim spans,
  descriptions of Bernard's own footage, the format proposal and the hard rules of this section,
  in one package (shape: `$VIDEOPIPE_PRIVATE/sanmiguel/coagente/paquete-guion.txt`).
  The package goes to the script coagent **only through AIRE** (Bernard, 2026-10-26: "DESINSTALA
  CODEX AHORA, y solo debes usar el coagente de guion astra, a través de AIRE"): AIRE runs GPT-6
  Astra on Bernard's ChatGPT plan, on this Mac (free-intelligence, AIRE backlog #52). Until #52
  ships there is **no script transport**: stop and tell Bernard. Never Codex directly (uninstalled
  the same day), never `coagent.mjs` scraping chatgpt.com (the ChatGPT Terms, 2026-01-01, forbid
  extracting Output programmatically), never `/coagent` or a hand paste through the
  chrome-devtools MCP. vidrios (2026-10-26) was the one direct Codex run, before the rule.
- **HARD RULE: the coagent must be on GPT-6 Astra Medium.** AIRE's turn must report that model and
  effort; anything else = discard the reply and tell Bernard.
- **The coagent writes once; Claude curates what the audit finds.** Wrong facts, causality the
  receipts do not support, phrases over 2.7 wps, inserts over 15 s, overlaps on the grid: Claude
  fixes them directly in `script-<id>.js` and keeps the draft's arc, voice and jokes. No correction
  rounds go back; the package goes again only if the whole arc is unusable (Bernard, 2026-10-21,
  IMSS: "no me voy a pasar yendo y viniendo… cuando ya hizo el trabajo duro… ahora lo que te toca
  es a ti curar eso"). Audit every line against the receipts and the grid before it enters the repo.
- `script-<id>.js` (shape of script-tulum.js): every `start`/`end` on a beat (multiples of
  0.8333), shots listed in the header comment, one `cue` per phrase.
- Hook = the most visceral verified fact, not the chronology. Close on a short line.
- **The "course" / iceberg format** (Morelia, 2026-10-18, `script-morelia.js`): "Cómo hacer
  política en <ciudad> en 10 pasos", each step darker. The narrator is a deadpan instructor who
  never winks; each step is an abuse phrased as a professional skill ("Paso 5: que te audite la
  ASF y no pase nada") and its punchline is the DOCUMENT on screen right after. Trios 1–3/4–6/7–9
  where the third breaks the pattern; step 10 calls back step 1. The cat is the straight man: it
  reacts to the receipt, never to the joke, and stops reacting at the bottom. Intro ≤ 30 s
  promising the bottom; chapter titles never reveal step 10.
- **Narrate, don't list** (Bernard on Casas v1, 2026-10-08: "no se entiende… qué era parada…
  necesitamos más narración, que una cosa naturalmente te lleve a la otra"). A long video is
  chapters (5–6 "lecciones" with a title, not 13 "paradas"); each chapter opens saying what it is
  about and its last line is the BRIDGE to the next (Casas: "aterrizas y no hay ni a quién
  pedirle direcciones" → "en Tijuana es al revés: ahí sí hay vecinos"). Only the chapter openers
  are `"accent"` shots (crash + double bell) and get a title card; every other cut is `"quiet"`.
  When every shot is an accent, nothing separates anything.
- **No phrase may end hanging.** "…se venden y luego, a ver." reads as a cut-off take in Arbor's
  flat delivery (Casas v2): every phrase lands on a period ("…y se construyen después. A veces.").
- **Expose the modus operandi; propose nothing.** No advice, no "cómo defenderte", no CTA:
  Bernard cut the cambiazo's last three lines ("la defensa cabe en tu celular…") with "se
  escucha feo y ya pierde el tono… solo exponer el modus y no proponer nada". End on the
  strongest receipt, held to the end of the video. Same for the caption: receipts, no tips.
- **Length follows the content, in whole bars.** 19 bars (63.3 s) is the default, not a
  quota: the cambiazo shipped at 14 bars = 56 beats = 46.667 s. Frame target everywhere below
  is beats × 25 (1900 for 19 bars, 1400 for 14). Shortening a rendered video: shrink
  `bars`, cut the steps arrays to beats × (24/quant), shift the outro bells to the new end.
- Say each clause's EFFECT in everyday words ("le permite invadir tu casa"), never the
  contract's legalese ("autoriza las visitas" — Bernard: "NO SE ENTIENDE"). The literal clause
  belongs on the receipt card, not in the voice.
- **Numbers in DIGITS in the script** ("868 mil pesos", "700", "2024"), never spelled out.
  split-take matches script words to Whisper words BY COUNT, and Whisper writes digits:
  "ochocientos sesenta y ocho mil" (5 words) vs "868 mil" (2) shifted every later cut in the
  first Vidanta take; the captions (built from the script) read better in digits too.
  **The TAKE is the opposite:** the Arbor mirror GPT misreads digits (Bernard, 2026-10-07:
  "no '732', sí 'setecientos treinta y dos'; no '1997', sí 'mil novecientos noventa y
  siete'"), so `phrases.mjs ... take` spells every number out in Spanish (thousands, millions,
  decimals, percentages, gender from the next noun) and Whisper turns them back into digits,
  which keeps the 1:1 word count with the script. `take digits` is the old behaviour.
- Check: `node ../.claude/skills/satirical-tiktok/scripts/phrases.mjs script-<id>.js check`
  (exit 1 on OFF-GRID or > 2.7 words/sec; 2.5 is the target).
- `description-<id>.md` (copy the skill's `description-template.md`): one keyword paragraph, the
  receipts with URLs, the illustrative/synthetic-voice disclaimer, then the hashtags below.
- **Hashtags are measured, not guessed** (Bernard, 2026-10-07). 5–7 per video, three layers:
  1. `#PlusvaliaLeaks`, always (the brand: 0 videos, it stays).
  2. Two or three BIG, on-topic communities, >= 10K videos, by theme: rentals → `#Casero`
     `#Arrendamiento` `#Inquilinos`; ecology → `#MedioAmbiente`; scams → `#Fraude`; market →
     `#BienesRaicesMexico` `#Inmobiliarias` `#Rentas`.
  3. One or two exact-search micro tags (the place, the company, the legal term), whatever
     their volume: `#Tulum`, `#LosCabos`, `#Vidanta`, `#Inmuebles24`.
  Measure every candidate before fixing them and paste the numbers into the description's
  header (above the first `---`) as the caption's receipt:
  ```bash
  node ../.claude/skills/satirical-tiktok/scripts/tt_tags.mjs --md PlusvaliaLeaks Casero Arrendamiento Inquilinos DepositoEnGarantia
  ```
  Dead for reach (2026-10-07, videos): #DepositoEnGarantia 37, #PlayasPublicas 237,
  #EspeculacionInmobiliaria 290, #RentaGuadalajara 440, #RentaEnMexico 494, #Vencejos 658,
  #BurbujaInmobiliaria 897, #SotanoDeLasGolondrinas 1.5K, #ContratoDeArrendamiento 1.9K,
  #Profepa 2.8K: only as a layer-3 exact-search tag. Never #fyp, #viral, #parati or any
  topic-less generic. Published captions are not edited (TikTok web can't); this applies to
  every video from now on.

## 2. Images — gallery first, keep everything

```bash
uv run picturelock gallery search "<terms>" --min-height 1800        # first (matching is fuzzy: read titles)
uv run picturelock gallery fetch-commons "<query>" --limit 20 --tags <id>   # many queries; keep the surplus
```
For a 16:9 video, `--min-height 1080` is enough (1800 is for a vertical crop): Commons had NO
photo of El Zapotillo dam at any height — then use the real places around it and the receipts,
never another dam captioned as this one.
Pick by eye: contact sheets with ffmpeg (`scale=320:240...,pad`, then `tile=6x5`); there is no
PIL/ImageMagick on this Mac. Read titles: "Sótano de las Huahuas" is not Golondrinas, a
"Los Cabos coast" query returns Point Reyes. Then write `shots/<id>.json` (see the script's
docstring: name, gallery id, beats, cx, zoom in/out alternating, credit) and:

```bash
python3 -I ../.claude/skills/satirical-tiktok/scripts/stills_to_clips.py shots/<id>.json
uv run picturelock run --input ./recordings_<id>/ --output ./build_<id>/
ffprobe -v error -count_frames -select_streams v -show_entries stream=nb_read_frames -of csv=p=0 build_<id>/trimmed.mp4   # must be 1900
```
**Every clip must carry the same color tags** (`color_range`, `color_space`): check with
`for f in recordings_<id>/*.mp4; do ffprobe -v error -select_streams v -show_entries stream=color_range,color_space -of csv=p=0 $f; done | sort -u`
— more than one line is a bug. Receipt stills (`"file"` shots, `receipt_card.py` PNGs) came out
`unknown` while gallery JPEGs came out `tv/bt470bg`; trimmed.mp4 is a stream-copy concat, so
the tags flip mid-stream, ffmpeg 8 re-initialises mix-audio's filtergraph at the flip and the
trims break: cambiazo's narrated/mastered/tiktok had **573 video frames under 63 s of audio**
(2026-10-07; repro: split/trim/concat on that trimmed.mp4 ends at 44 s, with
`-reinit_filter 0` at 63.33 s). Fixed in 2ede02d: stills_to_clips.py tags every clip
tv/bt709 and mix_audio passes `-reinit_filter 0`; the check above guards clips made any other way. Receipts with names, addresses or signatures are cropped or
redacted before they become a clip.

**Document receipts (the green/red diff).** Crop only the clause lines (`ffmpeg -vf crop=W:H:X:Y`
on the 200-dpi page; tesseract `tsv` gives the y of each line), LOOK at every crop for names,
addresses, signatures, then:
```bash
R=../.claude/skills/satirical-tiktok/scripts/receipt_card.py
python3 -I $R build_<id>/stills/c03-diff.png \
  --panel "EL PDF QUE MANDARON POR WHATSAPP|#2fbf71|<crop-a>.png|200-278" \
  --panel "EL CONTRATO QUE SE FIRMÓ|#e5484d|<crop-b>.png|10-92"     # y bands = yellow marker
```
and reference it in `shots/<id>.json` as `{"name": ..., "file": "build_<id>/stills/c03-diff.png",
"beats": N, "zoom": "in"}` (cards live under the gitignored build dir, never the gallery).
Full-width clause lines read small on a phone: the card is the proof, the number goes on a
`--card` above it.

**PDF receipts with a text layer (an ASF audit, a ruling, an official report).** No OCR: the
text layer gives every line's box. Spec the passages by their first/last line and the lines to
mark, crop, then card each row (Zapotillo's ten ASF cards came out of one spec):
```bash
python3 -I ../.claude/skills/satirical-tiktok/scripts/pdf_receipt.py <report.pdf> build_<id>/stills/asf <spec.json> > bands.tsv
while IFS=$'\t' read name page crop bands; do
  python3 -I $R build_<id>/stills/c-${name#r-}.png --panel "ASF · CUENTA PÚBLICA 2023 · AUDITORÍA 96|#e5484d|$crop|$bands" --format youtube
done < bands.tsv
```
It exits 1 when a passage is not in the document. Download an ASF report as
`https://www.asf.gob.mx/Trans/Informes/IR<year>c/Documentos/Auditorias/<year>_<num>_a.pdf`
(the `informe.asf.gob.mx` path 404s).

**Web receipts (an article, an official page, a statistics table).** Same idea as the document
diff, from a URL instead of a scan: the script opens its own tab in the debug Chrome, marks the
sentence in yellow and crops the text column around it (2x), plus a `.json` with url/title/time
for sources-<id>.md. It exits 1 when the text is not on the page (paywall, consent wall, a
paraphrase that is not there): LOOK at the PNG.
```bash
node ../.claude/skills/satirical-tiktok/scripts/web_receipt.mjs "<url>" build_<id>/stills/r05-src.png \
  --find "<sentence as printed>" --selector article --width 900
python3 -I $R build_<id>/stills/r05.png --panel "<OUTLET · FECHA>|#e5484d|build_<id>/stills/r05-src.png|"
```

Look at a mid-frame of every clip before going on (subject inside the vertical crop?). If an
author asks for an on-image credit (Peter Potrowl does), set `credit` — it is burned in.
`credits-<id>.md` from `COLUMNS=500 uv run picturelock gallery credits <ids...>`; after the
render, `gallery use <ids...> --video <id>-demo`.

## 2b. Inserts — the politicians say it themselves

**REQUIRED in every video, long and Short** (Bernard, 2026-10-18: "esas son vitales siempre").
A script is not ready for the voice take until `corpus/casos/<tema>/sources-<id>.md` has an "Inserts" section with
at least 3 verified clips (official, journalist or the subject's own channel) of the people in
the story saying it with their own voice. No clips found = the research is not done, not a
video without inserts. Enforced by `.claude/hooks/insertos-antes-de-la-toma.py` (PreToolUse):
`arbor_take.sh` is blocked until that table has ≥ 3 rows (a `<id>-short` may use the long's file).

Bernard's format (Zapotillo, 2026-10-09): the cat introduces a quote, the real clip plays with
its own audio, the cat comes back to finish it off. An insert is a SHOT:
```json
{"name": "04-amlo-2022", "clip": {"src": "$VIDEOPIPE_PRIVATE/<id>/src/<ytid>.mp4",
 "from": 82.40, "to": 92.78}, "beats": 13, "credit": "AMLO · Milenio · sep-2022", "quiet": true}
```
- **The quote is verified against the clip's own audio** before it becomes a shot: Whisper the
  source WITH word stamps (`escucha.archivo.transcribir_archivo(..., palabras=True)`, which drops
  hallucinated "Amara.org" credits and reports `huecos`) and put the span + verbatim words in
  sources-<id>.md. A newscaster's dramatisation is attributed to the newscaster, never presented
  as the politician's words.
- **Check WHO speaks with frames, not with the newscaster's narration.** Loret's segment put the
  "50 años" line on CONAGUA's director; the lower third at 6:55 read ENRIQUE ALFARO. Grab a frame
  per span (`ffmpeg -ss <t> -frames:v 1`, a `tile` sheet) and read the lower thirds.
- `from` a hair before the first word, `to` at the last word's end (the next word in the source
  must not leak in); beats = (to − from) rounded UP. The audio stops at `to` (faded) and the
  picture runs on to the whole beat. The credit is burned bottom-right (the quote card is on top).
  A rebroadcast credits the original AND the channel it came from ("Gobierno de México vía
  Latinus") — its logo is on screen.
- **Caption every insert with its verbatim quote**, anchored to the shot so a regrid moves it:
  `"«OBRA NO SUPERVISADA… NO SIRVE PARA NADA»@s04+shot"` (`+shot` = the shot's length − 0.3 s;
  `@s28+5.2+shot` when the quote starts 5.2 s into the clip). A viewer without sound still reads it.
- **Close on the strongest insert** (a reprise of the opening quote): put it after the last
  phrase's shots and run regrid with `--outro 0`; give the reprise the bar padding as extra beats
  (it holds the picture while the music plays out — the bed comes back after `to`).
  Keep each insert short (≤ 10–15 s) and always framed by the cat's commentary: quotation and
  criticism, not reproduction (Content ID). Prefer the official channel's upload (Gobierno de
  México) over a newscast's rebroadcast.
- **Diverse sources, not Latinus** (Bernard, 2026-10-20): a newscast (Latinus, the big nationals)
  is where you FIND the quote; the insert comes from the politician's own channel (@PabloLemusN,
  @JaliscoGob, @ClaudiaSheinbaumP + gob.mx stenographic versions, @lopezobrador) and the receipts
  from smaller/local outlets carrying the same words (Canal 44 and C7 are public broadcasters).
  A newscaster's own lines stay with the newscast. Channel map:
  `docs/research/2026-10-20-fuentes-diversas.md`.
- **Contrast the disputed claim, across the spectrum** (Bernard, 2026-11-04, from a viewer's
  critique): for every interpretive claim the video leans on, the expediente carries one outlet
  from each side (critical of the government and friendly to it) and who owns each one; a
  new-looking outlet may be a subsidiary (N+ is Televisa). Neither side counts as neutral: a
  friendly outlet that only repeats the president is not a contrast. Hard data (INEGI, DOF, a
  politician's own voice) needs no balancing. The synthesis is Bernard's: show him both sides in a
  `## Contraste` block BEFORE the script, and write what he decides as `**Síntesis de Bernard:** ...`
  in that block. Claude never fills that line on its own; the take is blocked without it
  (`.claude/hooks/insertos-antes-de-la-toma.py`).
  On screen (Bernard, 2026-11-04): the other side goes on a card or text while the voice keeps the
  thesis; it moves to the voice only when the contradiction itself is the topic or the punchline.
- **Street testimony: search Ruido Social first** (Bernard, 2026-11-04, «para que los videos se
  enriquezcan más con esos testimonios que ella consigue»). When opening an expediente, look in Eva
  María Beristain's channel for the topic (`corpus/fichas/eva-maria-beristain.md`). A 3-15 s clip of
  her interviewee, credit burned to her, the person unnamed, framed as their testimony. Her narrated
  figures carry no source: a lead, never a receipt. She does not count as a side in `## Contraste`,
  and these clips do not count toward the 3 politician inserts.
- **A private person's clip needs their OK** (marcha, 2026-10-20: the megaphone reel by a
  marcher): ask by DM before publishing, offer to drop the credit, and frame what they say as
  their claim ("esto dijo la marcha"), never as the channel's finding. An unlabelled official
  speaker is identified from a press photo, not guessed (Google Lens matches clothes, not faces).
- The script leaves the gap: no phrase covers an insert. `regrid.py` keeps the insert at its
  beats and moves later slots (inserts are not counted in --shots-per-phrase; one placed
  between two shots of the same phrase is refused).
- `stills_to_clips.py` cuts the frames (letterboxed, no Ken Burns) + `<name>.wav` and writes
  `recordings_<id>/inserts.json` (start, end, speech_end); `mix-audio --inserts` plays each one
  leveled to the narration and silences the bed while it speaks (`mix-audio` refuses a phrase that
  overlaps one; `verify_render` checks inserts.json against the shot list and the slots).
- Content ID: Zapotillo's 8 inserts (~80 s of Milenio/Latinus in 270 s, all short, all framed)
  passed YouTube's copyright check with no claim (2026-10-09).
- Mark the insert `"quiet": true` in the shots if its cut should not crash; the cat's re-entry
  after it is the accent.
- **Memes keep the music playing** (lore clips, `corpus/lore.md`; Bernard 2026-11-16: «que la música no se
  detenga… solo se reduce un poco de volumen»). `"meme": true` on the insert shot ducks the bed 6 dB
  under it with 0.5 s S-curve ramps instead of silencing it (`"bed_db": -N` sets any other duck, on any
  insert); stills_to_clips writes it to inserts.json as `"bed_db"` and mix-audio applies it, verify_render
  flags a meme whose inserts.json lost it. Measured on niebla-short-4: -6 dB leaves the bed where the
  sidechain holds it under the narration. A politician's quote (no flag) still silences the bed: the
  quote is the evidence and the bed coming back is the accent.
- **The cat watches a meme aimed at it**: `"cat": "watch"` (+ `"cat_pos": "below"|"above"`, default below)
  on that insert shot. See §5b; a meme that speaks FOR us has no cat.
  ```json
  {"name": "06-taddei-majadero", "clip": {"src": "$VIDEOPIPE_PRIVATE/_lore/taddei-muy-majadero-limpio.mp4",
   "from": 0.0, "to": 4.75}, "credit": "Guadalupe Taddei · INE · oct-2026", "beats": 6,
   "meme": true, "cat": "watch", "cat_pos": "below", "quiet": true}
  ```

**Memes and disguise (Bernard, 2026-11-16).** A long repeats one lore meme as a running gag, at least
3 times, each right after a line on its theme. The first time it plays full and the repeats are short. It also
carries 2–4 other memes of our own. A game, film or series disguise shows the work itself: trailer and gameplay
cuts where something happens, credited on screen. `shots/<id>.json` declares `"disguise": "<work>"`. Rule
`.claude/rules/private/memes-se-repiten-y-el-disfraz-se-ve.md`, enforced by `.claude/hooks/memes-y-disfraz.py`.

## 2c. Animated diagrams — one idea, flat, a few beats

For "how does it work" moments (cómo llega el agua, quién aprueba qué, a dam's cut-away) a
shot can be an animated diagram instead of a still. Keep it SIMPLE: ≤ 6 elements, big type,
one idea, 2–8 s. A clean little diagram beats an ambitious unfinished one.

**Required, not optional:** every video carries ≥1 diagram, like it carries ≥3 politician
inserts (Bernard, 2026-10-29). `.claude/hooks/insertos-antes-de-la-toma.py` blocks the Arbor take
when `shots/<id>.json` references no `build_diagrams/` clip.

```bash
cd picturelock
uv run picturelock diagram diagrams/<name>.json --still 6     # one PNG per format: LOOK at it
uv run picturelock diagram diagrams/<name>.json               # -> build_diagrams/<name>-<format>.mp4
```

```json
{"template": "flow", "beats": 8, "formats": ["youtube", "short"],
 "title": "Así llega el agua a tu llave", "source": "Fuentes: CEDHJ Rec. 10/2026 · SIAPA",
 "nodes": [{"label": "Lago de\nChapala", "icon": "lake"}, {"label": "Presa\nLas Pintas", "icon": "dam"},
           {"label": "Tu llave", "icon": "tap"}],
 "highlight": {"node": 1, "badge": "Descargas de\naguas residuales", "sub": "según el SIAPA"}}
```

- Templates (`src/picturelock/diagrams/*.html`): `flow` (2–6 nodes on a pipe, one highlighted,
  downstream turns brown; 16:9 left→right, 9:16 top→bottom; icons in `icons.js`) and `presa3d`
  (Three.js 0.170.0, vendored: isometric reservoir + dam + pipe + plant, discharges brown the water;
  `labels: {dam, badge, badgeSub, outlet, outletSub}`). Data moments:
  - `versus`: two numbers that don't agree. Both count up with a proportional meter, then a stamp slams in.
    `left/right: {value, pre?, suffix?, who, when?, accent?}, stamp` (`diagrams/marcha-10000-4500.json`).
  - `bars`: 1–4 bars growing against a reference line. A bar that crosses the line turns red and the line
    flashes. `bars: [{label, value}], unit?, line?: {value, label}, subtitle?` (`diagrams/marcha-renta.json`).
  - `bandos`: two sides, each with an arrow to its own culprit, and then both arrows run on into ONE centre label.
    `left/right: {who, pre?, blames}, center: {label, sub?}` (`diagrams/marcha-bandos.json`).

  - `range`: one number line; a band of «lo normal», pins drop one by one, a pin outside the band goes red.
    `axis: {min, max}, unit?, band?: {from, to, label}, marks: [{value, label, hot?, at?}]`.
  - `waffle`: «de cada 100»; the grid fills group by group, the last group is the red one. Counts are whole squares
    (round in the open, never silently): `of?, perRow?, groups: [{count, label, show?, color?, at?}]` (`at`: the beat the narration names it).
  - `line`: a number over time, straight between real points, x proportional, y from 0 unless `ymin`; the head prints
    only the last real point passed. `series: [{name, points: [[x, y], ...], accent?}], unit?, ymin?, notes?: [{x, label, series?}]`.

  **Camera, on any template:** `"camera": [{"at": 4, "dur": 2, "focus": "texto en pantalla", "zoom": 1.6, "ry": 15}, ...]`.
  `at`/`dur` in beats; `focus` (text or list of texts, measured on the final frame) or `x`/`y` (0-1); `zoom` 0.5-4 (omitted with
  `focus`: the tightest that holds it); `rx`/`ry`/`rz` up to ±40°. A key at beat 0 is the opening view (a pull-back starts there);
  otherwise the shot opens wide. A move is one idea: go to what the narration names, hold, come back. The source line never moves.
  A focus that is not on screen or does not fit fails the render. Arrows: land on the measured edge of their box
  (`registerArrow`, checked by `test_real_specs_arrows_connect`), never at a guessed coordinate.

  A new template = one HTML page that draws
  everything from `window.renderFrame(t)` (no CSS animations, no clock, no random) via `runtime.js`.
- `beats` (or `seconds`, rounded to the beat) at 72 BPM -> exact 25-frame multiples. Formats:
  `youtube` 1920x1080, `short` 1080x1920, `phone` 1178x2556. Idempotent (`.hash` sidecar).
- Into the shot list: `{"name": "06-ruta", "video": "build_diagrams/agua-ruta-youtube.mp4", "beats": 8}`
  (stills_to_clips takes it as is, no Ken Burns). Every label is a Verified fact, like a card.

## 3. Music bed — unborn, on the same grid

Generate it from the shot list — the vidanta vocabulary (pads, sub pulse, heartbeat kick,
bell in 11, hat in 13), crash + tom on every cut, one foley track per shot from the shot's
`"foley"` key, `"accent": true` on a shot that opens a stop (louder crash + church bell),
`"quiet": true` for a receipt that follows its photo, outro bells on the last 8 beats:
```bash
python3 -I ../.claude/skills/satirical-tiktok/scripts/music_from_shots.py shots/<id>.json music/<id>.json \
  --sfx-out music/<id>-sfx.json
```
**Always `--sfx-out`.** The cut hits, chapter bells and foley go to their own sculpture on the same
grid, mixed on an un-ducked bus (`mix-audio --sfx`, 8 LU under the voice). Inside the bed they sat
20 LU under the voice and got ducked again: a crash under speech landed near −30 dB, which is why
no SFX was ever heard before Zapotillo (2026-10-09). Water/works foley that exists:
`water_drip water_stream water_bubble splash rain_soft thunder_rumble construction_drill crowd_murmur`.
Then hand-tune in `music/<id>.json` if a passage needs it (the generator refuses to overwrite
without `--force`). Hand-authoring from `music/vidanta.json` is the old way: keep the harmonic tracks
(re-root them), put `crash-on-cuts` + `tom-on-cuts` on every cut beat, one foley track per
shot from the soundbank (`helicopter`, `ocean_wave`, `door_slam`, `clock_tick`,
`gravel_crunch`, `thunder_rumble`, `elevator_ding`, `bell`…; list:
`grep -hoE "^def [a-z_0-9]+" ~/Documents/unborn-songmaker/unborn/soundbank/*.py`), bells resolving
on beat 72. A voice that does not exist (birds, cash register) is authored IN unborn, never
here. Render and copy (the mp3 is gitignored):

```bash
for x in <id> <id>-sfx; do
  PYTHONPATH=~/Documents/unborn-songmaker python3 ~/Documents/unborn-songmaker/cli.py sculpture "$PWD/music/$x.json"
  cp ~/Documents/unborn-songmaker/out/videopipe-$x.mp3 music/$x.mp3
done
```

## 4. Voice — ONE Arbor take, then split

```bash
node ../.claude/skills/satirical-tiktok/scripts/phrases.mjs script-<id>.js take > <scratch>/take-<id>.txt
../.claude/skills/satirical-tiktok/scripts/arbor_take.sh \
  <scratch>/take-<id>.txt voiceover/takes/<id>-arbor.mp3
node ../.claude/skills/satirical-tiktok/scripts/phrases.mjs script-<id>.js json > <scratch>/phrases-<id>.json
rm -rf voiceover/<id>-demo && uv run picturelock split-take --take voiceover/takes/<id>-arbor.mp3 \
  --phrases <scratch>/phrases-<id>.json -o voiceover/<id>-demo --language es
```
arbor-tts runs from free-intelligence main (`apps/server-bot/arbor-tts`, the 2026-10 UI fixes merged in PR #617 on
2026-10-30); `.env` and `auth` there are symlinks to `~/Documents/archive/server-bot-untracked-2026-10-08/arbor-tts`,
and `node_modules` comes from `npm ci`. Until that day every take ran from a detached worktree
(`~/Documents/server-bot-arbor-fix`), because the fixes never reached main.
Read `qa-report.md` in the bundle; RE-RECORD rows mean a phrase did not split cleanly (Tulum
merged two phrases).
**Every take goes to the SAME Mirror chat.** arbor_take.sh keeps it in
`~/.cache/arbor-tts/mirror-conv.txt` and, when that is missing, adopts the closest existing
Mirror chat before arbor-tts may open a new one (Bernard, 2026-10-08: thirteen take chats in
three days). Never pass a scratchpad or `$TMPDIR` conv file as its third argument.
**Then fit the grid to the take, never the take to the grid.** A spelled-out take runs ~10 %
longer than the digit slots (El turismo del fracaso: 242 s of voice for 222 s of slots); atempo
past 1.5x is panic and freeze-frames break the beat grid, so the slots move:
```bash
python3 -I ../.claude/skills/satirical-tiktok/scripts/regrid.py script-<id>.js shots/<id>.json \
  voiceover/<id>-demo/manifest.json --shots-per-phrase 1,1,2,...   # shots under each phrase, in order
python3 -I ../.claude/skills/satirical-tiktok/scripts/stills_to_clips.py shots/<id>.json
python3 -I ../.claude/skills/satirical-tiktok/scripts/music_from_shots.py shots/<id>.json music/<id>.json --force
uv run picturelock run --input ./recordings_<id>/ --output ./build_<id>/
```
then render the music again and `phrases.mjs ... check` (the new slots are on the grid by
construction; the words/sec drop). regrid also rewrites the slots in the bundle's
`manifest.json`, which is where `mix-audio` reads start/end (NOT from the script): before
2026-10-08 it did not, and casas v2 came out 48 frames long with freeze-frames that left the
picture behind the voice. Re-run `split-take` only if the texts changed.
split-take (since 2026-10-07) anchors its word-count estimate on the tokens Whisper heard right
(difflib) and interpolates between them: the Susurro Whisper writes "3,500" as "3 500" and
"mil" as "000", and the old proportional estimate drifted 6 words on a 535-word take, clipping
the first word of phrase after phrase. Proper nouns it mishears cost nothing: they are simply
not anchors.
**Cutting phrases after the take is recorded: split with the take's FULL phrase list, then
prune.** split-take matches words by count, so a shorter list misaligns everything (cambiazo:
7 of 10 phrases → RE-RECORD on all 7). Split with the script as recorded (`git show
HEAD:picturelock/script-<id>.js`), keep the first N entries of `manifest.json`, delete the
other `phrase-NN.*` files. No new Arbor take needed. Onyx (`gen-voiceover-tts.mjs --azure`) is only the fallback — Bernard
stopped an onyx take with "recuerda los formatos de creación". If arbor_take.sh refuses
because the fix is missing, say so; do not hand-patch synthesize.js again in the main checkout.

### 4b. Changing the text AFTER the take — pay only for what changed

Bernard (2026-10-08): "No quiero que salga caro". A text edit is never a new full take. Edit
`script-<id>.js`, then ask what the edit costs:
```bash
S=../.claude/skills/satirical-tiktok/scripts
node $S/phrases.mjs script-<id>.js stale voiceover/<id>-demo/manifest.json
```
Each row is `ok`, `CAPTION`, `PATCH … take --ids 6,7,8, keep 7`, or `PRUNE`.

- **CAPTION**: the voice already says it. Only digits, punctuation or capitals changed
  ("868,000" → "868 mil"). Copy the text into the bundle with
  `node $S/phrases.mjs script-<id>.js stale voiceover/<id>-demo/manifest.json --write-captions`,
  then re-run mix-audio → loudnorm → render. No take, no regrid. A punctuation change does
  not change the intonation that was recorded: listen to the phrase.
- **PATCH one phrase**: re-read it with one phrase of context on each side, in the SAME Mirror
  chat, and keep the WHOLE patch take (`--keep 6,7,8`, context included). Bernard, 2026-10-21:
  keeping only the middle phrase puts a seam between two turns on BOTH sides of it, where Arbor's
  breath vanishes and comes back from nowhere; «utilizar siempre los fragmentos completos». A piece
  that must stand apart is recorded as its own take, never cut out of a longer one. split-take still matches by count, so `--phrases` must be exactly
  what the patch take read:
  ```bash
  node $S/phrases.mjs script-<id>.js take --ids 6,7,8 > <scratch>/take-<id>-p07.txt
  $S/arbor_take.sh <scratch>/take-<id>-p07.txt voiceover/takes/<id>-p07.mp3
  node $S/phrases.mjs script-<id>.js json --ids 6,7,8 > <scratch>/phrases-<id>-p07.json
  uv run picturelock split-take --take voiceover/takes/<id>-p07.mp3 \
    --phrases <scratch>/phrases-<id>-p07.json --keep 6,7,8 --into voiceover/<id>-demo --language es
  python3 -I $S/regrid.py script-<id>.js shots/<id>.json voiceover/<id>-demo/manifest.json \
    --shots-per-phrase <same list as before> --keep-fitting
  ```
  The patched phrase lands as `phrase-07.<id>-p07.mp3`. The old `phrase-07.mp3` stays, so a
  rollback is pointing `audioFile` back at it. The phrase keeps its slot. If it is more than
  1 LU away from its neighbours it gets a gain, recorded as `gainDb` in the manifest. It is
  **REVIEW** in `qa-report.md`: listen to it next to the phrases around it, because a seam
  between two ChatGPT turns is only judged by ear. The other rows keep their verdicts.
  `--keep-fitting` keeps every slot that still fits. A patch that fits rewrites nothing:
  only mix-audio onward re-runs. One that overflows grows by whole beats, only later slots
  move, and then:
  ```bash
  python3 -I $S/stills_to_clips.py shots/<id>.json          # only that phrase's shots (+ the last) re-render
  python3 -I $S/music_from_shots.py shots/<id>.json music/<id>.json   # lists hand edits; add --force to drop them
  uv run picturelock run --input ./recordings_<id>/ --output ./build_<id>/
  ```
  Re-render the music, then mix → loudnorm → render_target → verify_render.
- **PATCH a whole chapter** (several rows in one lesson, or a lesson re-written): record the
  chapter as its own take, from its opener to its bridge line. Its seams then fall on the
  chapter change, which already has 1.2 s of air plus the crash and bell, the best place to
  hide one. Use `--ids <all the chapter's ids>` for take and json, and the same list for
  `--keep`. Add a context phrase on each side only if the seam sounds abrupt. Long scripts
  past the 4096-char limit of arbor_take.sh can also be recorded chapter by chapter this way.
  **A whole video recorded chapter by chapter (agua, 2026-10-17):** decode each chapter take to
  WAV (`-c:a pcm_s16le`, trims cut from the raw mp3 straight to WAV), join them with the concat
  demuxer (`-f concat … -c copy`) plus 1 s of silence WAV between chapters, and split-take the
  WAV. Joining through an mp3 filter graph (`concat` filter → libmp3lame) laid broadband noise
  over the voice and gated the pauses to digital zero: Bernard heard it on the published video
  ("se escucha feo la voz de arbor, con ruido"). Pass `--ids` from a list without a trailing
  comma (fixed in phrases.mjs anyway: `seq -s,` ends in one and used to pull in phrase 0).
- **Many PATCH rows across the video**: a full new take is still the better intonation. Then
  split and regrid as in step 4.
- **PRUNE**: split with the full list, then prune (above).

Cards follow the edit only when they are anchored to a phrase or a shot. In `cards/<id>.json`,
write `"LECCIÓN 2 · …@p7+3.5"` (phrase 7's slot), `"… · SEC 2017@p7+0.4+3"` (0.4 s after it) or
`"«QUOTE»@s09+shot"` (shot 09, for its whole length — the insert captions of §2b).
render_target.py resolves them from the bundle manifest. Absolute `@62.5+3.5` cards have to
be re-timed by hand after any regrid that moves them.

## 5. Mix, master, captions, cover

```bash
B=build_<id>
uv run picturelock mix-audio --video $B/trimmed.mp4 --voiceover voiceover/<id>-demo \
  --output $B/<id>-narrated.mp4 --words-per-chunk 3 --music music/<id>.mp3 --sfx music/<id>-sfx.mp3 \
  [--inserts recordings_<id>/inserts.json]     # only when the shot list has inserts (§2b)
uv run picturelock loudnorm --video $B/<id>-narrated.mp4 -o $B/<id>-mastered.mp4
uv run picturelock burn-subtitles --video $B/<id>-mastered.mp4 -s $B/<id>-narrated.srt \
  -o $B/<id>-tiktok.mp4 --tiktok-mode --card "<TITULO>@0+1.6" --card "<dato · fuente>@<t>+3"
uv run picturelock thumbnail --video $B/<id>-mastered.mp4 --at 3 --title "<CASO>" \
  --stat "<dato verificado>" --stat-caption "<qué · cuándo>" -o $B/<id>-cover.jpg
```
Cards (`TEXT@START+SECONDS`, or `TEXT@p<id>[+offset]+SECONDS` anchored to a phrase so a regrid
moves them with it; render_target.py resolves those) carry the verified numbers with their source; the music stays
well under the voice (default `--music-below-voice`). Text inside «» on a card is a QUOTE and
must be verbatim («VISITE Y ACCEDA AL INMUEBLE», not «AUTORIZA VISITAS»); a paraphrase goes
without guillemets. Cards sit at 30 % of the height: keep receipts below that
(`receipt_card.py` centres at 52 %). Cover: `--at` a photo shot, not a receipt card; the stat
wraps to two lines and collides with the card's panel.

**Verify the VIDEO STREAM of every output, not the container.** `format=duration` reports the
audio length and hid a 19 s video for a whole session. One command checks it all and exits 1
on any failure — run it after every render, before saying anything is done:
```bash
python3 -I ../.claude/skills/satirical-tiktok/scripts/verify_render.py <id> [--upto trimmed|narrated|mastered]
```
It fails when: the shot list is not in filename order (the concat sorts by name); the clips
are not exactly the shot list, mix colour tags, or predate the list; the music spec spans
other beats than the shots; the voice bundle's phrase TEXT differs from the script or a kept
phrase is RE-RECORD; a stage up to `--upto` (default tiktok) is missing, does not decode to
beats × frames-per-beat (from the bpm), or is older than its inputs. Then it writes
`build_<id>/qa/<id>-strip.png` (12 frames of the TIKTOK file across the whole timeline) and
`<id>-peaks.png` (every shot at its zoom peak). "Watch the final file" means reading both
images — not mid-frames of the input clips.

**A stalled ffmpeg is a hang, not a slow render.** A 63 s mix takes ~10 s. If the output file
stops growing for 60 s (`ls -l` twice), kill it and bisect the input; do not re-run the same
command with a cosmetic change, and do not write other files while it "finishes".

## 5a. The Shorts pass (2026-10-15) — every vertical gets this before it goes up

The research behind it: `docs/research/2026-10-15-shorts-recepcion.md` (six investigators, official
YouTube sources first). The only lever with evidence is the first second: Tulum kept 57 % of the
feed, the published winners keep 70–90 %. Hashtags, trending sounds and more SFX do not move the
feed. A recurring character does, when it is in EVERY video at the same moments.

`render_target.py <id> tiktok` from `cards/<id>.json` (cambiazo is the first one):
- `"hook"`: the ACCUSATION in 3–7 words at 0:00 (`TE CAMBIARON EL CONTRATO AL FIRMAR@0+1.6`), not
  the title. The title card goes where the voice names it (`EL CAMBIAZO@p3+0.2+3`).
- **Cover frame (2026-10-20)**: the Short opens on a designed still for 1.2 s, then cuts into the video (the voice and the 72 BPM grid run
  underneath; frame count unchanged). `"cover"` in `cards/<id>-short.json`: `title` (the
  accusation), `stat` + `stat_caption` (the PAYOFF fact and its source, never a generic title),
  `kicker` (place · date), `look` (`expediente` dark art · `tabloide` colour blocks on a video
  frame · `cartel` ink on light art), `background` (art) or `at` (a frame of the mastered video),
  `text_bottom` (lower it so the art's subject stays clear), `seconds`. render_target runs
  `picturelock cover --target <t>` (Anton + Barlow Condensed, vendored OFL in `picturelock/fonts/`;
  type column clear of the top bar, the right rail and the bottom third) and burns it with
  `--cover`; the cover replaces the hook card (`"keep_hook": true` moves it after the cover).
  Frame 0 and 1.5 s: look at both. **The first frame is NOT the thumbnail** (2026-10-26: every
  Short on the grid showed a mid-video frame, YouTube picks its own). render_target also writes
  `build_<id>/<id>-<target>-thumb.jpg` (same canvas, type column moved into the grid's centred 2:3
  window); upload it in Studio → Detalles → Miniatura → **Subir archivo** (expose
  `input#file-loader`, `upload_file`, Guardar), then check the channel's Shorts tab. Alternatives for Bernard: same command, other `--look`/source.
  Pilot: `cards/agua-short.json`. **Default look: `expediente`** (Bernard's pick, 2026-10-20), and
  every new Short gets one. Phrase 0 starts UNDER the cover (slot it at 0.0–0.8, not 1.667), so
  the cover is thumbnail and hook at once; a cover over music alone is setup.
- AI art for the cover = Gemini's Nano Banana (`gemini.mjs image`, restored 2026-10-26 after the
  Midjourney comparison: Midjourney forbids automation, «You may not use automated tools…», and has
  no API). Stylised only (riso, poster, collage;
  never photoreal, never a real person, never a real place or company doing something), no text in
  the prompt's image (we set the type), "mucho espacio vacío arriba". Keep it in
  `build_<id>/cover/` with the chat URL in the cover's `_doc`. The description's closing line then
  adds **"Carátula ilustrada con IA."**
- Last card: the question to the viewer (`¿A TI TE LO CAMBIARON? CUÉNTALO EN LOS COMENTARIOS@p7+5.9+3.9`),
  the same question closes the YouTube description. Text only: the caption font paints emoji as a box.
- `"mascot"`: the cat on the story transitions (the phrase that opens the story, the twist), never
  on a receipt. The renderer knows portrait: sized from the short side, LEFT edge only (the right
  edge is the Shorts rail), its bottom on top of the caption block, sliding in sideways.
- **Voice tempo 1.1× (Bernard, 2026-10-15, "un feedback fuerte": Arbor sounded slow).** Right
  after split-take: `python3 -I $S/retempo.py voiceover/<id>-demo --tempo 1.1` (atempo, pitch kept,
  transcripts rescaled so captions and the cat stay on the words), then
  `uv run picturelock transcribe --voiceover voiceover/<id>-demo --qa-only` (hears the .t110 files;
  exit 1 on a `REVIEW (lost: «…»)` row: atempo swallowed "te atiende" in IMSS phrase 1 and the
  video went up without it, 2026-10-21), THEN regrid. A lost row is patched with a short take;
  a homophone Whisper can't settle ("un adeudo"/"una deuda") is checked against the take's own words. The slow feeling was
  mostly dead air: slots never fitted to the take carried 1.3–3.4 s of silence per phrase (cambiazo
  27.6 s of voice in 40.8 s of slots). Never past 1.5 (CLAUDE.md rule 1).
- **A regrid does not lose the hand-made music.** `music_from_shots.py shots/<id>.json <scratch>/gen-<id>.json`
  (fresh, new grid) then `remap_music.py <old music> <old shots (git show HEAD:...)> shots/<id>.json
  <scratch>/gen-<id>.json -o music/<id>.json`: tuned notes stay, hand-added SFX move with their shot.
  `--force` only when the spec has no hand edits (music_from_shots lists them first).
- Cards anchored to a phrase keep their START after a regrid but not their room: a `+5.4` on a slot
  that shrank to 4.2 s runs into the next card. rebuild.sh-style check: sort the burned Hook lines
  and flag overlaps.
- Cadence 1/day: upload today, Visibilidad → Programar → next day 16:00 (zone GMT-6 is the default),
  publish only after "Comprobaciones completadas". The pinned credits comment waits until it is
  public. Hawái 1/2: set "Vídeo relacionado" to the 16:9 Hawái, the only clickable link on a Short.
  Studio does not list a SCHEDULED video as "Vídeo relacionado" and comments are off on private
  ones: both wait for 16:00 of the day it goes public. Leave a Google Calendar event (eventedit
  URL + Guardar over CDP) at 17:00 that day with the Short, the credits file and the 16:9: a
  promise with "luego" and no date is what the stop hook blocks. Studio gotchas (2026-10-16): a
  title ending in `#Shorts` opens the hashtag autocomplete, and the next click lands on a
  suggestion (`#shortstory`) instead of the kids radio: after `fill`, blur the editor and click
  the radio from a script, then read back title and `aria-checked`. `evaluate_script
  --sourcePath` only reads files under the workspace root: the paste script goes in a temp dir
  INSIDE the repo (removed afterwards), never in the scratchpad.
- A TikTok part reused as a Short carries no song: on TikTok the song was the platform's official
  sound, never in the MP4, so `cards/hawaii1.json`/`hawaii2.json` had no `intro_song` and the
  first upload went out mute (2026-10-16, deleted and re-uploaded). Copy the 16:9's `intro_song`
  block, set `bed_in` to end before the first phrase starts (the parts had an 8-beat intro, voice
  at 6.667 s → `[5.2, 6.6]`), delete `build_<id>/<id>-mascot.mp4` (the mascot step is cached and
  would keep the mute video) and re-render; measure `volumedetect` on the first 6 s. The parts'
  last card says "EN EL PERFIL" (TikTok): rewrite it "EN EL CANAL".
- Parked: pacto, burbuja, especulacion are October-6 demos without `sources-<id>.md`; the channel
  is "con recibos", so they stay off it.
- **Inserts stay a minority of a Short.** Since 2026-10-01 YouTube gives less Shorts reach to
  re-uploaded clips that add nothing (crops, captions or a voice on top do not count); a clip
  framed by our own narration, the cat and the receipts is the allowed case. Keep the insert short
  (Agua: ~7 s of 57) and never build a Short out of a clip
  (`docs/research/2026-10-19-crecimiento-organico.md`).
- **Teaser Short of a 16:9 (Bernard, 2026-10-15: every long video gets one).** No new full take: the
  Short keeps 3–4 phrases of the long video WITH THEIR IDS and recorded audio, one or two inserts cut
  to the core words, and ONE new closing phrase that points to the full video, recorded as a patch
  take in the same Mirror chat. `scripts/short_from_long.py <id> --phrases 0,2,3,4 --closing "…"
  --inserts 04-amlo-2022` writes `script-<id>-short.js`, copies the bundle to
  `voiceover/<id>-short-demo`, a `shots/<id>-short.json` STUB (replace every `"todo"` with a gallery
  id ≥ 1800 px tall: the long video's 1080 stills are too short for the vertical crop) and
  `cards/<id>-short.json` (rewrite the hook as the accusation), prints the 60 s budget and the
  commands that follow. A patched phrase lands at tempo 1.0 in a 1.1 bundle; since 2026-10-21
  `retempo --tempo 1.1` on that bundle speeds just the patched phrases (no 1.0 → 1.1 reset). Nacer's Short
  (first one) came out at 70 s and lost two phrases; pick four phrases, not six. "Vídeo relacionado"
  in Studio = the 16:9.

## 5b. YouTube (16:9) and the talking cat — the default since 2026-10-09

PlusvalíaLeaks publishes on YouTube only (`docs/decisions/2026-10-09-youtube-no-tiktok.md`):
one whole video, no parts, no TikTok song. First done with Hawái (`*-hawaii.*`: the two TikTok
parts merged, their recorded phrases REUSED — no new take; phrase 0 lost "en dos partes" by an
audio cut at a silence, recorded as `edit` in the bundle manifest).

- `shots/<id>.json` carries `"format": "youtube"` → stills_to_clips renders 1920x1080. Portrait
  stills lose top and bottom in 16:9: set `"cy"` (vertical centre, 0..1) so the face stays in; a
  tower or anything ≥ 1.45x taller than wide gets `"fit": true` (whole still over its own blur —
  the cat then sits on the blur). Rebuild receipt cards natively with `--format youtube` from
  their `build_<id>/stills/` sources (the original commands are in the session transcript);
  `--relayout` is the fallback when the sources are gone — it keeps any label the phone card
  already cut off at 1178 px (fracaso's "EXPANSIÓN … PGJ").
- An existing phone video → YouTube (fracaso, 2026-10-09): same voice bundle and music, no
  regrid; only shots (format/fit/cy), receipts, `hook.youtube`, `mascot`, a
  `description-<id>-youtube.md` and a 16:9 cover. YouTube chapters need ≥ 10 s each: merge a
  short welcome into the first stop.
- Receipts: `receipt_card.py ... --format youtube` (panels up to 1300 px, stack fits 80 % of the
  height). A phone card whose source crops are gone: `--relayout <phone-card.png> --format youtube`.
- `cards/<id>.json`: `"hook": {"youtube": "TITLE@0+1.6"}` and the cat:
  `"mascot": {"phrases": [[0, 1], [5, 6], ...]}`. Each group of phrase ids is ONE appearance; the
  cat hosts the transitions (hook, bridge line + the lesson it opens, epilogue, close) and stays
  off the evidence (photos, receipts). Sides alternate from the right.
- **The cat acts on its own** (2026-10-17): springs out of the edge, nods on the stressed words,
  breathes, glances at the video mid-sentence and blinks at the pauses. The jokes are YOURS to
  mark, per phrase, in `"mascot": {"faces": {...}}` — the phrase id → `"wide@<word>"` (double
  take on the punch word: squint, then round pupils; the index is Whisper's word in that
  phrase's transcript), `"squint@<word>"`, or `"deadpan"` (after the phrase: a half-lidded,
  motionless stare at the viewer, two beats; the appearance stays inside the slot for it).
  `"laugh@<word>"`: ^ ^ eyes, wide grin, five quick hops (~1.8 s, owns the mouth). Same `@` as
  wide (Whisper's word k; none = phrase start), so it survives a re-take; the cat stays on for it.
  One or two per video: a face on every line is mugging, deadpan is the satire.
- **The laugh is IN THE SCRIPT** (Bernard 2026-10-21): the narrator laughs, written in the
  phrase's text («Jajaja.») and spoken in the Arbor take, and `laugh@<k>` points at that word,
  so the cat laughs on the laugh you hear. Never a separate sound file mixed in (tried and
  dropped the same day: neither clip sounded natural). There is NO yawn: Bernard, «no es una
  expresión tan natural»; `parse_faces` refuses it.
- **Watching a meme aimed at it** (Bernard 2026-11-16: Taddei's «muy majadero» right after a Catbor
  punchline): `"cat": "watch"` on the insert shot in shots/<id>.json. `picturelock mascot --shots` puts
  the cat on its own overlay stream for that shot, 0.15 s after the cut: springs in from the left edge
  (the same spring as every entrance), mouth shut (X), lids half down, eyes on the speaker, one blink,
  dips out at the end of the shot — «recibiendo la reprimenda», never answering. Where: on a vertical
  frame the black band `"cat_pos"` the letterboxed clip ("below" runs to the middle of the player's
  bottom UI strip; "above" starts under the top safe line and collides with a quote card at 30 %: use it
  only on a meme with no card), scaled down if the band is short; on 16:9 the bottom-left corner (the
  credit is bottom-right; "above" is refused). A clip that fills the frame has no band and is refused.
  The talking cat stays blocked on every insert as before, so the two never meet; the talking cat's exit
  ends at the cut and the watching cat enters after it. No `"mascot"` phrases needed: render_target
  runs the mascot step when a shot has `"cat"`. Only one placement per video for now (two memes with
  different clips/sides are refused).
- **The budgie instead of the cat**: `"mascot": {"character": "parraleak", "phrases": [...]}` in
  `cards/<id>.json` (or `picturelock mascot --character parraleak`, which wins). Same phrases, sides,
  faces and `"cat": "watch"` shots; the beak opens on the heard words instead of visemes. On
  `laugh@k` it shuts its eye and chatters; on `wide@k` its eye grows. A Short cut from the long needs
  the `"character"` key in its own cards file.
- `uv run picturelock transcribe --voiceover voiceover/<id>-demo --language es` before the cat:
  its mouth follows the per-phrase Whisper word stamps (letters from the script, by count).
- `render_target.py <id> youtube` runs `picturelock mascot` (→ `<id>-mascot.mp4`, cached) then
  burns captions + cards with YouTube's recommended encode; `verify_render.py <id> --target
  youtube` checks frames, H.264 High 1920x1080, AAC-LC 48 kHz stereo, GOP 0.5 s, faststart.
- Thumbnail: `picturelock thumbnail --video build_<id>/<id>-mascot.mp4 --at <a second the cat
  is on>` (type scales with the short side; 1920x1080 JPEG, keep it under 2 MB).
- `description-<id>.md`: `title:` in the header — ONE idea, 40–60 characters, the searchable
  noun first (Tulum, Zapotillo, Infonavit), no "con recibos" suffix and no "·" (receipts go in the
  thumbnail and description; research 2026-10-17 `docs/research/2026-10-17-canal-estado-y-contratar.md`);
  chapters (`0:00` first, one per lesson, from the
  manifest slots); receipts; 3 hashtags at most. Credits go in the pinned comment when they push
  the description past 5,000 characters.
- **Receipts in the YouTube description carry NO URLs** (external links are not clickable until
  another channel verification; Bernard, 2026-10-09: "el sitio y qué buscar"): `— govinfo.gov,
  busca «S.J.Res. 19 103rd Congress»`. Same for the pinned credits comment: Commons file title —
  author — licence.
- **Pinned credits comment = youtube.com, not Studio** (Studio can only reply). Proven 2026-10-26 on
  IMSS and Torre Patria: open `youtube.com/watch?v=<id>` in your own tab, scroll to the
  comments, click `#simplebox-placeholder`, and check that the composer avatar is the channel's
  (`yt3.ggpht.com/wfSnWZnq…`); otherwise the comment goes out under Bernard's own name. The text is
  `credits-<id>.md` with the URLs stripped, under a one-line header that is TRUE for that video
  ("ilustrativas" always; "ninguna muestra el edificio ni a las personas del caso" only when that
  holds: the IMSS photos ARE IMSS buildings). Paste it with a synthetic ClipboardEvent on
  `#contenteditable-root` (clear it first), read `innerText` back, then `#submit-button`. Pin with
  REAL clicks from a snapshot: `button "Menú de acciones"` → `menuitem "Fijar"` → the dialog's
  `button "Fijar"`. A scripted `.click()` on `#confirm-button` closes the dialog WITHOUT pinning.
  Reload and check that the thread starts with "Fijado por @PlusvalíaLeaks".
  Lessons from the 2026-10-26 sweep (16 videos): FIRST look for an existing channel comment that
  starts with «Créditos» (older ones say «Créditos\n\nFotos…», most were posted but never pinned);
  pin that one instead of posting a duplicate. On a Short, open the comments panel first (the
  button whose aria-label contains «comentario»). A scripted click on «Menú de acciones» does not
  open the menu, and the open menu may belong to a VIEWER's comment: map each `Menú de acciones`
  uid to the `link "@…"` above it, and confirm the menu offers «Editar» (only your own comment
  does) before clicking «Fijar». A viewer comment pinned by mistake reads as the channel endorsing it.
- Intro song (a commercial track Bernard chose): `"intro_song"` in `cards/<id>.json` (private
  copy outside the repo, span verified with Whisper, `gain_db` -5, `bed_in`); render_target mixes it
  before the cat. Widen the intro with `regrid.py --intro <beats>` so the verse ends before the voice.
- Upload = YouTube Studio web over CDP (no API project needed): `studio.youtube.com/channel/<id>/
  videos/upload?d=ud`, `upload_file` on "Seleccionar archivos", title via `fill`, description via
  a synthetic paste event on the 2nd `#textbox`, thumbnail via the hidden `input#file-loader`
  (expose it, snapshot, `upload_file`; the channel is phone-verified since 2026-10-09), "No es para
  niños" = `tp-yt-paper-radio-button[name=VIDEO_MADE_FOR_KIDS_NOT_MFK]`, then Visibilidad →
  `PUBLIC` → `#done-button`. An upload aborted mid-wizard (closing it) still leaves a **Borrador** row
  in Content (marcha, 2026-10-21: found a day later): delete it by title, then reload Content to confirm. Comment and pin from youtube.com/watch AFTER checking the comment
  box avatar is "Plusvalía Leaks", not Bernard's personal account.
- The cat: `picturelock/mascot/ref-cat-original.png` + `cat.json` (geometry of the drawing). Its
  mouths are drawn from the drawing's own stroke; `tests/test_mascot.py` fails if a mouth
  changes a pixel outside the mouth box. Never an AI talking-head service: they refuse animals
  or repaint the line (research 2026-10-09 in `picturelock/src/picturelock/mascot.py`).

## 6. Upload (TikTok Studio, @plusvalialeaks)

**Phone vs. web — split by what only each one can do (Hawái, 2026-10-09).** A commercial song
from a user sound ("Contains: …", the ones that carry the verse you want) and an IMAGE cover can
only be set in the TikTok APP, before posting. Studio web: its sound search returns label catalog
only (the official sound is the first 60 s of the song), and after posting its cover editor only
takes a frame of the video. Captions/hashtags (≤ 5) can be edited on the web after posting, once
a day, first 7 days. So when the video needs a song or a cover, do NOT upload from the web —
build the phone kit and Bernard posts from the app:
```bash
python3 -I ../.claude/skills/satirical-tiktok/scripts/phone_kit.py <id> --sound "<song>" \
  --verse "<the line that must sound>" --intro <seconds>
```
It writes iCloud Drive/PlusvaliaLeaks/<id>/ with the MP4, the cover, `3-caption.txt` and
`4-PASOS.txt` (song first, cover BEFORE posting). Before designing around a song, verify the
fragment exists (memory `cancion-verificar-fragmento`).

**Check the account FIRST.** The debug Chrome's default context is Bernard's PERSONAL TikTok
("Bernard Uriza Orozco"); @plusvalialeaks lived in an MCP `isolatedContext: "plusvalialeaks"`,
which does not survive an MCP/Chrome restart (2026-10-06: it was back at the login page). Verify
with `fetch('/tiktokstudio/api/web/user?aid=1988')` → `NickName` before touching the uploader;
if it is not the channel, stop. The channel shows `NickName` "user12679347118" (handle
@plusvalialeaks) until Bernard renames it. Switching (2026-10-06): TikTok web has no account
switcher — Bernard logs out of his personal account himself; then a Playwright script fills
`/login/phone-or-email/email` from `~/.secrets/tiktok-plusvalialeaks.txt` (TIKTOK_EMAIL,
TIKTOK_PASSWORD; never print them) and TikTok asks for a 6-digit code mailed to the channel's
Gmail — that code is Bernard's to type. AI label switch: click `.Switch__content` near the
"AI-generated content" text (the thumb span intercepts Playwright clicks), then "Turn on".

The upload is one script (Playwright over CDP, playwright from arbor-tts's node_modules); it
re-checks the account on every command and never posts:
```bash
U=../.claude/skills/satirical-tiktok/scripts/tt_upload.mjs
node $U open  build_<id>/<id>-tiktok.mp4                       # own tab + account check + attach
node $U fill  description-<id>.md build_<id>/<id>-cover.jpg    # caption, AI label, cover, privacy
node $U check <scratch>/tt-form.png description-<id>.md        # caption as typed + privacy; exit 1 on mismatch; READ both
```
**Privacy is a line in the description's header, not a step**: `privacy: Only you` above the
first `---` for any video tied to a live dispute (cambiazo, denuncia, deposito: the lease exit,
2026-10). No line = Everyone. `fill` applies it; `check` fails when the form disagrees. Going
public later is Bernard's call in Studio (the posts list shows it as "Only me").
`fill` reports any caption line that did not land and refuses emoji with U+FE0F (✍️ made the
Draft editor drop the cambiazo's key line; use 📝/✅). Leave location empty (TikTok suggests
places near the account). **Post is Bernard's click**: the auto-mode classifier blocks
`post_video_button` ([Real-World Transactions], 2026-10-07) even after his "sí" — hand him the
filled tab, then confirm the post on `/tiktokstudio/content` (newest `a[href*="/video/"]`).
Never automate profile edits: 5–6 retries earned a 24 h profile-edit ban (memory
`canal-plusvalialeaks`).

**A deleted post is RESTORED, never re-uploaded.** TikTok keeps it 30 days with its likes and
comments; the only route is the app (Profile > Menu > Settings and privacy > Activity center >
Recently deleted > Restore) — tiktok.com/setting and Studio have no such page (checked
2026-10-07). Re-uploading first leaves two copies; Tulum lost its 3 likes that way. No post is
ever deleted by script (memory `canal-plusvalialeaks` has the guard any future automation needs).

## 7. Facebook Reels — same cut, its own hook, caption and encode

Bernard's audience is on Facebook (2026-10-07): Vidanta goes to his personal profile, the rest
to a "Plusvalía Leaks" Page. The cut, voice and music are the TikTok ones; three things change.

- **Encode.** `picturelock burn-subtitles --target reel` = Meta's Reels spec
  (developers.facebook.com/docs/video-api/guides/reels-publishing, read 2026-10-07): 1080x1920,
  H.264 4:2:0, fixed 30 fps, closed GOP 2 s, AAC-LC 48 kHz **stereo** (our masters are mono),
  +faststart, 3–90 s (it refuses anything else). Re-check that page before raising a limit.
- **Hook per target.** `cards/<id>.json` holds the overlays (never shell history):
  `{"hook": {"tiktok": "TEXT@0+1.6", "reel": "TEXT@0+3"}, "cards": ["TEXT@START+SECONDS", ...]}`.
  The reel hook stops the scroll on the subject (Vidanta: "1,211 vencejos muertos en el Sótano
  de las Golondrinas" over the birds), not on a logo. Render and verify:
  ```bash
  python3 -I ../.claude/skills/satirical-tiktok/scripts/render_target.py <id> reel     # build_<id>/<id>-reel.mp4
  python3 -I ../.claude/skills/satirical-tiktok/scripts/verify_render.py <id> --target reel
  ```
  verify_render fails on the spec (codecs, size, fps, stereo, keyframe gaps, duration) and when
  the burned .ass does not open on the reel hook before 3 s. Read `<id>-reel-strip.png`: 9:16
  crops more than the phone canvas, so check cards and captions stay on screen.
- **Caption per target.** `facebook-<id>.md`, the post between two `---`: opens on the hook's
  fact, then the receipt links. **Risk rule for videos that name companies: the post asserts
  nothing the cited document does not say, in the document's words** (Bernard's draft said
  "comercial"; the punto de acuerdo says "película promocional", and the post says that). No
  adjective the documents do not use; no tag or @mention of the company.
- **Hashtags: none, or two at most.** The measured three-layer rule is TikTok's (step 1);
  Facebook's reach does not come from hashtags, and a block of them reads as spam in a feed.
- **Upload is Bernard's, by hand.** No automated clicks on Facebook, destructive or not.

## Known traps

- **A receipt must survive the clip's zoom.** stills_to_clips zooms to 1.2x, which leaves 982 of
  1178 px visible; receipt_card panels are 940 px for that reason. At 1080 the zoom ate the "1"
  of "12 DOCE MESES" — a receipt that misstates its own number. Check the frame at the zoom's
  peak (end of an "in" shot, start of an "out" one), not only the mid-frame.

- **Reproduce before patching shared code.** A fix in `picturelock/src` ships only with a test
  that FAILS on the old code. The cambiazo session rewrote mix_audio.py on a theory (graph
  shape) whose test passed on HEAD; the cause was the input (color tags, step 2). First diff the
  failing input against the last good build (`build_vidanta/trimmed.mp4`): `ffprobe` stream
  fields, `color_range`, `time_base`.
- Compare old vs new code in a `git worktree` or a copy under scratch, never `git stash` in a
  tree with someone else's uncommitted work.
- A law or a primary PDF a research agent could not read: go to the primary PDFs yourself. The law itself is on diputados.gob.mx: WebFetch can't read those PDFs,
  but it saves them — `pdftotext -layout` the saved file and grep the article.

- `trim=duration=` in concat added a frame to every clip whose length rounds up (fixed
  5a69790: trims by frame count). If trimmed.mp4 is not beats×25 frames, suspect the tooling.
- This Mac's gate blocks `cd` into rule trees and `head` on `.env` files: use absolute paths,
  print only variable names (`cut -d= -f1 .env`).
- The debug Chrome on :9333 is Bernard's live browser (he may be watching something in it):
  open your own tab, never close his.

## Tarjetas con metraje detrás (Bernard, 2026-11-04)

Ninguna tarjeta ni recibo va sobre negro si hay metraje que venga al caso: la película, el juego, la marcha o el político de lo que se está hablando. En `shots/<id>.json`, el plano `file` lleva `"behind": {"src": "<video>", "from": <s>, "credit": "<crédito>"}`; `stills_to_clips.py` atenúa el metraje y pone una franja oscura detrás del texto. El crédito es obligatorio. Se elige metraje sin texto propio y sin gente privada identificable, y se mira un cuadro del resultado antes de la toma final.

