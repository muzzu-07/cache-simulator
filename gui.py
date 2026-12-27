"""Desktop GUI for the cache simulator:  python gui.py"""
import ctypes
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from cycler import cycler
from matplotlib import rcParams
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageDraw, ImageTk   # Pillow is installed with matplotlib

from cache_sim import simulate, load_trace
from experiments import DEFAULT, EXPERIMENTS, draw
from workloads import TRACE_DIR, generate_traces

ASSOC_CHOICES = {"1 (direct-mapped)": 1, "2": 2, "4": 4, "8": 8, "full": 0}
RESULT_ROWS = [("accesses", "Accesses"), ("hits", "Hits"), ("misses", "Misses"),
               ("hit_rate", "Hit rate"), ("miss_rate", "Miss rate"),
               ("reads", "Reads"), ("read_misses", "Read misses"),
               ("read_miss_rate", "Read miss rate"),
               ("writes", "Writes"), ("write_misses", "Write misses")]
BIG_RESULTS = ["hit_rate", "miss_rate", "read_miss_rate", "misses"]


# ---------- look ----------
BG, CARD, INK, MUTED, LINE = "#F1F4F6", "#FFFFFF", "#15222E", "#5B6976", "#DCE2E7"
ACCENT, ACCENT_HOVER, ACCENT_DOWN, SOFT, OFF = "#0F766E", "#0C655E", "#0A524C", "#E3F1EF", "#A9B8B7"
FONT = "Segoe UI"

