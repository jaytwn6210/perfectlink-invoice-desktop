"""Create a multi-resolution Windows icon from the approved artwork."""

from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "app-icon.png"
TARGET = ROOT / "assets" / "app.ico"
SIZES = [(n, n) for n in (16, 24, 32, 48, 64, 128, 256)]


def main() -> None:
    with Image.open(SOURCE) as image:
        if image.width != image.height:
            raise ValueError("Icon source must be square")
        image = image.convert("RGBA")
        visible = image.getchannel("A").point(lambda alpha: 255 if alpha >= 32 else 0).getbbox()
        if visible is None:
            raise ValueError("Icon source is transparent")
        left, top, right, bottom = visible
        side = round(max(right - left, bottom - top) * 1.10)
        center_x = (left + right) / 2
        center_y = (top + bottom) / 2
        crop_left = round(center_x - side / 2)
        crop_top = round(center_y - side / 2)
        image.crop((crop_left, crop_top, crop_left + side, crop_top + side)).save(
            TARGET, format="ICO", sizes=SIZES
        )
    with Image.open(TARGET) as icon:
        actual = icon.ico.sizes()
    if not set(SIZES).issubset(actual):
        raise ValueError(f"Missing icon sizes: {set(SIZES) - actual}")


if __name__ == "__main__":
    main()
