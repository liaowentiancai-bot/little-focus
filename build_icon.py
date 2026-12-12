"""Export the timer's existing Tk icon to a multi-size Windows ICO."""
from pathlib import Path
import runpy
import struct
import tkinter as tk


def main():
    base = Path(__file__).resolve().parent
    module = runpy.run_path(str(base / "pomodoro.pyw"))
    root = tk.Tk()
    root.withdraw()
    try:
        app = module["App"](root)
        sizes = (16, 32, 48, 64, 128, 256)
        images = []
        for size in sizes:
            scaled = app.icon.zoom(size, size).subsample(32, 32)
            # DIB entries also work with the Win32 icon loader used by Tk.
            pixels = bytearray()
            for y in reversed(range(size)):
                for x in range(size):
                    red, green, blue = scaled.get(x, y)
                    pixels.extend((blue, green, red, 255))
            mask = bytes(((size + 31) // 32) * 4 * size)
            header = struct.pack("<IiiHHIIiiII", 40, size, size * 2,
                                 1, 32, 0, len(pixels), 0, 0, 0, 0)
            images.append(header + pixels + mask)
            if size == 128:
                scaled.write(str(base / "timer-icon-preview.png"), format="png")
        offset = 6 + 16 * len(sizes)
        entries = []
        for size, data in zip(sizes, images):
            entries.append(struct.pack("<BBBBHHII", size % 256, size % 256,
                                       0, 0, 1, 32, len(data), offset))
            offset += len(data)
        (base / "timer-green.ico").write_bytes(
            struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries) + b"".join(images)
        )
        print("Exported the existing app icon at 6 sizes.")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
