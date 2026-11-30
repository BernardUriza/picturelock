"""Channel-look cards for pa-01: chat window (beat 2), orange lesson card (beat 4), homework close (beat 8), thumbnail."""
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT = "/tmp/pa01/cards"
MENLO = "/System/Library/Fonts/Menlo.ttc"
BG, PANEL, BORDER = "#0B0B0D", "#08080A", "#3A3A40"
GREEN, CYAN, ORANGE, RED, GRAY, WHITE, DIM = "#6BFF45", "#18F0FF", "#FF9A3C", "#FF4D5E", "#9A9AA2", "#E4E4E8", "#77777F"
W, H = 1920, 920
LOGO = __import__("os").environ.get("PA_LOGO", "avatar-800.png")  # the channel avatar


def round_logo(size):
    logo = Image.open(LOGO).convert("RGBA").resize((size, size))
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse([2, 2, size - 3, size - 3], fill=255)
    logo.putalpha(m)
    return logo


def font(size, bold=False):
    return ImageFont.truetype(MENLO, size, index=1 if bold else 0)


def window(img, box, title):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 18, fill=PANEL, outline=BORDER, width=3)
    d.line([(x0, y0 + 56), (x1, y0 + 56)], fill=BORDER, width=2)
    for i, c in enumerate(["#FF5F57", "#FEBC2E", "#28C840"]):
        cx = x0 + 34 + i * 30
        d.ellipse([cx - 9, y0 + 19, cx + 9, y0 + 37], fill=c)
    f = font(22)
    tw = d.textlength(title, font=f)
    d.text(((x0 + x1 - tw) / 2, y0 + 16), title, font=f, fill=DIM)
    return d


def glow_text(img, xy, text, f, fill, radius=8):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, text, font=f, fill=fill)
    blur = layer.filter(ImageFilter.GaussianBlur(radius))
    img.alpha_composite(blur)
    img.alpha_composite(layer)


def chat():
    msgs = [
        ("tú", "¿por qué falla esto?\n  def total(xs): return sum(x.precio for x in xs)", WHITE),
        ("chat", "Prueba con esto:\n  def total(xs): return sum(x['precio'] for x in xs)", CYAN),
        ("tú", "sigue fallando:\n  TypeError: string indices must be integers", WHITE),
        ("chat", "¡Perdón! Prueba con esto otro:", CYAN),
    ]
    tags = ["copias", "pegas", "te equivocas", "vuelves a copiar"]
    for stage in range(1, 5):
        img = Image.new("RGBA", (W, H), BG)
        d = window(img, (110, 70, 1250, 860), "una ventana de chat cualquiera")
        y = 150
        for who, text, col in msgs[:stage]:
            right = who == "tú"
            f = font(26)
            lines = text.split("\n")
            bw = max(d.textlength(l, font=f) for l in lines) + 48
            bh = 38 * len(lines) + 34
            x = 1210 - bw if right else 150
            d.rounded_rectangle([x, y, x + bw, y + bh], 14, fill="#1E1E22" if right else "#101418",
                                outline=BORDER if right else "#1B5E66", width=2)
            for i, l in enumerate(lines):
                d.text((x + 24, y + 17 + 38 * i), l, font=f, fill=col if i == 0 else GRAY)
            y += bh + 26
        f2 = font(40, bold=True)
        for i, t in enumerate(tags[:stage]):
            glow_text(img, (1340, 230 + i * 120), ("→ " if i else "  ") + t, f2, ORANGE if i == stage - 1 else DIM, 6)
        glow_text(img, (1340, 730), "  ↺ otra vez", font(34), DIM if stage < 4 else RED, 4)
        img.convert("RGB").save(f"{OUT}/chat-{stage}.png")


def lesson():
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    f = font(58, bold=True)
    text = "// regla que se olvida → hook que bloquea"
    tw = d.textlength(text, font=f)
    x, y = (W - tw) / 2, H / 2 - 40
    d.rounded_rectangle([x - 50, y - 50, x + tw + 50, y + 110], 12, outline=ORANGE, width=4)
    glow_text(img, (x, y), text, f, ORANGE, 10)
    img.convert("RGB").save(f"{OUT}/lesson.png")


def homework():
    lines = [
        ("$ > tu tarea", GREEN, True),
        ("// crea CLAUDE.md en tu proyecto", GRAY, False),
        ("// escribe 3 reglas que YA te dolieron", GRAY, False),
        ("// la próxima vez que se le olvide una: conviértela en hook", GRAY, False),
    ]
    logo = round_logo(150)
    for stage in range(1, 6):
        img = Image.new("RGBA", (W, H), BG)
        d = window(img, (150, 60, 1770, 860), "~/tu-proyecto — bash")
        img.alpha_composite(logo, (1580, 90))
        shown = lines[: min(stage + 1, 4)] if stage < 3 else lines
        y = 150
        for text, col, big in shown:
            f = font(64 if big else 40, bold=big)
            if big:
                glow_text(img, (220, y), text, f, col, 10)
            else:
                d.text((220, y), text, font=f, fill=col)
            y += 110 if big else 70
        if stage >= 4:
            f = font(46, bold=True)
            t = "[ LIVE ] > JUEVES 8:00 PM (MX)"
            tw = d.textlength(t, font=f)
            d.rounded_rectangle([220, 560, 220 + tw + 60, 650], 10, outline=ORANGE, width=4)
            glow_text(img, (250, 576), t, f, ORANGE, 6)
        if stage >= 5:
            f = font(46, bold=True)
            t = "_ VEN, TE ESPERO."
            tw = d.textlength(t, font=f)
            d.rounded_rectangle([220, 690, 220 + tw + 60, 780], 10, outline=RED, width=4)
            glow_text(img, (250, 706), t, f, RED, 6)
        img.convert("RGB").save(f"{OUT}/homework-{stage}.png")


def thumbnail():
    Wt, Ht = 1280, 720
    img = Image.new("RGBA", (Wt, Ht), BG)
    d = ImageDraw.Draw(img)
    # faint code backdrop, like the banner
    f = font(22)
    back = ["$ git log --oneline | wc -l", "jq '.hooks | keys' .claude/settings.json",
            "uv run picturelock run --from keyframes", "hooks.on(\"PreToolUse\")", "// regla que se olvida → hook",
            "sed -n 1,11p .claude/hooks/disco-antes-de-trabajar.py"]
    for i in range(18):
        d.text((20 + (i % 3) * 40, 10 + i * 40), back[i % len(back)], font=f, fill="#17171B")
    d = window(img, (60, 150, 1220, 640), "~/videopipe — bash")
    logo = round_logo(170)
    img.alpha_composite(logo, (1010, 20))
    glow_text(img, (110, 230), "$ > claude", font(80, bold=True), GREEN, 12)
    glow_text(img, (110, 340), "\"hazme un noticiero\"", font(62, bold=True), CYAN, 10)
    f = font(56, bold=True)
    t = "877 commits"
    tw = d.textlength(t, font=f)
    d.rounded_rectangle([110, 470, 110 + tw + 60, 570], 12, outline=ORANGE, width=5)
    glow_text(img, (140, 487), t, f, ORANGE, 8)
    glow_text(img, (110 + tw + 110, 497), "hooks · skills", font(40, bold=True), WHITE, 0)
    glow_text(img, (70, 40), "CLAUDE CODE", font(84, bold=True), WHITE, 0)
    img.convert("RGB").save(f"{OUT}/thumbnail.jpg", quality=92)


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    chat(); lesson(); homework(); thumbnail()
    print("ok")