rcParams.update({
    "font.family": [FONT, "DejaVu Sans"], "font.size": 9,
    "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": LINE, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlepad": 10, "axes.axisbelow": True,
    "figure.titlesize": 12, "figure.titleweight": "bold",
    "axes.prop_cycle": cycler(color=[ACCENT]), "lines.linewidth": 2.2, "lines.markersize": 6,
})


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cache Simulator")
        if os.name == "nt":
            self.iconbitmap(default=os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "icon.ico"))
        self.scale = self.winfo_fpixels("1i") / 96   # 1.25 on a 125% display
        px = self.px
        w = min(px(1280), self.winfo_screenwidth())
        h = min(px(760), self.winfo_screenheight() - px(80))
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+{px(10)}")
        self.minsize(min(px(1000), w), min(px(620), h))
        self.configure(bg=BG)
        self.jobs = queue.Queue()   # worker thread -> UI thread
        self.busy = False
        self.trace_paths = {}
        self.values = {key: tk.StringVar(value="–") for key, _ in RESULT_ROWS}
        self.status = tk.StringVar(value="Ready")
        self.build_styles()

        side = ttk.Frame(self, style="Card.TFrame", padding=(px(20), px(16)))
        side.pack(side="left", fill="y", padx=(px(16), 0), pady=px(16))
        self.build_settings(side)

        main = ttk.Frame(self, style="Page.TFrame")
        main.pack(side="left", fill="both", expand=True, padx=px(16), pady=px(16))
        self.build_results(main)

        chart = ttk.Frame(main, style="Card.TFrame", padding=px(12))
        chart.pack(fill="both", expand=True, pady=(px(12), 0))
        self.figure = Figure(figsize=(8, 3), dpi=100, facecolor=CARD)
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart)
        self.canvas.get_tk_widget().configure(highlightthickness=0, bg=CARD)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.show_hint()

        self.refresh_traces()
        self.after(100, self.poll)

    def px(self, n):
        return round(n * self.scale)

    # ---------- styles ----------
    def rounded(self, fill, border, back, radius):
        """Smooth rounded rectangle. ttk tiles the middle, so a wide middle keeps redraws fast."""
        r = self.px(radius)
        side, zoom = 2 * r + 160, 4
        img = Image.new("RGB", (side * zoom, side * zoom), back)
        ImageDraw.Draw(img).rounded_rectangle((0, 0, side * zoom - 1, side * zoom - 1), r * zoom,
                                              fill=fill, outline=border, width=zoom)
        photo = ImageTk.PhotoImage(img.resize((side, side), Image.LANCZOS), master=self)
        self.images.append(photo)   # Tk does not keep a reference itself
        return photo

    def build_styles(self):
        self.images = []
        s, px = ttk.Style(self), self.px
        s.theme_use("clam")
        s.configure(".", font=(FONT, 10), background=CARD, foreground=INK)

        def element(name, radius, normal, *states, padding=0):
            s.element_create(name, "image", normal, *states, border=px(radius), padding=padding, sticky="nsew",
                             width=px(2 * radius), height=px(2 * radius))

        element("Card.bg", 12, self.rounded(CARD, LINE, BG, 12))
        s.layout("Card.TFrame", [("Card.bg", {"sticky": "nsew"})])
        s.configure("Page.TFrame", background=BG)

        def button(name, normal, hover, down, off, border, text, off_text):
            r = lambda fill, edge=None: self.rounded(fill, edge or fill, CARD, 8)
            element(name + ".bg", 8, r(normal, border), ("disabled", r(off)), ("pressed", r(down)),
                    ("focus", r(hover, INK)), ("active", r(hover)))
            s.layout(name, [(name + ".bg", {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
            s.configure(name, padding=(px(12), px(8)), anchor="center", foreground=text, font=(FONT, 10, "bold"))
            s.map(name, foreground=[("disabled", off_text)])
        button("Main.TButton", ACCENT, ACCENT_HOVER, ACCENT_DOWN, OFF, ACCENT, "white", "white")
        button("Soft.TButton", SOFT, "#D3E8E5", "#C2DDD9", "#EEF1F3", SOFT, ACCENT, "#8A98A3")

        field = lambda fill, edge: self.rounded(fill, edge, CARD, 8)
        element("Box.field", 8, field(CARD, "#8795A1"), ("disabled", field("#EEF1F3", LINE)),
                ("focus", field(CARD, ACCENT)), ("active", field("#F7F9FA", MUTED)),
                padding=(px(2), px(2), px(8), px(2)))   # keeps the arrow off the rounded border
        s.layout("TCombobox", [("Box.field", {"sticky": "nsew", "children": [
            ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
            ("Combobox.padding", {"sticky": "nsew", "children": [("Combobox.textarea", {"sticky": "nsew"})]})]})])
        s.configure("TCombobox", padding=(px(10), px(7)), arrowsize=px(13), arrowcolor=MUTED,
                    background=CARD, bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, relief="flat",
                    selectbackground=CARD, selectforeground=INK, insertcolor=INK)
        s.map("TCombobox", foreground=[("disabled", MUTED)], background=[("active", "#F7F9FA")])
        for option, value in {"background": CARD, "foreground": INK, "selectBackground": ACCENT,
                              "selectForeground": "white", "font": (FONT, 10), "borderWidth": 0}.items():
            self.option_add("*TCombobox*Listbox." + option, value)

        s.configure("Title.TLabel", font=(FONT, 17, "bold"))
        s.configure("Head.TLabel", font=(FONT, 11, "bold"))
        s.configure("Muted.TLabel", foreground=MUTED, font=(FONT, 9))
        s.configure("Big.TLabel", font=(FONT, 20, "bold"))
        s.configure("Key.Big.TLabel", foreground=ACCENT)
        s.configure("Small.TLabel", font=(FONT, 11, "bold"))
        s.configure("Line.TFrame", background=LINE)

    # ---------- layout ----------
    def build_settings(self, parent):
        px = self.px
        parent.columnconfigure((0, 1), weight=1, uniform="half")

        def wide(widget, row, pady=(0, 0)):
            widget.grid(row=row, column=0, columnspan=2, sticky="ew", pady=pady)
            return widget

        wide(ttk.Label(parent, text="Cache Simulator", style="Title.TLabel"), 0)
        wide(ttk.Label(parent, text="Choose a trace and a cache, then run.", style="Muted.TLabel"), 1, (0, px(8)))

        self.trace = self.combo(parent, 2, 0, "Trace", [], "", readonly=True, span=2)
        ttk.Button(parent, text="Browse…", style="Soft.TButton", command=self.browse).grid(
            row=4, column=0, sticky="ew", padx=(0, px(5)), pady=(px(8), 0))
        self.gen_button = ttk.Button(parent, text="Generate traces", style="Soft.TButton", command=self.generate)
        self.gen_button.grid(row=4, column=1, sticky="ew", padx=(px(5), 0), pady=(px(8), 0))

        self.size = self.combo(parent, 5, 0, "Cache size (bytes)", ["1024", "2048", "4096", "8192", "16384"], str(DEFAULT["size"]))
        self.block = self.combo(parent, 5, 1, "Block size (bytes)", ["16", "32", "64", "128"], str(DEFAULT["block"]))
        self.assoc = self.combo(parent, 7, 0, "Associativity", list(ASSOC_CHOICES), "2", readonly=True)
        self.policy = self.combo(parent, 7, 1, "Replacement policy", EXPERIMENTS["policy"], DEFAULT["policy"], readonly=True)
        self.run_button = wide(ttk.Button(parent, text="Run simulation", style="Main.TButton", command=self.run_one), 9, (px(16), 0))

        wide(ttk.Frame(parent, style="Line.TFrame", height=1), 10, (px(16), px(10)))
        wide(ttk.Label(parent, text="Compare", style="Head.TLabel"), 11)
        self.compare = self.combo(parent, 12, 0, "Setting to change", list(EXPERIMENTS), "assoc", readonly=True, span=2)
        self.compare_button = wide(ttk.Button(parent, text="Draw comparison graph", style="Soft.TButton", command=self.run_compare), 14, (px(10), 0))

        parent.rowconfigure(15, weight=1)
        wide(ttk.Label(parent, textvariable=self.status, style="Muted.TLabel", wraplength=px(265), anchor="sw"),
             15, (px(12), 0)).grid(sticky="sew")

    def combo(self, parent, row, column, text, values, default, readonly=False, span=1):
        gap = self.px(5)
        padx = 0 if span == 2 else ((0, gap) if column == 0 else (gap, 0))
        ttk.Label(parent, text=text, style="Muted.TLabel").grid(
            row=row, column=column, columnspan=span, sticky="w", padx=padx, pady=(self.px(10), self.px(3)))
        c = ttk.Combobox(parent, values=values, width=15, state="readonly" if readonly else "normal")
        c.set(default)
        c.grid(row=row + 1, column=column, columnspan=span, sticky="ew", padx=padx)
        c.bind("<<ComboboxSelected>>", lambda e: c.selection_clear())
        return c

    def build_results(self, parent):
        px, names = self.px, dict(RESULT_ROWS)
        tiles = ttk.Frame(parent, style="Page.TFrame")
        tiles.pack(fill="x")
        for i, key in enumerate(BIG_RESULTS):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            tile = ttk.Frame(tiles, style="Card.TFrame", padding=(px(16), px(12)))
            tile.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else px(12), 0))
            ttk.Label(tile, text=names[key], style="Muted.TLabel").pack(anchor="w")
            ttk.Label(tile, textvariable=self.values[key],
                      style="Key.Big.TLabel" if i == 0 else "Big.TLabel").pack(fill="x")

        strip = ttk.Frame(parent, style="Card.TFrame", padding=(px(16), px(10)))
        strip.pack(fill="x", pady=(px(12), 0))
        for i, key in enumerate(k for k in names if k not in BIG_RESULTS):
            strip.columnconfigure(i, weight=1, uniform="cell")
            ttk.Label(strip, text=names[key], style="Muted.TLabel").grid(row=0, column=i, sticky="w")
            ttk.Label(strip, textvariable=self.values[key], style="Small.TLabel").grid(row=1, column=i, sticky="ew")

    def show_hint(self):
        self.figure.clear()
        self.figure.text(0.5, 0.5, "Pick a setting under \"Compare\" and press\n"
                         "\"Draw comparison graph\" to see its effect here.",
                         ha="center", va="center", color=MUTED, fontsize=11)
        self.canvas.draw_idle()

    # ---------- inputs ----------
    def refresh_traces(self, select=None):
        if os.path.isdir(TRACE_DIR):
            for f in sorted(os.listdir(TRACE_DIR)):
                if f.endswith(".txt"):
                    self.trace_paths[f[:-4]] = os.path.join(TRACE_DIR, f)
        self.trace["values"] = list(self.trace_paths)
        if select or (self.trace_paths and not self.trace.get()):
            self.trace.set(select or next(iter(self.trace_paths)))
        if not self.trace_paths:
            self.status.set("No traces yet — press \"Generate traces\" or Browse… for a trace file.")

    def browse(self):
        path = filedialog.askopenfilename(title="Choose a trace file", initialdir=TRACE_DIR,
                                          filetypes=[("Trace files", "*.txt"), ("All files", "*.*")])
        if path:
            name = os.path.basename(path)
            self.trace_paths[name] = path
            self.refresh_traces(select=name)

    def read_form(self):
        """Reads the form; raises ValueError with a message the user can act on."""
        if not self.trace.get():
            raise ValueError("Choose a trace first (or press \"Generate traces\").")
        try:
            size, block = int(self.size.get()), int(self.block.get())
        except ValueError:
            raise ValueError("Cache size and block size must be whole numbers of bytes.") from None
        return {"size": size, "block": block,
                "assoc": ASSOC_CHOICES[self.assoc.get()], "policy": self.policy.get()}

    # ---------- background work ----------
    def start(self, message, work, done):
        if self.busy:
            return
        self.busy = True
        for b in (self.run_button, self.compare_button, self.gen_button):
            b.state(["disabled"])
        self.status.set(message)
        self.config_cursor("watch")

        def worker():
            try:
                self.jobs.put((done, work(), None))
            except Exception as e:  # shown to the user in the UI thread
                self.jobs.put((done, None, e))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            done, result, error = self.jobs.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            for b in (self.run_button, self.compare_button, self.gen_button):
                b.state(["!disabled"])
            self.config_cursor("")
            if error:
                self.status.set("Error: " + str(error))
                messagebox.showerror("Cache Simulator", str(error))
            else:
                done(result)
        self.after(100, self.poll)

    def config_cursor(self, cursor):
        self.configure(cursor=cursor)

    # ---------- actions ----------
    def generate(self):
        def done(_):
            self.refresh_traces()
            self.status.set(f"Generated {len(self.trace_paths)} traces")
        self.start("Generating traces…", lambda: generate_traces(log=lambda _: None), done)

    def run_one(self):
        try:
            cfg = self.read_form()
        except ValueError as e:
            return messagebox.showerror("Cache Simulator", str(e))
        name, path = self.trace.get(), self.trace_paths[self.trace.get()]

        def done(result):
            for key, _ in RESULT_ROWS:
                v = result[key]
                self.values[key].set(f"{v:.2%}" if isinstance(v, float) else f"{v:,}")
            self.status.set(f"{name}: {result['miss_rate']:.2%} miss rate")
        self.start(f"Simulating {name}…", lambda: simulate(load_trace(path), **cfg), done)

    def run_compare(self):
        try:
            cfg = self.read_form()
        except ValueError as e:
            return messagebox.showerror("Cache Simulator", str(e))
        setting, name = self.compare.get(), self.trace.get()
        path = self.trace_paths[name]

        def work():
            trace = load_trace(path)
            return [simulate(trace, **{**cfg, setting: v}) for v in EXPERIMENTS[setting]]

        def done(results):
            draw(self.figure, {name: results}, setting, f"{name}: effect of {setting}")
            self.canvas.draw_idle()
            self.status.set(f"Compared {len(results)} values of {setting} on {name}")
        self.start(f"Comparing {setting} on {name}…", work, done)


if __name__ == "__main__":
    if os.name == "nt":
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # sharp text on scaled displays
    App().mainloop()
