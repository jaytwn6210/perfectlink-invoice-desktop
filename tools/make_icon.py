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
        image.convert("RGBA").save(TARGET, format="ICO", sizes=SIZES)
    with Image.open(TARGET) as icon:
        actual = icon.ico.sizes()
    if not set(SIZES).issubset(actual):
        raise ValueError(f"Missing icon sizes: {set(SIZES) - actual}")


if __name__ == "__main__":
    main()
