"""Рисует значок Rokkie кодом и собирает assets/rokkie.ico (PNG-кадры 16…256)."""
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PyQt6.QtGui import QGuiApplication  # noqa: E402

from rokkie.ui.icons import app_pixmap  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]


def png_bytes(size: int) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    app_pixmap(size).save(buf, "PNG")
    buf.close()
    return bytes(ba)


def main() -> None:
    app = QGuiApplication([])  # noqa: F841
    out_dir = os.path.join(ROOT, "assets")
    os.makedirs(out_dir, exist_ok=True)
    frames = [(s, png_bytes(s)) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries, blobs = b"", b""
    for s, data in frames:
        wh = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", wh, wh, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    with open(os.path.join(out_dir, "rokkie.ico"), "wb") as f:
        f.write(header + entries + blobs)
    with open(os.path.join(out_dir, "rokkie.png"), "wb") as f:
        f.write(png_bytes(256))
    print("OK:", os.path.join(out_dir, "rokkie.ico"))


if __name__ == "__main__":
    main()
