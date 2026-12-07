"""Selector interactivo de region (overlay Tkinter transparente).

Se ejecuta como subproceso desde la API para no bloquear el servidor.
Imprime un JSON con {left, top, width, height} y termina.
"""

from __future__ import annotations

import json
import sys

from core.winutil import set_dpi_aware


def main() -> int:
    set_dpi_aware()
    import tkinter as tk

    try:
        import mss

        factory = getattr(mss, "MSS", mss.mss)
        with factory() as sct:
            virtual = sct.monitors[0]
    except Exception:
        virtual = {"left": 0, "top": 0, "width": 1920, "height": 1080}

    left = int(virtual["left"])
    top = int(virtual["top"])
    width = int(virtual["width"])
    height = int(virtual["height"])

    root = tk.Tk()
    root.title("PINKU OCR - Calibrar zona")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.35)
    root.configure(bg="#08060f")
    root.geometry(f"{width}x{height}+{left}+{top}")
    root.lift()
    try:
        root.focus_force()
    except Exception:
        pass

    canvas = tk.Canvas(root, bg="#08060f", highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)

    canvas.create_text(
        width // 2,
        42,
        text="Arrastra un recuadro alrededor SOLO del grafico de velas",
        fill="#ff2a85",
        font=("Segoe UI", 20, "bold"),
    )
    canvas.create_text(
        width // 2,
        78,
        text="ESC o clic derecho para cancelar  ·  evita botones, menus y el eje de precios",
        fill="#f1c40f",
        font=("Segoe UI", 12),
    )

    state = {"start": None, "rect": None, "done": False, "result": None}

    def on_press(event):
        state["start"] = (event.x, event.y)
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline="#ff2a85", width=3, fill="#ff2a85", stipple="gray12",
        )

    def on_drag(event):
        if not state["start"] or not state["rect"]:
            return
        sx, sy = state["start"]
        canvas.coords(state["rect"], sx, sy, event.x, event.y)
        canvas.delete("size")
        canvas.create_text(
            (sx + event.x) // 2,
            max(14, min(sy, event.y) - 16),
            text=f"{abs(event.x - sx)} x {abs(event.y - sy)} px",
            fill="#ffffff",
            font=("Segoe UI", 11, "bold"),
            tags="size",
        )

    def finish(x, y):
        if state["done"]:
            return
        state["done"] = True
        sx, sy = state["start"] or (0, 0)
        x0, x1 = sorted((sx + left, x + left))
        y0, y1 = sorted((sy + top, y + top))
        w = int(x1 - x0)
        h = int(y1 - y0)
        if w >= 40 and h >= 40:
            state["result"] = {"left": int(x0), "top": int(y0), "width": w, "height": h}
        root.quit()

    def on_release(event):
        finish(event.x, event.y)

    def on_cancel(event=None):
        if state["done"]:
            return
        state["done"] = True
        root.quit()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.bind("<Escape>", on_cancel)
    canvas.bind("<Button-3>", on_cancel)
    root.protocol("WM_DELETE_WINDOW", on_cancel)

    root.mainloop()
    try:
        root.destroy()
    except Exception:
        pass

    if state["result"]:
        print(json.dumps(state["result"]))
        sys.stdout.flush()
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
