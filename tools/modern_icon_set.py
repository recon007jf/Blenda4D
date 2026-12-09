# The Modern icon set: blenda4d/icons_modern/source/{bluerei,blenda}/*.svg -> blenda4d/icons_modern/set/<name>.png.
#   python3 tools/modern_icon_set.py            (needs rsvg-convert and Pillow)
# Each picture is trimmed to its drawing and scaled so its longer side fills FILL of the square, centred: the designs
# leave different margins (a cube 69 %, a camera 88 %), and drawn side by side they must look the same size.
# Bluerei's deformer icons whose name is also one of his other icons get a "deformer_" prefix.
import io
import os
import subprocess

from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blenda4d", "icons_modern")
OUT = os.path.join(ROOT, "set")
SIZE = 128
FILL = 0.86
HIRES = 512


def render(svg):
    png = subprocess.run(["rsvg-convert", "-w", str(HIRES), "-h", str(HIRES), svg], capture_output=True, check=True).stdout
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if box is None:
        return im.resize((SIZE, SIZE), Image.LANCZOS)
    im = im.crop(box)
    k = FILL * SIZE / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    out.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2), im)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    top = os.path.join(ROOT, "source", "bluerei")
    jobs = []
    for folder in (top, os.path.join(top, "Deformers"), os.path.join(ROOT, "source", "blenda")):
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if not f.endswith(".svg"):
                continue
            name = f[:-4].lower()
            if folder.endswith("Deformers") and os.path.exists(os.path.join(top, f)):
                name = "deformer_" + name
            jobs.append((os.path.join(folder, f), name))
    for svg, name in jobs:
        render(svg).save(os.path.join(OUT, name + ".png"))
    print(len(jobs), "icons in", OUT)


if __name__ == "__main__":
    main()
