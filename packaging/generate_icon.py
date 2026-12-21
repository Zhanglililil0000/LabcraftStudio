"""Generate a multi-resolution Windows .ico file for LabcraftStudio using PySide6 (zero extra deps)."""

from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#004990"/>
      <stop offset="100%" stop-color="#0f6bc4"/>
    </linearGradient>
    <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0.02"/>
    </linearGradient>
  </defs>
  <rect x="12" y="12" width="232" height="232" rx="54" fill="url(#bg)"/>
  <line x1="42" y1="186" x2="214" y2="186" stroke="#ffffff" stroke-opacity="0.45" stroke-width="8" stroke-linecap="round"/>
  <path d="M44 180 C76 180 96 170 110 124 L126 68 L142 128 C154 170 176 180 212 180 Z" fill="url(#fill)"/>
  <path d="M44 180 C76 180 96 170 110 124 L126 68 L142 128 C154 170 176 180 212 180"
        fill="none" stroke="#ffffff" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="126" cy="68" r="14" fill="#F18D00"/>
  <circle cx="126" cy="68" r="22" fill="#F18D00" fill-opacity="0.28"/>
</svg>"""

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
    renderer = QSvgRenderer(QByteArray(ICON_SVG.encode("utf-8")))
    entries = [(size, render_png(renderer, size)) for size in SIZES]
    write_ico(out_path, entries)
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
