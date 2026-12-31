"""Outline overlay: the model's front silhouette against the VGAC input picture's silhouette.

    python -X utf8 front_overlay.py <silhouette.png> <overlay_out.png> [--input docs/look/concept/<asset>/front.png]

silhouette.png is the review set's front silhouette (black on white, from `look views`). --input is the picture
the VGAC asset started from: the approved front concept. Both shapes are scaled to the same size, each fitted to its
own bounding box, so the number measures shape, not framing or distance.

Prints one line: "OVERLAP iou=0.785 ..." with the overlay saved to overlay_out.png (red: model only, blue: input
only, purple: both), or "no input picture ..." when the input is missing. Always exits 0: this is a warning only,
never a fail.
"""
import argparse
import os
import sys

from PIL import Image, ImageChops, ImageDraw

BOX = 256            # both shapes are fitted to a BOX x BOX canvas
EDGE = 8             # margin kept clear of the canvas edge
BG_TOLERANCE = 40    # a pixel this far from the background colour counts as shape


def shape_mask(img):
    """A 0/255 mask of the shape: by alpha when the picture has transparency, else by difference from its corner."""
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    if alpha.getextrema()[0] < 255:
        return alpha.point(lambda v: 255 if v > 127 else 0)
    rgb = rgba.convert("RGB")
    bg = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
    diff = ImageChops.difference(rgb, bg).convert("L")
    return diff.point(lambda v: 255 if v > BG_TOLERANCE else 0)


def normalised(mask):
    """The shape cropped to its bounding box, scaled to fit BOX and centred on a BOX x BOX canvas. None when empty."""
    box = mask.getbbox()
    if box is None:
        return None
    crop = mask.crop(box)
    w, h = crop.size
    k = (BOX - 2 * EDGE) / max(w, h)
    size = (max(1, round(w * k)), max(1, round(h * k)))
    fitted = crop.resize(size, Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    canvas = Image.new("L", (BOX, BOX), 0)
    canvas.paste(fitted, ((BOX - size[0]) // 2, (BOX - size[1]) // 2))
    return canvas


def count(mask):
    return mask.histogram()[255]


def overlay(model, inp, iou):
    """The picture: red model only, blue input only, purple both, with the number written on it."""
    model_only = ImageChops.subtract(model, inp)
    input_only = ImageChops.subtract(inp, model)
    both = ImageChops.darker(model, inp)
    out = Image.new("RGB", (BOX, BOX), (255, 255, 255))
    out.paste((40, 110, 255), mask=input_only)
    out.paste((230, 50, 50), mask=model_only)
    out.paste((90, 40, 140), mask=both)
    ImageDraw.Draw(out).text((6, 6), f"IoU {iou:.3f}  red: model  blue: input", fill=(0, 0, 0))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("silhouette", help="the review set's front silhouette picture")
    ap.add_argument("out", help="where to save the overlay picture (PNG)")
    ap.add_argument("--input", help="the VGAC input picture (the approved front concept)")
    a = ap.parse_args(argv)
    if not a.input or not os.path.isfile(a.input):
        print(f"no input picture ({a.input or 'none given'}): overlap not measured, nothing to warn about")
        return 0
    model = normalised(shape_mask(Image.open(a.silhouette)))
    inp = normalised(shape_mask(Image.open(a.input)))
    if model is None or inp is None:
        print("no silhouette found in one of the pictures: overlap not measured")
        return 0
    inter = count(ImageChops.darker(model, inp))
    union = count(ImageChops.lighter(model, inp))
    iou = inter / union if union else 0.0
    overlay(model, inp, iou).save(a.out)
    print(f"OVERLAP iou={iou:.3f} overlay={os.path.abspath(a.out)} (warning only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
