from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

import serial
from PIL import Image, ImageTk

from bioimpedance_device import (
    GENDER_FEMALE,
    GENDER_MALE,
    BMH_BI,
    ElectrodeStatus,
    MeasurementMode,
    MeasurementResult,
    explain_serial_error,
    list_serial_ports,
)


BG = "#e7eef5"
CARD = "#ffffff"
TEXT = "#1e293b"
MUTED = "#64748b"
ACCENT = "#f97316"
ACCENT_DARK = "#ea580c"
TEAL = "#0e7490"
TEAL_DARK = "#155e75"
OK = "#15803d"
BAD = "#dc2626"
LINE = "#d5e0ea"
NAVY = "#0f3d4c"
TILE_BLUE = "#e7f3fb"
TILE_AMBER = "#fff3e6"
TILE_GREEN = "#e7f7ee"
TILE_CYAN = "#e6f7f8"
TILE_VIOLET = "#f3eefb"


class BioImpedanceApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Bio-Impedance Calculator")
        self.configure(bg=BG)
        self.geometry("1240x1000")
        self.minsize(1100, 760)

        self.device: Optional[BMH_BI] = None
        self.mode = tk.StringVar(value=MeasurementMode.TWO_ARMS.value)
        self.port = tk.StringVar(value="")
        self.name = tk.StringVar(value="")
        self.sex = tk.StringVar(value="Male")
        self.age = tk.StringVar(value="")
        self.weight = tk.StringVar(value="")
        self.height = tk.StringVar(value="")
        self.duration_min = tk.StringVar(value="5")
        self.status_text = tk.StringVar(value="Connect the BMH05108, then choose a measurement mode.")
        self.progress = tk.DoubleVar(value=0.0)
        self.connected = False
        self.measuring = False
        self.suppress_report = False
        self.stop_event = threading.Event()
        self.ui_queue: queue.Queue = queue.Queue()
        self.measurements: list[dict] = []
        self.latest: Optional[MeasurementResult] = None
        self.electrodes = ElectrodeStatus.from_byte(0xFF)
        self.pad_dots: dict[str, tuple[tk.Canvas, int]] = {}

        self._build_style()
        self._build_ui()
        self.refresh_ports()
        self.after(200, self._drain_queue)
        self.after(600, self._poll_electrodes)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Section.TLabel", background=CARD, foreground=TEAL, font=("Segoe UI Semibold", 12))
        style.configure("TEntry", fieldbackground="#fff", padding=6)
        style.configure("TCombobox", padding=5)
        style.configure("TRadiobutton", background=CARD, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Accent.TButton", background=ACCENT, foreground="#fff", font=("Segoe UI", 11, "bold"), padding=8)
        style.map("Accent.TButton", background=[("active", ACCENT_DARK), ("disabled", "#fdba74")])
        style.configure("Excel.TButton", background=OK, foreground="#fff", font=("Segoe UI", 10, "bold"), padding=8)
        style.map("Excel.TButton", background=[("active", "#166534"), ("disabled", "#86efac")])
        style.configure("Pdf.TButton", background=TEAL, foreground="#fff", font=("Segoe UI", 10, "bold"), padding=8)
        style.map("Pdf.TButton", background=[("active", TEAL_DARK), ("disabled", "#7dd3fc")])
        style.configure("TButton", padding=6, font=("Segoe UI", 10))
        style.configure("Small.TButton", padding=(10, 1), font=("Segoe UI", 9))
        style.configure("orange.Horizontal.TProgressbar", troughcolor="#e2e8f0", background=ACCENT, thickness=12)
        style.configure(
            "Results.Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=TEXT,
            rowheight=26,
            font=("Segoe UI", 9),
            borderwidth=0,
        )
        style.configure(
            "Results.Treeview.Heading",
            background=TEAL,
            foreground="#ffffff",
            font=("Segoe UI Semibold", 9),
            relief="flat",
        )
        style.map("Results.Treeview", background=[("selected", "#ffedd5")], foreground=[("selected", NAVY)])
        style.map("Results.Treeview.Heading", background=[("active", TEAL_DARK)])

    def _card(self, parent: tk.Widget, accent: str = TEAL) -> tuple[tk.Frame, ttk.Frame]:
        wrap = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        tk.Frame(wrap, bg=accent, height=4).pack(fill="x")
        card = ttk.Frame(wrap, style="Card.TFrame", padding=16)
        card.pack(fill="both", expand=True)
        return wrap, card

    def _build_ui(self) -> None:
        outer = ttk.Frame(self, padding=16)
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=NAVY, padx=18, pady=14)
        header.pack(fill="x", pady=(0, 12))
        tk.Label(
            header,
            text="Bio-Impedance Calculator",
            bg=NAVY,
            fg="#ffffff",
            font=("Segoe UI", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="BMH05108  ·  both hands, both legs, or hands and legs",
            bg=NAVY,
            fg="#99d6e4",
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 0))

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(1, weight=1)

        left, left_card = self._card(body, ACCENT)
        left.grid(row=0, column=0, sticky="new", padx=(0, 8))
        self._build_form(left_card)

        right, right_card = self._card(body, TEAL)
        right.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(8, 0))
        self._build_connection_panel(right_card)

        log_wrap, log_card = self._card(body, NAVY)
        log_wrap.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(12, 0))
        self._build_results(log_card)

    def _labeled_entry(self, parent: tk.Widget, label: str, variable: tk.StringVar, row: int) -> None:
        ttk.Label(parent, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", pady=(8, 2))
        ttk.Entry(parent, textvariable=variable).grid(row=row + 1, column=0, sticky="ew")

    def _build_form(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=1)
        ttk.Label(parent, text="Subject", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(parent, text="Reset", style="Small.TButton", command=self.reset_session).grid(
            row=0, column=1, sticky="e", padx=(0, 8)
        )

        def place(label: str, widget: tk.Widget, row: int, column: int) -> None:
            ttk.Label(parent, text=label, style="Card.TLabel").grid(
                row=row, column=column, sticky="w", pady=(6, 2), padx=(0, 8)
            )
            widget.grid(row=row + 1, column=column, sticky="ew", padx=(0, 8))

        place("Name", ttk.Entry(parent, textvariable=self.name), 1, 0)
        place(
            "Sex",
            ttk.Combobox(parent, textvariable=self.sex, values=("Male", "Female"), state="readonly"),
            1,
            1,
        )
        place("Age", ttk.Entry(parent, textvariable=self.age), 3, 0)
        place("Weight (kg)", ttk.Entry(parent, textvariable=self.weight), 3, 1)
        place("Height (cm)", ttk.Entry(parent, textvariable=self.height), 5, 0)
        place(
            "Duration (minutes)",
            ttk.Combobox(parent, textvariable=self.duration_min, values=("1", "2", "5"), state="readonly"),
            5,
            1,
        )

        buttons = ttk.Frame(parent, style="Card.TFrame")
        buttons.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        self.start_btn = ttk.Button(buttons, text="Start Measurement", style="Accent.TButton", command=self.start_measurement)
        self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.stop_btn = ttk.Button(buttons, text="Stop", command=self.stop_measurement, state="disabled")
        self.stop_btn.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        ttk.Button(buttons, text="Export Excel", style="Excel.TButton", command=self.export_excel).grid(
            row=1, column=0, sticky="ew", padx=(0, 6), pady=(8, 0)
        )
        ttk.Button(buttons, text="Export PDF", style="Pdf.TButton", command=self.export_pdf).grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=(8, 0)
        )

    def _build_connection_panel(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        ttk.Label(parent, text="Device", style="Section.TLabel").grid(row=0, column=0, sticky="w")

        port_row = ttk.Frame(parent, style="Card.TFrame")
        port_row.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        port_row.columnconfigure(0, weight=1)
        self.port_box = ttk.Combobox(port_row, textvariable=self.port, state="readonly")
        self.port_box.grid(row=0, column=0, sticky="ew")
        ttk.Button(port_row, text="Refresh", command=self.refresh_ports).grid(row=0, column=1, padx=6)
        self.connect_btn = ttk.Button(port_row, text="Connect", command=self.toggle_connect)
        self.connect_btn.grid(row=0, column=2)

        ttk.Label(parent, text="Connection mode", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(14, 4))
        modes = ttk.Frame(parent, style="Card.TFrame")
        modes.grid(row=3, column=0, sticky="ew")
        for i, mode in enumerate(MeasurementMode):
            ttk.Radiobutton(
                modes,
                text=mode.label,
                value=mode.value,
                variable=self.mode,
                command=self._refresh_electrode_hint,
            ).grid(row=0, column=i, padx=(0, 12), sticky="w")

        ttk.Label(parent, text="Electrode contact", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=(12, 4))
        self.contact_canvas = tk.Canvas(parent, width=170, height=208, bg=CARD, highlightthickness=0)
        self.contact_canvas.grid(row=5, column=0, sticky="n")
        self._draw_body()

        self.hint = ttk.Label(parent, text="", style="Muted.TLabel", wraplength=360)
        self.hint.grid(row=6, column=0, sticky="w", pady=(4, 0))
        ttk.Label(parent, textvariable=self.status_text, style="Muted.TLabel", wraplength=360).grid(
            row=7, column=0, sticky="w", pady=(4, 0)
        )
        ttk.Progressbar(parent, variable=self.progress, maximum=100, style="orange.Horizontal.TProgressbar").grid(
            row=8, column=0, sticky="ew", pady=(8, 0)
        )

        parent.rowconfigure(9, weight=1)
        exercise = tk.Frame(parent, bg=TILE_AMBER, padx=8, pady=6)
        exercise.grid(row=9, column=0, sticky="nsew", pady=(8, 0))
        tk.Label(
            exercise,
            text="Exercise calories  ·  kcal / 30 min",
            bg=TILE_AMBER,
            fg=ACCENT_DARK,
            font=("Segoe UI Semibold", 10),
        ).pack(anchor="w", pady=(0, 2))
        self.exercise_vars: dict[str, tk.StringVar] = {}
        for key, label in (
            ("walk", "Walk"),
            ("golf", "Golf"),
            ("croquet", "Croquet"),
            ("tennis", "Tennis, cycling, basketball"),
            ("squash", "Squash, taekwondo"),
            ("hike", "Hike"),
            ("cardio", "Swim, jog"),
            ("badminton", "Badminton, table tennis"),
        ):
            row = tk.Frame(exercise, bg=TILE_AMBER)
            row.pack(fill="x")
            tk.Label(row, text=label, bg=TILE_AMBER, fg=TEXT, font=("Segoe UI", 9), anchor="w").pack(side="left")
            var = tk.StringVar(value="—")
            self.exercise_vars[key] = var
            tk.Label(
                row,
                textvariable=var,
                bg=TILE_AMBER,
                fg=NAVY,
                font=("Segoe UI Semibold", 9),
                anchor="e",
            ).pack(side="right")
        self._refresh_electrode_hint()

    def _draw_body(self) -> None:
        c = self.contact_canvas
        c.delete("all")
        source = Image.open(Path(__file__).with_name("human_body.jpg")).convert("RGBA")
        fitted = source.resize((150, 200), Image.Resampling.LANCZOS)
        self._body_photo = ImageTk.PhotoImage(fitted)
        c.create_image(85, 2, image=self._body_photo, anchor="n")
        # Marks sit on the palms and the tops of the feet of human_body.jpg.
        marks = {
            "Left Hand": c.create_oval(39, 101, 55, 111, fill="#d7dbe3", outline=""),
            "Right Hand": c.create_oval(115, 101, 131, 111, fill="#d7dbe3", outline=""),
            "Left Foot": c.create_oval(67, 186, 83, 196, fill="#d7dbe3", outline=""),
            "Right Foot": c.create_oval(87, 186, 103, 196, fill="#d7dbe3", outline=""),
        }
        c.create_text(16, 106, text="L", fill=MUTED, font=("Segoe UI", 8))
        c.create_text(154, 106, text="R", fill=MUTED, font=("Segoe UI", 8))
        self.pad_dots = {name: (c, item) for name, item in marks.items()}
        self._paint_electrodes()

    def _paint_electrodes(self) -> None:
        mode = MeasurementMode(self.mode.get())
        relevant = {
            MeasurementMode.TWO_ARMS: {"Left Hand", "Right Hand"},
            MeasurementMode.TWO_LEGS: {"Left Foot", "Right Foot"},
            MeasurementMode.HANDS_AND_LEGS: {"Left Hand", "Right Hand", "Left Foot", "Right Foot"},
        }[mode]
        connected = {
            "Left Hand": self.electrodes.left_hand,
            "Right Hand": self.electrodes.right_hand,
            "Left Foot": self.electrodes.left_foot,
            "Right Foot": self.electrodes.right_foot,
        }
        for name, (canvas, dot) in self.pad_dots.items():
            if name not in relevant:
                canvas.itemconfigure(dot, fill="#eceff3", outline="#c5cad3")
            elif connected[name]:
                canvas.itemconfigure(dot, fill=OK, outline=OK)
            else:
                canvas.itemconfigure(dot, fill=BAD, outline=BAD)

    def _refresh_electrode_hint(self) -> None:
        mode = MeasurementMode(self.mode.get())
        missing = self.electrodes.missing_for(mode) if self.connected else list(
            {
                MeasurementMode.TWO_ARMS: ("Left Hand", "Right Hand"),
                MeasurementMode.TWO_LEGS: ("Left Foot", "Right Foot"),
                MeasurementMode.HANDS_AND_LEGS: ("Left Hand", "Right Hand", "Left Foot", "Right Foot"),
            }[mode]
        )
        if not self.connected:
            self.hint.configure(text=f"{mode.label}: connect the device, then place the required electrodes.")
        elif missing:
            self.hint.configure(text=f"{mode.label} needs contact on: {', '.join(missing)}.")
        else:
            self.hint.configure(text=f"{mode.label}: all required electrodes are in contact.")
        self._paint_electrodes()

    def _build_results(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        header = ttk.Frame(parent, style="Card.TFrame")
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(header, text="Live results", style="Section.TLabel").pack(side="left")
        self.live_caption = tk.StringVar(value="Press Start Measurement…")
        ttk.Label(header, textvariable=self.live_caption, style="Muted.TLabel").pack(side="left", padx=(12, 0))

        scroller = tk.Frame(parent, bg=CARD)
        scroller.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(8, 6))
        scroller.rowconfigure(0, weight=1)
        scroller.columnconfigure(0, weight=1)
        canvas = tk.Canvas(scroller, bg=CARD, highlightthickness=0, height=360)
        metrics_scroll = ttk.Scrollbar(scroller, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=metrics_scroll.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        metrics_scroll.grid(row=0, column=1, sticky="ns")
        metrics = tk.Frame(canvas, bg=CARD)
        metrics_window = canvas.create_window((0, 0), window=metrics, anchor="nw")

        def sync_metrics(_event: tk.Event | None = None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def fit_metrics(event: tk.Event) -> None:
            canvas.itemconfigure(metrics_window, width=event.width)

        def scroll_metrics(event: tk.Event) -> None:
            widget = canvas.winfo_containing(event.x_root, event.y_root)
            while widget is not None and widget is not scroller:
                widget = widget.master
            if widget is scroller:
                canvas.yview_scroll(int(-event.delta / 120), "units")

        metrics.bind("<Configure>", sync_metrics)
        canvas.bind("<Configure>", fit_metrics)
        canvas.bind_all("<MouseWheel>", scroll_metrics)

        for col in range(2):
            metrics.columnconfigure(col, weight=1, uniform="metric")
        self.metric_vars: dict[str, tk.StringVar] = {}
        fields = (
            ("weight", "Weight", TILE_BLUE),
            ("bmi", "BMI", TILE_BLUE),
            ("fat_pct", "Body fat percentage", TILE_AMBER),
            ("fat_mass", "Body fat mass", TILE_AMBER),
            ("muscle", "Muscle mass", TILE_GREEN),
            ("muscle_rate", "Muscle rate", TILE_GREEN),
            ("skeletal", "Skeletal muscle mass", TILE_GREEN),
            ("bone", "Bone mass", TILE_GREEN),
            ("lbm", "Lean body mass", TILE_GREEN),
            ("water", "Body water percentage", TILE_CYAN),
            ("protein", "Protein percentage", TILE_CYAN),
            ("vfl", "Visceral fat level", TILE_AMBER),
            ("subfat_mass", "Subcutaneous fat mass", TILE_AMBER),
            ("subfat_pct", "Subcutaneous fat rate", TILE_AMBER),
            ("bmr", "Basal metabolic rate", TILE_VIOLET),
            ("phys_age", "Physical age", TILE_VIOLET),
            ("score", "Body score", TILE_VIOLET),
            ("body_type", "Body type", TILE_VIOLET),
            ("ideal", "Ideal weight", TILE_BLUE),
        )
        for index, (key, label, tint) in enumerate(fields):
            row, col = divmod(index, 2)
            tile = tk.Frame(metrics, bg=tint, padx=8, pady=1)
            tile.grid(row=row, column=col, sticky="nsew", padx=3, pady=1)
            tile.columnconfigure(0, weight=1)
            tk.Label(
                tile,
                text=label,
                bg=tint,
                fg=MUTED,
                font=("Segoe UI", 9),
                anchor="w",
            ).grid(row=0, column=0, sticky="w")
            var = tk.StringVar(value="—")
            self.metric_vars[key] = var
            tk.Label(
                tile,
                textvariable=var,
                bg=tint,
                fg=NAVY,
                font=("Segoe UI Semibold", 9),
                anchor="e",
            ).grid(row=0, column=1, sticky="e", padx=(8, 0))

        columns = (
            "time", "mode", "weight", "bmi", "fat_pct", "fat_mass", "muscle", "muscle_rate",
            "skeletal", "bone", "lbm", "water", "protein", "vfl", "subfat_mass", "subfat_pct",
            "bmr", "phys_age", "score", "body_type", "ideal",
        )
        table_wrap = tk.Frame(parent, bg=CARD, height=64)
        table_wrap.grid(row=2, column=0, columnspan=2, sticky="ew")
        table_wrap.grid_propagate(False)
        table_wrap.columnconfigure(0, weight=1)
        table_wrap.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(table_wrap, columns=columns, show="headings", height=4, style="Results.Treeview")
        headings = {
            "time": "Time",
            "mode": "Mode",
            "weight": "Weight",
            "bmi": "BMI",
            "fat_pct": "Fat %",
            "fat_mass": "Fat mass",
            "muscle": "Muscle",
            "muscle_rate": "Muscle %",
            "skeletal": "Skeletal",
            "bone": "Bone",
            "lbm": "Lean",
            "water": "Water %",
            "protein": "Protein %",
            "vfl": "VFL",
            "subfat_mass": "Subfat",
            "subfat_pct": "Subfat %",
            "bmr": "BMR",
            "phys_age": "Phys. age",
            "score": "Score",
            "body_type": "Body type",
            "ideal": "Ideal wt",
        }
        widths = {
            "time": 80, "mode": 100, "weight": 70, "bmi": 60, "fat_pct": 70, "fat_mass": 80,
            "muscle": 70, "muscle_rate": 80, "skeletal": 80, "bone": 60, "lbm": 70,
            "water": 70, "protein": 80, "vfl": 50, "subfat_mass": 70, "subfat_pct": 80,
            "bmr": 60, "phys_age": 80, "score": 60, "body_type": 120, "ideal": 70,
        }
        for key, title in headings.items():
            self.table.heading(key, text=title)
            self.table.column(key, width=widths[key], anchor="center", stretch=False)
        yscroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.table.yview)
        xscroll = ttk.Scrollbar(parent, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.table.tag_configure("odd", background="#f4f8fb")
        self.table.tag_configure("even", background="#ffffff")
        self.table.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=3, column=0, columnspan=2, sticky="ew")

    def refresh_ports(self) -> None:
        ports = list_serial_ports()
        self.port_box["values"] = ports
        if ports and self.port.get() not in ports:
            self.port.set(ports[0])
        if not ports:
            self.port.set("")

    def toggle_connect(self) -> None:
        if self.connected:
            self._disconnect()
            return
        port_name = self.port.get().strip()
        if not port_name:
            messagebox.showerror("No port", "Select a COM port first.")
            return
        try:
            self.device = BMH_BI(port=port_name, baudrate=38400, timeout=0.2)
            self.device.begin(38400)
        except serial.SerialException as exc:
            self.device = None
            messagebox.showerror("Serial error", explain_serial_error(port_name, exc))
            return
        self.connected = True
        self.connect_btn.configure(text="Disconnect")
        self.status_text.set(f"Connected on {port_name} at 38400 baud.")
        self._refresh_electrode_hint()

    def _disconnect(self) -> None:
        self.stop_measurement()
        if self.device is not None:
            self.device.close()
            self.device = None
        self.connected = False
        self.electrodes = ElectrodeStatus.from_byte(0xFF)
        self.connect_btn.configure(text="Connect")
        self.status_text.set("Disconnected.")
        self._refresh_electrode_hint()

    def _gender(self) -> int:
        return GENDER_MALE if self.sex.get() == "Male" else GENDER_FEMALE

    def _user_params(self) -> Optional[tuple[float, float, int, int]]:
        try:
            age = int(float(self.age.get()))
            weight = float(self.weight.get())
            height = float(self.height.get())
        except ValueError:
            messagebox.showerror("Missing data", "Enter numeric age, weight (kg), and height (cm).")
            return None
        if not (6 <= age <= 99 and 10 <= weight <= 200 and 90 <= height <= 220):
            messagebox.showerror("Out of range", "Age 6–99, weight 10–200 kg, height 90–220 cm.")
            return None
        return height, weight, self._gender(), age

    def _report_filename(self, extension: str) -> str:
        cleaned = "".join(ch if ch.isalnum() or ch in (" ", "-", "_") else " " for ch in self.name.get())
        subject = "-".join(cleaned.split())
        if not subject:
            subject = "Subject"
        return f"{subject}-Bio-Impedance-Report.{extension}"

    def reset_session(self) -> None:
        self.suppress_report = True
        self.stop_measurement()
        self.measuring = False
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.name.set("")
        self.sex.set("Male")
        self.age.set("")
        self.weight.set("")
        self.height.set("")
        self.duration_min.set("5")
        self.measurements.clear()
        self.latest = None
        for row in self.table.get_children():
            self.table.delete(row)
        self._clear_live("Press Start Measurement…")
        self.progress.set(0)
        self.status_text.set("Cleared. Enter a new subject, then start a measurement.")

    def start_measurement(self) -> None:
        if not self.connected or self.device is None:
            messagebox.showerror("Not connected", "Connect the device before starting a measurement.")
            return
        params = self._user_params()
        if params is None:
            return
        if self.measuring:
            return

        mode = MeasurementMode(self.mode.get())
        if not self.electrodes.ready_for(mode):
            missing = self.electrodes.missing_for(mode)
            if not messagebox.askyesno(
                "Electrodes not ready",
                f"{mode.label} still needs: {', '.join(missing) or 'contact'}.\nStart anyway?",
            ):
                return

        self.measurements.clear()
        for row in self.table.get_children():
            self.table.delete(row)
        self._clear_live("Measuring… the latest reading appears here.")
        self.progress.set(0)
        self.measuring = True
        self.stop_event.clear()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")

        height, weight, gender, age = params
        minutes = int(self.duration_min.get() or "5")
        thread = threading.Thread(
            target=self._measure_worker,
            args=(mode, height, weight, gender, age, minutes * 60),
            daemon=True,
        )
        thread.start()

    def stop_measurement(self) -> None:
        self.stop_event.set()

    def _measure_worker(
        self,
        mode: MeasurementMode,
        height: float,
        weight: float,
        gender: int,
        age: int,
        duration_s: int,
    ) -> None:
        assert self.device is not None
        start = time.monotonic()
        last_ui = 0.0
        try:
            while not self.stop_event.is_set():
                elapsed = time.monotonic() - start
                if elapsed >= duration_s:
                    break
                result = self.device.measure(mode, height, weight, gender, age)
                now = time.monotonic()
                payload = {
                    "progress": min(100.0, elapsed / duration_s * 100.0),
                    "result": result,
                    "show_row": result is not None and (now - last_ui) >= 5.0,
                }
                if payload["show_row"]:
                    last_ui = now
                self.ui_queue.put(("sample", payload))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))
        finally:
            try:
                self.device.cmd_stop()
            except Exception:
                pass
            self.ui_queue.put(("done", None))

    def _metric_text(self, result: MeasurementResult) -> dict[str, str]:
        body_type = result.body_type_label() or "—"
        return {
            "weight": f"{result.weightKg:.1f} kg",
            "bmi": f"{result.BMI:.1f}",
            "fat_pct": f"{result.fatPct:.1f} %",
            "fat_mass": f"{result.fatMassKg:.1f} kg",
            "muscle": f"{result.muscleMassKg:.1f} kg",
            "muscle_rate": f"{result.muscleRatePct:.1f} %",
            "skeletal": f"{result.skeletalMuscleKg:.1f} kg",
            "bone": f"{result.boneMassKg:.1f} kg",
            "lbm": f"{result.lbmKg:.1f} kg",
            "water": f"{result.waterPct:.1f} %",
            "protein": f"{result.proteinPct:.1f} %",
            "vfl": str(result.visceralFatLevel),
            "subfat_mass": f"{result.subcutaneousFatMassKg:.1f} kg",
            "subfat_pct": f"{result.subcutaneousFatPct:.1f} %",
            "bmr": f"{result.bmrKcal} kcal",
            "phys_age": str(result.bodyAge),
            "score": str(result.bodyScore),
            "body_type": body_type,
            "ideal": f"{result.idealWeightKg:.1f} kg",
            "exercise": f"{result.exercise_summary()} kcal/30 min",
        }

    def _clear_live(self, caption: str) -> None:
        self.live_caption.set(caption)
        for var in self.metric_vars.values():
            var.set("—")
        self._show_exercise(None)

    def _show_exercise(self, result: Optional[MeasurementResult]) -> None:
        calories = {
            "walk": None if result is None else result.kcal_walk,
            "golf": None if result is None else result.kcal_golf,
            "croquet": None if result is None else result.kcal_croquet,
            "tennis": None if result is None else result.kcal_tcb,
            "squash": None if result is None else result.kcal_sbtf,
            "hike": None if result is None else result.kcal_hike,
            "cardio": None if result is None else result.kcal_cardio,
            "badminton": None if result is None else result.kcal_bt,
        }
        for key, value in calories.items():
            self.exercise_vars[key].set("—" if value is None else str(value))

    def _show_live(self, result: MeasurementResult) -> None:
        stamp = datetime.fromtimestamp(result.timestamp).strftime("%H:%M:%S")
        self.live_caption.set(f"Latest at {stamp} · {result.mode.label}")
        values = self._metric_text(result)
        for key, var in self.metric_vars.items():
            var.set(values[key])
        self._show_exercise(result)

    def _append_row(self, result: MeasurementResult) -> None:
        values = self._metric_text(result)
        values["_ts"] = result.timestamp
        values["mode"] = result.mode.label
        values["numbers"] = {
            "weight": round(result.weightKg, 1),
            "bmi": round(result.BMI, 1),
            "fat_pct": round(result.fatPct, 1),
            "fat_mass": round(result.fatMassKg, 1),
            "muscle": round(result.muscleMassKg, 1),
            "muscle_rate": round(result.muscleRatePct, 1),
            "skeletal": round(result.skeletalMuscleKg, 1),
            "bone": round(result.boneMassKg, 1),
            "lbm": round(result.lbmKg, 1),
            "water": round(result.waterPct, 1),
            "protein": round(result.proteinPct, 1),
            "vfl": result.visceralFatLevel,
            "subfat_mass": round(result.subcutaneousFatMassKg, 1),
            "subfat_pct": round(result.subcutaneousFatPct, 1),
            "bmr": result.bmrKcal,
            "phys_age": result.bodyAge,
            "score": result.bodyScore,
            "ideal": round(result.idealWeightKg, 1),
            "walk": result.kcal_walk,
            "golf": result.kcal_golf,
            "croquet": result.kcal_croquet,
            "tennis": result.kcal_tcb,
            "squash": result.kcal_sbtf,
            "hike": result.kcal_hike,
            "cardio": result.kcal_cardio,
            "badminton": result.kcal_bt,
        }
        self.measurements.append(values)
        self._show_live(result)
        stripe = "even" if len(self.measurements) % 2 == 0 else "odd"
        self.table.insert(
            "",
            "end",
            values=(
                datetime.fromtimestamp(result.timestamp).strftime("%H:%M:%S"),
                values["mode"],
                values["weight"],
                values["bmi"],
                values["fat_pct"],
                values["fat_mass"],
                values["muscle"],
                values["muscle_rate"],
                values["skeletal"],
                values["bone"],
                values["lbm"],
                values["water"],
                values["protein"],
                values["vfl"],
                values["subfat_mass"],
                values["subfat_pct"],
                values["bmr"],
                values["phys_age"],
                values["score"],
                values["body_type"],
                values["ideal"],
            ),
            tags=(stripe,),
        )
        self.table.yview_moveto(1.0)

    def _drain_queue(self) -> None:
        while True:
            try:
                kind, payload = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "sample":
                self.progress.set(payload["progress"])
                result = payload["result"]
                if result is not None:
                    self.latest = result
                    self._show_live(result)
                    if payload["show_row"]:
                        self._append_row(result)
            elif kind == "error":
                messagebox.showerror("Measurement error", payload)
            elif kind == "done":
                self.measuring = False
                self.start_btn.configure(state="normal")
                self.stop_btn.configure(state="disabled")
                self.progress.set(100)
                self.status_text.set("Measurement finished.")
                if self.suppress_report:
                    self.suppress_report = False
                elif self.measurements:
                    if messagebox.askyesno("Report", "Save this measurement as an Excel file?"):
                        self.export_excel()
        self.after(200, self._drain_queue)

    def _poll_electrodes(self) -> None:
        if self.connected and self.device is not None and not self.measuring:
            try:
                status = self.device.query_electrode_status()
                if status is not None:
                    self.electrodes = status
                    self._refresh_electrode_hint()
            except Exception:
                pass
        self.after(700, self._poll_electrodes)

    def export_excel(self) -> None:
        if not self.measurements:
            messagebox.showinfo("No data", "Run a measurement before exporting a spreadsheet.")
            return
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("Missing package", "Install spreadsheet support with:\npip install openpyxl")
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel workbook", "*.xlsx")],
            initialfile=self._report_filename("xlsx"),
        )
        if not path:
            return

        navy = "0F3D4C"
        teal = "0E7490"
        amber = "FFF3E6"
        blue = "E7F3FB"
        white = "FFFFFF"
        thin = Border(
            left=Side(style="thin", color="D5E0EA"),
            right=Side(style="thin", color="D5E0EA"),
            top=Side(style="thin", color="D5E0EA"),
            bottom=Side(style="thin", color="D5E0EA"),
        )
        header_fill = PatternFill("solid", fgColor=teal)
        header_font = Font(name="Calibri", bold=True, color=white, size=11)
        title_font = Font(name="Calibri", bold=True, color=white, size=18)
        label_font = Font(name="Calibri", bold=True, color=navy, size=11)
        wrap = Alignment(vertical="center", wrap_text=True)

        columns = (
            ("Time", "time", 12),
            ("Mode", "mode", 16),
            ("Weight (kg)", "weight", 14),
            ("BMI", "bmi", 10),
            ("Body fat %", "fat_pct", 12),
            ("Body fat mass (kg)", "fat_mass", 18),
            ("Muscle mass (kg)", "muscle", 16),
            ("Muscle rate %", "muscle_rate", 14),
            ("Skeletal muscle (kg)", "skeletal", 20),
            ("Bone mass (kg)", "bone", 14),
            ("Lean body mass (kg)", "lbm", 18),
            ("Body water %", "water", 14),
            ("Protein %", "protein", 12),
            ("Visceral fat", "vfl", 14),
            ("Subcutaneous fat (kg)", "subfat_mass", 20),
            ("Subcutaneous fat %", "subfat_pct", 18),
            ("BMR (kcal)", "bmr", 12),
            ("Physical age", "phys_age", 14),
            ("Body score", "score", 12),
            ("Body type", "body_type", 18),
            ("Ideal weight (kg)", "ideal", 16),
            ("Walk", "walk", 10),
            ("Golf", "golf", 10),
            ("Croquet", "croquet", 12),
            ("Tennis / cycle / basketball", "tennis", 26),
            ("Squash / taekwondo", "squash", 18),
            ("Hike", "hike", 10),
            ("Swim / jog", "cardio", 12),
            ("Badminton", "badminton", 12),
        )

        book = Workbook()
        summary = book.active
        summary.title = "Summary"
        summary.merge_cells("A1:B1")
        summary["A1"] = "Bio-Impedance Report"
        summary["A1"].font = title_font
        summary["A1"].fill = PatternFill("solid", fgColor=navy)
        summary["B1"].fill = PatternFill("solid", fgColor=navy)
        summary.row_dimensions[1].height = 28
        subject = (
            ("Name", self.name.get()),
            ("Sex", self.sex.get()),
            ("Age", self.age.get()),
            ("Weight (kg)", self.weight.get()),
            ("Height (cm)", self.height.get()),
            ("Mode", MeasurementMode(self.mode.get()).label),
        )
        for row, (label, value) in enumerate(subject, start=3):
            summary.cell(row, 1, label).font = label_font
            summary.cell(row, 1).fill = PatternFill("solid", fgColor=blue)
            summary.cell(row, 2, value)
            summary.cell(row, 1).border = thin
            summary.cell(row, 2).border = thin
        latest = self.measurements[-1]
        numbers = latest.get("numbers", {})
        summary.cell(10, 1, "Latest reading").font = Font(name="Calibri", bold=True, color=white, size=13)
        summary.cell(10, 1).fill = PatternFill("solid", fgColor=teal)
        summary.cell(10, 2).fill = PatternFill("solid", fgColor=teal)
        metric_rows = [item for item in columns if item[1] not in {"time", "mode"}]
        for offset, (label, key, _width) in enumerate(metric_rows):
            row = 11 + offset
            value = numbers.get(key, latest.get(key, ""))
            summary.cell(row, 1, label).font = label_font
            summary.cell(row, 1).fill = PatternFill("solid", fgColor=amber if offset % 2 else blue)
            cell = summary.cell(row, 2, value)
            if isinstance(value, float):
                cell.number_format = "0.0"
            summary.cell(row, 1).border = thin
            cell.border = thin
        summary.column_dimensions["A"].width = 32
        summary.column_dimensions["B"].width = 28

        log = book.create_sheet("Measurements")
        log.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(columns))
        log["A1"] = "Measurement log"
        log["A1"].font = title_font
        log["A1"].fill = PatternFill("solid", fgColor=navy)
        log.row_dimensions[1].height = 26
        for col, (label, _key, width) in enumerate(columns, start=1):
            cell = log.cell(2, col, label)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = wrap
            cell.border = thin
            log.column_dimensions[get_column_letter(col)].width = width
        log.row_dimensions[2].height = 30
        log.auto_filter.ref = f"A2:{get_column_letter(len(columns))}2"
        log.freeze_panes = "A3"
        for index, item in enumerate(self.measurements):
            numbers = item.get("numbers", {})
            stamp = datetime.fromtimestamp(item["_ts"]).strftime("%H:%M:%S") if item.get("_ts") else ""
            row_values = {"time": stamp, "mode": item.get("mode", ""), "body_type": item.get("body_type", "")}
            row_values.update(numbers)
            fill = PatternFill("solid", fgColor="F4F8FB" if index % 2 else white)
            for col, (_label, key, _width) in enumerate(columns, start=1):
                value = row_values.get(key, "")
                cell = log.cell(index + 3, col, value)
                cell.fill = fill
                cell.border = thin
                cell.alignment = Alignment(vertical="center")
                if isinstance(value, float):
                    cell.number_format = "0.0"
        log.auto_filter.ref = f"A2:{get_column_letter(len(columns))}{len(self.measurements) + 2}"

        book.save(path)
        messagebox.showinfo("Saved", f"Excel file written to:\n{Path(path)}")

    def export_pdf(self) -> None:
        if not self.measurements:
            messagebox.showinfo("No data", "Run a measurement before exporting a report.")
            return
        try:
            from fpdf import FPDF
            from fpdf.enums import XPos, YPos
        except ImportError:
            messagebox.showerror("Missing package", "Install report support with:\npip install fpdf2")
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            initialfile=self._report_filename("pdf"),
        )
        if not path:
            return

        def write_line(pdf: FPDF, height: float, text: str, *, size: int = 11, bold: bool = False, align: str = "L") -> None:
            pdf.set_font("Helvetica", "B" if bold else "", size)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                0,
                height,
                text,
                align=align,
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )

        pdf = FPDF()
        pdf.add_page()
        pdf.set_fill_color(15, 61, 76)
        pdf.rect(0, 0, pdf.w, 24, "F")
        pdf.set_text_color(255, 255, 255)
        pdf.set_y(7)
        write_line(pdf, 10, "Bio-Impedance Report", size=16, bold=True, align="C")
        pdf.set_text_color(30, 41, 59)
        pdf.set_y(30)
        write_line(pdf, 7, f"Name: {self.name.get()}")
        write_line(pdf, 7, f"Sex: {self.sex.get()}")
        write_line(pdf, 7, f"Age: {self.age.get()}")
        write_line(pdf, 7, f"Weight: {self.weight.get()} kg")
        write_line(pdf, 7, f"Height: {self.height.get()} cm")
        write_line(pdf, 7, f"Mode: {MeasurementMode(self.mode.get()).label}")
        pdf.ln(3)
        pdf.set_text_color(14, 116, 144)
        write_line(pdf, 8, "Measurement Log", size=12, bold=True)
        pdf.set_text_color(30, 41, 59)
        for item in self.measurements:
            stamp = datetime.fromtimestamp(item["_ts"]).strftime("%H:%M:%S") if item.get("_ts") else ""
            reading = (
                f"{stamp}  {item.get('mode', '')}   "
                f"Weight {item.get('weight', '')}   BMI {item.get('bmi', '')}   "
                f"Fat {item.get('fat_pct', '')}   Fat mass {item.get('fat_mass', '')}   "
                f"Muscle {item.get('muscle', '')}   Muscle rate {item.get('muscle_rate', '')}   "
                f"Skeletal {item.get('skeletal', '')}   Bone {item.get('bone', '')}   Lean {item.get('lbm', '')}"
            )
            composition = (
                f"Water {item.get('water', '')}   Protein {item.get('protein', '')}   "
                f"VFL {item.get('vfl', '')}   Subfat {item.get('subfat_mass', '')}   "
                f"Subfat rate {item.get('subfat_pct', '')}   BMR {item.get('bmr', '')}   "
                f"Physical age {item.get('phys_age', '')}   Score {item.get('score', '')}   "
                f"Type {item.get('body_type', '')}   Ideal {item.get('ideal', '')}"
            )
            exercise = item.get("exercise", "").replace("·", "|")
            if pdf.get_y() > 250:
                pdf.add_page()
            write_line(pdf, 5, reading, size=9)
            write_line(pdf, 5, composition, size=9)
            write_line(pdf, 5, f"Exercise (kcal/30 min): {exercise}", size=9)
            pdf.ln(2)
        pdf.output(path)
        messagebox.showinfo("Saved", f"Report written to:\n{Path(path)}")

    def _on_close(self) -> None:
        self.stop_event.set()
        if self.device is not None:
            self.device.close()
        self.destroy()


if __name__ == "__main__":
    BioImpedanceApp().mainloop()
