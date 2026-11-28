"""Erzeugt assets/app.ico (mehrere Groessen) fuer EXE, Installer und Fensterleiste."""
import os
from PIL import Image, ImageDraw

BG, ACCENT, FG = (22, 24, 29), (76, 141, 255), (255, 255, 255)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def draw(size: int) -> Image.Image:
    s = 1024                                  # zuerst gross zeichnen, dann verkleinern (glatte Kanten)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 40, s - 40, s - 40), radius=210, fill=BG + (255,))
    d.rounded_rectangle((40, 40, s - 40, s - 40), radius=210, outline=ACCENT + (255,), width=36)

    def person(cx, head_cy, r, alpha):
        col = FG + (alpha,)
        d.ellipse((cx - r, head_cy - r, cx + r, head_cy + r), fill=col)                  # Kopf
        top = head_cy + r + 34                                                            # Schultern
        d.pieslice((cx - 2.1 * r, top, cx + 2.1 * r, top + 2.4 * r), start=180, end=360, fill=col)  # Schulter-Bogen
    person(s * 0.36, s * 0.40, 105, 150)      # hinterer Account
    person(s * 0.64, s * 0.42, 120, 255)      # vorderer Account
    return img.resize((size, size), Image.LANCZOS)


def main():
    out = os.path.join(HERE, "assets", "app.ico")
    base = draw(256)
    base.save(out, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("geschrieben:", out)
    logo = os.path.join(HERE, "assets", "logo.png")
    draw(44).save(logo, format="PNG")
    print("geschrieben:", logo)


if __name__ == "__main__":
    main()
