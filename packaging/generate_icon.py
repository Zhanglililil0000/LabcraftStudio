"""Generate a multi-resolution Windows .ico file for LabcraftStudio using PySide6 (zero extra deps)."""

from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_png(renderer: QSvgRenderer, size: int) -> bytes:
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data())


def write_ico(output: Path, png_entries: list[tuple[int, bytes]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack("<HHH", 0, 1, len(png_entries))
    offset = 6 + 16 * len(png_entries)
    dir_entries = []
    payloads = []
    for size, data in png_entries:
        dim = 0 if size >= 256 else size
        dir_entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        payloads.append(data)
        offset += len(data)
    output.write_bytes(header + b"".join(dir_entries) + b"".join(payloads))


def main() -> int:
    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "build" / "LabcraftStudio.ico"
    renderer = QSvgRenderer(str(root / "labcraft" / "branding" / "logo.svg"))
    if not renderer.isValid():
        raise ValueError("Invalid application logo SVG")
    entries = [(size, render_png(renderer, size)) for size in SIZES]
    write_ico(out_path, entries)
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
