from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import re
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from xml.dom import minidom

from ..comparison import ComparisonReport, Fa3Comparator
from ..db_enricher import OracleCustomerPreview, OracleInvoiceEnricher
from ..enrichment_common import apply_mapping_to_invoice
from ..models import InvoiceData, Party
from ..parser_source import SourceInvoiceParser
from ..runtime_paths import get_app_base_dir
from ..service import TranslationBatchItem, TranslationBatchResult, TranslationResult, TranslationService


class MainWindow:
    EDITABLE_FIELDS = [
        ("buyer_name", "Nazwa nabywcy"),
        ("buyer_nip", "NIP nabywcy"),
        ("buyer_street_prefix", "Typ ulicy nabywcy"),
        ("buyer_street_name", "Ulica nabywcy"),
        ("buyer_building_number", "Numer budynku nabywcy"),
        ("buyer_postal_code", "Kod pocztowy nabywcy"),
        ("buyer_city", "Miejscowosc nabywcy"),
        ("buyer_jst_code", "Kod JST"),
        ("buyer_gv_code", "Kod GV"),
        ("recipient_name", "Nazwa podmiotu 3"),
        ("recipient_nip", "NIP podmiotu 3"),
        ("recipient_internal_id", "ID wewnetrzne podmiotu 3"),
        ("recipient_street_prefix", "Typ ulicy podmiotu 3"),
        ("recipient_street_name", "Ulica podmiotu 3"),
        ("recipient_building_number", "Numer budynku podmiotu 3"),
        ("recipient_postal_code", "Kod pocztowy podmiotu 3"),
        ("recipient_city", "Miejscowosc podmiotu 3"),
        ("recipient_role_code", "Rola podmiotu 3"),
        ("issue_city", "Miejsce wystawienia"),
        ("bank_account", "Rachunek bankowy"),
    ]

    READONLY_FIELDS = [
        ("customer_number", "Numer klienta"),
        ("invoice_number", "Numer faktury"),
        ("issue_date", "Data wystawienia"),
        ("period_from", "Okres od"),
        ("period_to", "Okres do"),
        ("currency_code", "Waluta"),
        ("net_total", "Netto"),
        ("vat_total", "VAT"),
        ("gross_total", "Brutto"),
        ("payment_method", "Forma platnosci"),
    ]

    def __init__(self) -> None:
        self.base_dir = get_app_base_dir()
        self.oracle_dir = self.base_dir / "oracle"
        self.oracle_config_file = self._resolve_oracle_config_file()
        self.customer_registry_file = self.base_dir / "oracle_customer_numbers.json"
        self.output_dir = self.base_dir / "output"
        self.service = TranslationService(
            oracle_enrichment_config_file=self.oracle_config_file if self.oracle_config_file.exists() else None,
        )
        self.oracle_enricher = OracleInvoiceEnricher(self.oracle_config_file if self.oracle_config_file.exists() else None)
        self.comparator = Fa3Comparator()
        self.source_parser = SourceInvoiceParser()
        self.batch_results: dict[str, TranslationBatchResult] = {}
        self.work_items: dict[str, TranslationBatchItem] = {}
        self.record_rows: list[dict[str, str]] = []
        self.preview_rows: dict[str, dict[str, str]] = {}
        self.result: TranslationResult | None = None
        self.source_invoice: InvoiceData | None = None
        self.preview_base_invoice: InvoiceData | None = None
        self.comparison_report: ComparisonReport | None = None
        self.form_validation_active = False
        self.selected_record_id: str | None = None
        self.selected_customer_number: str | None = None
        self.validation_window: tk.Toplevel | None = None
        self.validation_text: tk.Text | None = None
        self.comparison_window: tk.Toplevel | None = None
        self.comparison_window_text: tk.Text | None = None
        self.xml_window: tk.Toplevel | None = None
        self.xml_window_text: tk.Text | None = None
        self.tools_window: tk.Toplevel | None = None
        self.busy_overlay: tk.Toplevel | None = None
        self.busy_overlay_label: ttk.Label | None = None
        self.busy_overlay_progress: ttk.Progressbar | None = None

        self.root = tk.Tk()
        self.root.title("KSeF Translator")
        self.root.geometry("1760x930")
        self._maximize_root()
        self.root.report_callback_exception = self._handle_tk_exception

        self.selected_file_var = tk.StringVar()
        self.source_file_name_var = tk.StringVar(value="(brak pliku)")
        self.reference_file_var = tk.StringVar()
        self.oracle_status_var = tk.StringVar()
        self.customer_number_var = tk.StringVar()
        self.correspondence_hint_var = tk.StringVar()
        self.busy_message_var = tk.StringVar(value="Trwa operacja...")

        self.edit_vars: dict[str, tk.StringVar] = {}
        self.readonly_vars: dict[str, tk.StringVar] = {}
        self.edit_entries: dict[str, tk.Entry] = {}
        self.correspondence_text: tk.Text | None = None
        self.phone_numbers_text: tk.Text | None = None
        self.invoice_lines_tree: ttk.Treeview | None = None

        self._build_layout()
        self._build_busy_overlay()
        self._refresh_enrichment_status()
        self._refresh_customer_table()
        self._populate_form(None, enable_validation=False)

    def _resolve_oracle_config_file(self) -> Path:
        preferred = self.oracle_dir / "oracle_enrichment.ini"
        legacy = self.base_dir / "oracle_enrichment.ini"
        if preferred.exists():
            return preferred
        return legacy

    def _maximize_root(self) -> None:
        try:
            self.root.state("zoomed")
        except Exception:
            try:
                self.root.attributes("-zoomed", True)
            except Exception:
                pass

    def _build_layout(self) -> None:
        status_bar = ttk.Frame(self.root, padding=(12, 12, 12, 8))
        status_bar.pack(fill=tk.X)
        self.load_button = tk.Button(
            status_bar,
            text="WCZYTAJ XML",
            command=self.choose_file,
            bg="#d4a017",
            fg="white",
            activebackground="#b58914",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=7,
            relief=tk.RAISED,
            bd=2,
        )
        self.load_button.pack(side=tk.LEFT, padx=(0, 10))
        self.generate_button = tk.Button(
            status_bar,
            text="GENERUJ XML KSeF",
            command=self.translate_file,
            bg="#2e8b57",
            fg="white",
            activebackground="#256f46",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=7,
            relief=tk.RAISED,
            bd=2,
        )
        self.generate_button.pack(side=tk.LEFT, padx=(0, 10))
        self.generate_batch_button = tk.Button(
            status_bar,
            text="GENERUJ XML ZBIORCZY",
            command=self.save_source_batch_xml,
            bg="#1f6aa5",
            fg="white",
            activebackground="#18527f",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=7,
            relief=tk.RAISED,
            bd=2,
        )
        self.generate_batch_button.pack(side=tk.LEFT, padx=(0, 10))
        self.clear_button = tk.Button(
            status_bar,
            text="WYCZYŚĆ",
            command=self.clear_form,
            bg="#b22222",
            fg="white",
            activebackground="#8f1b1b",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=7,
            relief=tk.RAISED,
            bd=2,
        )
        self.clear_button.pack(side=tk.LEFT)
        ttk.Button(status_bar, text="Walidacja", command=self.open_validation_window).pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Button(status_bar, text="Narzedzia", command=self.open_tools_window).pack(side=tk.RIGHT)

        body = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))

        left = ttk.Labelframe(body, text="Faktury", padding=12)
        center = ttk.Frame(body)
        right = ttk.Frame(body)
        body.add(left, weight=2)
        body.add(center, weight=12)
        body.add(right, weight=0)

        self._build_customer_panel(left)
        self._build_center_panel(center)
        self._build_right_panel(right)

        footer = ttk.Frame(self.root, padding=(12, 0, 12, 10))
        footer.pack(fill=tk.X)
        ttk.Label(footer, textvariable=self.oracle_status_var).pack(side=tk.RIGHT)

    def _build_busy_overlay(self) -> None:
        overlay = tk.Toplevel(self.root)
        overlay.withdraw()
        overlay.transient(self.root)
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        frame = ttk.Frame(overlay, padding=20, relief=tk.SOLID, borderwidth=1)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text="Program pracuje", font=("Segoe UI", 11, "bold")).pack(anchor="center")
        self.busy_overlay_label = ttk.Label(frame, textvariable=self.busy_message_var, padding=(0, 10, 0, 8))
        self.busy_overlay_label.pack(anchor="center")
        self.busy_overlay_progress = ttk.Progressbar(frame, mode="indeterminate", length=260)
        self.busy_overlay_progress.pack(anchor="center")
        self.busy_overlay = overlay

    def _build_customer_panel(self, parent: ttk.Labelframe) -> None:
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill=tk.X)

        ttk.Label(toolbar, text="Numer klienta:").grid(row=0, column=0, sticky="w")
        ttk.Entry(toolbar, textvariable=self.customer_number_var, width=18).grid(row=0, column=1, padx=(8, 0), sticky="ew")
        toolbar.columnconfigure(1, weight=1)

        actions = ttk.Frame(toolbar)
        actions.grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Button(actions, text="Podglad Oracle", command=self.add_customer).pack(side=tk.LEFT)
        ttk.Button(actions, text="Usun pozycje", command=self.remove_selected_customer).pack(side=tk.LEFT, padx=(8, 0))

        columns = ("customer_number", "invoice_number", "buyer_name", "recipient_name", "status")
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        self.customer_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=18)
        self.customer_tree.heading("customer_number", text="Nr klienta")
        self.customer_tree.heading("invoice_number", text="Nr faktury")
        self.customer_tree.heading("buyer_name", text="Nabywca")
        self.customer_tree.heading("recipient_name", text="Podmiot 3")
        self.customer_tree.heading("status", text="Status")
        self.customer_tree.column("customer_number", width=110, anchor=tk.W)
        self.customer_tree.column("invoice_number", width=140, anchor=tk.W)
        self.customer_tree.column("buyer_name", width=220, anchor=tk.W)
        self.customer_tree.column("recipient_name", width=220, anchor=tk.W)
        self.customer_tree.column("status", width=110, anchor=tk.W)
        tree_scroll_y = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.customer_tree.yview)
        tree_scroll_x = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.customer_tree.xview)
        self.customer_tree.configure(yscrollcommand=tree_scroll_y.set, xscrollcommand=tree_scroll_x.set)
        self.customer_tree.grid(row=0, column=0, sticky="nsew")
        tree_scroll_y.grid(row=0, column=1, sticky="ns")
        tree_scroll_x.grid(row=1, column=0, sticky="ew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)
        self.customer_tree.bind("<<TreeviewSelect>>", self._on_customer_selected)

    def _build_center_panel(self, parent: ttk.Frame) -> None:
        form_frame = ttk.Labelframe(parent, text="Dane faktury i pola KSeF", padding=12)
        form_frame.pack(fill=tk.BOTH, expand=True)
        self._build_form(form_frame)

    def _build_right_panel(self, parent: ttk.Frame) -> None:
        placeholder = ttk.Frame(parent)
        placeholder.pack(fill=tk.BOTH, expand=True)

    def open_validation_window(self) -> None:
        if self.validation_window is not None and self.validation_window.winfo_exists():
            self.validation_window.deiconify()
            self.validation_window.lift()
            self.validation_window.focus_force()
            return

        self.validation_window = tk.Toplevel(self.root)
        self.validation_window.title("Walidacja")
        self.validation_window.geometry("680x720")
        self.validation_window.protocol("WM_DELETE_WINDOW", self._close_validation_window)

        frame = ttk.Labelframe(self.validation_window, text="Walidacja", padding=12)
        frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        self.validation_text = tk.Text(frame, wrap=tk.WORD)
        self._pack_with_scrollbars(frame, self.validation_text)
        self._refresh_issues_text()

    def _close_validation_window(self) -> None:
        if self.validation_window is not None:
            self.validation_window.destroy()
        self.validation_window = None
        self.validation_text = None

    def open_tools_window(self) -> None:
        if self.tools_window is not None and self.tools_window.winfo_exists():
            self.tools_window.deiconify()
            self.tools_window.lift()
            self.tools_window.focus_force()
            return

        self.tools_window = tk.Toplevel(self.root)
        self.tools_window.title("Narzedzia")
        self.tools_window.geometry("360x180")
        self.tools_window.resizable(False, False)
        self.tools_window.transient(self.root)
        self.tools_window.protocol("WM_DELETE_WINDOW", self._close_tools_window)

        frame = ttk.Frame(self.tools_window, padding=16)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text="Funkcje pomocnicze i techniczne").pack(anchor=tk.W, pady=(0, 12))
        ttk.Button(frame, text="Podglad XML", command=self.open_xml_window).pack(fill=tk.X, pady=(0, 8))
        ttk.Button(frame, text="Weryfikacja KSeF", command=self.open_comparison_window).pack(fill=tk.X, pady=(0, 8))

    def _close_tools_window(self) -> None:
        if self.tools_window is not None:
            self.tools_window.destroy()
        self.tools_window = None

    def open_comparison_window(self) -> None:
        if self.comparison_window is not None and self.comparison_window.winfo_exists():
            self.comparison_window.deiconify()
            self.comparison_window.lift()
            self.comparison_window.focus_force()
            return

        self.comparison_window = tk.Toplevel(self.root)
        self.comparison_window.title("Weryfikacja KSeF")
        self.comparison_window.geometry("760x760")
        self.comparison_window.protocol("WM_DELETE_WINDOW", self._close_comparison_window)

        frame = ttk.Labelframe(self.comparison_window, text="Weryfikacja KSeF", padding=12)
        frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        ttk.Label(frame, text="Referencyjny XML KSeF:").grid(row=0, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.reference_file_var, width=72).grid(row=1, column=0, sticky="ew", pady=(4, 8))
        buttons = ttk.Frame(frame)
        buttons.grid(row=2, column=0, sticky="w")
        ttk.Button(buttons, text="Wybierz", command=self.choose_reference_file).pack(side=tk.LEFT)
        ttk.Button(buttons, text="Porownaj", command=self.compare_with_reference).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(buttons, text="Zapisz raport", command=self.save_comparison_report).pack(side=tk.LEFT, padx=(8, 0))

        comparison_holder = ttk.Frame(frame)
        comparison_holder.grid(row=3, column=0, sticky="nsew", pady=(10, 0))
        self.comparison_window_text = tk.Text(comparison_holder, wrap=tk.WORD, height=24)
        self._pack_with_scrollbars(comparison_holder, self.comparison_window_text)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        self._refresh_comparison_text()

    def _close_comparison_window(self) -> None:
        if self.comparison_window is not None:
            self.comparison_window.destroy()
        self.comparison_window = None
        self.comparison_window_text = None

    def open_xml_window(self) -> None:
        if self.xml_window is not None and self.xml_window.winfo_exists():
            self.xml_window.deiconify()
            self.xml_window.lift()
            self.xml_window.focus_force()
            self._refresh_live_xml_preview()
            return

        self.xml_window = tk.Toplevel(self.root)
        self.xml_window.title("Wynikowy XML FA(3)")
        self.xml_window.geometry("900x760")
        self.xml_window.protocol("WM_DELETE_WINDOW", self._close_xml_window)

        frame = ttk.Labelframe(self.xml_window, text="Wynikowy XML FA(3)", padding=12)
        frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        self.xml_window_text = tk.Text(frame, wrap=tk.NONE)
        self._pack_with_scrollbars(frame, self.xml_window_text)
        self._refresh_live_xml_preview()

    def _close_xml_window(self) -> None:
        if self.xml_window is not None:
            self.xml_window.destroy()
        self.xml_window = None
        self.xml_window_text = None

    def _build_form(self, parent: ttk.Labelframe) -> None:
        outer = ttk.Frame(parent)
        outer.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(outer, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=canvas.yview)
        scroll_frame = ttk.Frame(canvas, padding=4)

        def _on_frame_configure(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event) -> None:
            canvas.itemconfigure(canvas_window, width=event.width)

        scroll_frame.bind("<Configure>", _on_frame_configure)
        canvas_window = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind("<Configure>", _on_canvas_configure)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        readonly_frame = ttk.Labelframe(scroll_frame, text="Dane faktury", padding=8)
        readonly_frame.pack(fill=tk.X)

        readonly_header = ttk.Frame(readonly_frame)
        readonly_header.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(readonly_header, text="Plik:").pack(side=tk.LEFT)
        ttk.Label(readonly_header, textvariable=self.source_file_name_var).pack(side=tk.LEFT, padx=(6, 0))

        readonly_grid = ttk.Frame(readonly_frame)
        readonly_grid.pack(fill=tk.X)

        for idx, (field_name, label_text) in enumerate(self.READONLY_FIELDS):
            row = idx // 4
            col = (idx % 4) * 2
            ttk.Label(readonly_grid, text=label_text + ":").grid(row=row, column=col, sticky="w", padx=(0, 6), pady=3)
            var = tk.StringVar()
            width = 20 if field_name in {"customer_number", "invoice_number", "currency_code", "payment_method"} else 16
            entry = ttk.Entry(readonly_grid, textvariable=var, width=width, state="readonly")
            entry.grid(row=row, column=col + 1, sticky="ew", padx=(0, 12), pady=3)
            self.readonly_vars[field_name] = var
        for col in range(1, 8, 2):
            readonly_grid.columnconfigure(col, weight=1)

        correspondence_frame = ttk.Labelframe(scroll_frame, text="Korespondencja / dodatkowe informacje z faktury", padding=8)
        correspondence_frame.pack(fill=tk.X, pady=(10, 0))
        self.correspondence_text = tk.Text(correspondence_frame, height=4, wrap=tk.WORD)
        self._pack_with_scrollbars(correspondence_frame, self.correspondence_text)
        self.correspondence_text.configure(state=tk.DISABLED)
        ttk.Label(correspondence_frame, textvariable=self.correspondence_hint_var).pack(anchor=tk.W, pady=(8, 0))

        phone_numbers_frame = ttk.Labelframe(scroll_frame, text="Numery tel.", padding=8)
        phone_numbers_frame.pack(fill=tk.X, pady=(10, 0))
        self.phone_numbers_text = tk.Text(phone_numbers_frame, height=3, wrap=tk.WORD)
        self._pack_with_scrollbars(phone_numbers_frame, self.phone_numbers_text)
        self.phone_numbers_text.configure(state=tk.DISABLED)

        buyer_frame = ttk.Labelframe(scroll_frame, text="Nabywca (Podmiot2)", padding=8)
        recipient_frame = ttk.Labelframe(scroll_frame, text="Podmiot3 / odbiorca", padding=8)
        extras_frame = ttk.Labelframe(scroll_frame, text="Pola dodatkowe", padding=8)
        buyer_frame.pack(fill=tk.X)
        recipient_frame.pack(fill=tk.X, pady=(10, 0))
        extras_frame.pack(fill=tk.X, pady=(10, 0))

        buyer_fields = [item for item in self.EDITABLE_FIELDS if item[0].startswith("buyer_")]
        recipient_fields = [item for item in self.EDITABLE_FIELDS if item[0].startswith("recipient_")]
        extra_fields = [item for item in self.EDITABLE_FIELDS if item[0] in {"issue_city", "bank_account"}]

        self._build_editable_fields(buyer_frame, buyer_fields, columns=2)
        self._build_editable_fields(recipient_frame, recipient_fields, columns=2)
        self._build_editable_fields(extras_frame, extra_fields, columns=2)

        lines_frame = ttk.Labelframe(scroll_frame, text="Pozycje faktury", padding=8)
        lines_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        self._build_invoice_lines_table(lines_frame)

    def _build_editable_fields(self, parent: ttk.Labelframe, fields: list[tuple[str, str]], *, columns: int = 1) -> None:
        for idx, (field_name, label_text) in enumerate(fields):
            row = idx // columns
            group_col = idx % columns
            col = group_col * 2
            ttk.Label(parent, text=label_text + ":").grid(row=row, column=col, sticky="w", padx=(0, 8), pady=3)
            var = tk.StringVar()
            var.trace_add("write", self._on_form_var_changed)
            entry = tk.Entry(parent, textvariable=var, width=self._entry_width_for_field(field_name))
            entry.grid(row=row, column=col + 1, sticky="ew", pady=3, padx=(0, 12))
            entry.bind("<KeyRelease>", self._on_form_value_changed)
            self.edit_vars[field_name] = var
            self.edit_entries[field_name] = entry
        for col in range(1, columns * 2, 2):
            parent.columnconfigure(col, weight=1)

    @staticmethod
    def _entry_width_for_field(field_name: str) -> int:
        if field_name in {"buyer_nip", "recipient_nip", "buyer_postal_code", "recipient_postal_code", "buyer_jst_code", "buyer_gv_code", "recipient_role_code"}:
            return 18
        if field_name in {"buyer_building_number", "recipient_building_number", "issue_city"}:
            return 20
        if field_name == "bank_account":
            return 32
        return 30

    def _build_invoice_lines_table(self, parent: ttk.Labelframe) -> None:
        columns = ("lp", "name", "quantity", "unit", "net", "vat")
        holder = ttk.Frame(parent)
        holder.pack(fill=tk.BOTH, expand=True)
        tree = ttk.Treeview(holder, columns=columns, show="headings", height=6)
        tree.heading("lp", text="LP")
        tree.heading("name", text="Nazwa")
        tree.heading("quantity", text="Ilosc")
        tree.heading("unit", text="JM")
        tree.heading("net", text="Netto")
        tree.heading("vat", text="VAT")
        tree.column("lp", width=50, anchor=tk.W)
        tree.column("name", width=520, anchor=tk.W)
        tree.column("quantity", width=90, anchor=tk.W)
        tree.column("unit", width=70, anchor=tk.W)
        tree.column("net", width=110, anchor=tk.W)
        tree.column("vat", width=70, anchor=tk.W)
        scroll_y = ttk.Scrollbar(holder, orient=tk.VERTICAL, command=tree.yview)
        scroll_x = ttk.Scrollbar(holder, orient=tk.HORIZONTAL, command=tree.xview)
        tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.invoice_lines_tree = tree

    def _on_form_var_changed(self, *_args) -> None:
        self._refresh_form_validation()
        self._refresh_live_xml_preview()

    def _on_form_value_changed(self, _event=None) -> None:
        self._refresh_form_validation()
        self._refresh_live_xml_preview()

    def choose_file(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Wybierz plik XML",
            filetypes=[("Pliki XML", "*.xml"), ("Wszystkie pliki", "*.*")],
        )
        if file_path:
            self.selected_file_var.set(file_path)
            self._run_with_busy_cursor(self.load_selected_file, "Wczytywanie pliku XML...")

    def choose_reference_file(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Wybierz referencyjny plik KSeF XML",
            filetypes=[("Pliki XML", "*.xml"), ("Wszystkie pliki", "*.*")],
        )
        if file_path:
            self.reference_file_var.set(file_path)

    def translate_file(self) -> None:
        def _work() -> None:
            self._translate_file_impl()

        self._run_with_busy_cursor(_work, "Generowanie XML FA(3)...")

    def _translate_file_impl(self) -> None:
        if self.selected_record_id is None:
            if not self.selected_file_var.get().strip():
                self._show_warning("Brak pliku", "Najpierw wybierz plik XML.")
                return
            self.load_selected_file()
        if self.selected_record_id is None or self.result is None or self.preview_base_invoice is None:
            return
        try:
            invoice = self._build_invoice_from_form(self.preview_base_invoice)
        except Exception as exc:
            self._show_error("Blad formularza", str(exc))
            return

        issues = self.service.validator.validate(invoice)
        fa3_xml = self.service.generator.generate_xml(invoice)
        self.result = TranslationResult(
            invoice=invoice,
            issues=issues,
            fa3_xml=fa3_xml,
            enrichment_messages=self.result.enrichment_messages,
        )
        self.preview_base_invoice = self.result.invoice
        if self.selected_record_id in self.work_items:
            self.work_items[self.selected_record_id].result = self.result
        self.comparison_report = None
        self._set_comparison_text("")
        self._mark_record_status(self.selected_record_id, "wygenerowane")
        auto_saved_path = self._auto_save_result()
        self._render_result(self.result, show_xml=True)
        if auto_saved_path is not None:
            self._append_issues_text(f"\n[INFO] Autozapis FA(3): {auto_saved_path}\n")
            self._show_info(
                "XML wygenerowany",
                f"Wygenerowano i zapisano plik FA(3):\n{auto_saved_path}",
            )
        if self.reference_file_var.get().strip():
            self.compare_with_reference()

    def load_selected_file(self) -> None:
        file_path = self.selected_file_var.get().strip()
        if not file_path:
            return
        self.source_file_name_var.set(Path(file_path).name)
        self._refresh_service()
        try:
            batch_result = self.service.translate_document(file_path)
        except Exception as exc:
            self._show_error("Blad odczytu XML", str(exc))
            return

        document_key = str(Path(file_path))
        self.record_rows = [item for item in self.record_rows if item.get("document_key") != document_key]
        for record_id in [key for key, item in self.work_items.items() if item.record.source_file_path == document_key]:
            self.work_items.pop(record_id, None)

        self.batch_results[document_key] = batch_result
        new_record_ids: list[str] = []
        for item in batch_result.items:
            record_id = f"{document_key}::{item.record.record_id}"
            self.work_items[record_id] = item
            new_record_ids.append(record_id)
            self._upsert_record_row(
                {
                    "id": record_id,
                    "kind": "translated",
                    "document_key": document_key,
                    "customer_number": item.record.customer_number,
                    "invoice_number": item.record.invoice_number,
                    "buyer_name": item.result.invoice.buyer.name or item.record.buyer_name,
                    "recipient_name": item.result.invoice.recipient.name if item.result.invoice.recipient else item.record.recipient_name,
                    "status": "wczytane",
                }
            )

        self.comparison_report = None
        self._set_comparison_text("")
        self._refresh_customer_table()
        if new_record_ids:
            self._select_customer_in_table(new_record_ids[0])

    def compare_with_reference(self) -> None:
        self._run_with_busy_cursor(self._compare_with_reference_impl, "Porownywanie z plikiem referencyjnym...")

    def _compare_with_reference_impl(self) -> None:
        if self.result is None:
            self.comparison_report = None
            self._set_comparison_text("")
            self._show_warning("Brak wyniku", "Najpierw wykonaj transformacje.")
            return

        reference_path = self.reference_file_var.get().strip()
        if not reference_path:
            self.comparison_report = None
            self._set_comparison_text("")
            self._show_warning("Brak referencji", "Najpierw wybierz referencyjny plik KSeF XML.")
            return

        try:
            reference_xml = Path(reference_path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            reference_xml = Path(reference_path).read_text(encoding="iso-8859-2")
        except Exception as exc:
            self.comparison_report = None
            self._set_comparison_text("")
            self._show_error("Blad porownania", str(exc))
            return

        generated_invoice_number = self.comparator.extract_invoice_number(self.result.fa3_xml)
        reference_invoice_number = self.comparator.extract_invoice_number(reference_xml)
        if (
            generated_invoice_number
            and reference_invoice_number
            and generated_invoice_number != reference_invoice_number
        ):
            self.comparison_report = None
            self._set_comparison_text("")
            self._show_warning(
                "Niezgodny numer faktury",
                "Wybrany plik referencyjny KSeF dotyczy innej faktury.\n\n"
                f"Nasz XML: {generated_invoice_number}\n"
                f"Referencja KSeF: {reference_invoice_number}",
            )
            return

        try:
            self.comparison_report = self.comparator.compare_xml_strings(self.result.fa3_xml, reference_xml)
            self.comparison_report.generated_invoice_number = generated_invoice_number
            self.comparison_report.reference_invoice_number = reference_invoice_number
            self.comparison_report.generated_source_path = self.selected_file_var.get().strip() or None
            self.comparison_report.reference_source_path = reference_path
            self.comparison_report.created_at = datetime.now()
        except Exception as exc:
            self.comparison_report = None
            self._set_comparison_text("")
            self._show_error("Blad porownania", str(exc))
            return

        self._refresh_comparison_text()

    def save_comparison_report(self) -> None:
        if self.comparison_report is None:
            self._show_warning("Brak raportu", "Najpierw wykonaj porownanie z plikiem referencyjnym.")
            return

        source_stem = Path(self.selected_file_var.get()).stem if self.selected_file_var.get().strip() else "comparison"
        date_stamp = datetime.now().strftime("%Y-%m-%d")
        output_path = filedialog.asksaveasfilename(
            title="Zapisz raport porownawczy",
            defaultextension=".md",
            initialfile=f"{source_stem}_KSeF_raport_{date_stamp}.md",
            filetypes=[("Markdown", "*.md")],
        )
        if not output_path:
            return

        self._run_with_busy_cursor(
            lambda: Path(output_path).write_text(self.comparison_report.to_markdown(), encoding="utf-8"),
            "Zapisywanie raportu porownawczego...",
        )
        self._show_info("Zapisano", f"Raport zapisano:\n{output_path}")

    def save_result(self) -> None:
        if self.result is None:
            self._show_warning("Brak wyniku", "Najpierw wykonaj transformacje.")
            return

        source_stem = self._current_source_stem()
        date_stamp = datetime.now().strftime("%Y-%m-%d")
        invoice_number = self._sanitize_file_part(self.result.invoice.invoice_number or "wynik")
        suggested_name = f"{source_stem}_FA3_{invoice_number}_{date_stamp}.xml"
        output_path = filedialog.asksaveasfilename(
            title="Zapisz wynikowy XML",
            defaultextension=".xml",
            initialfile=suggested_name,
            filetypes=[("Pliki XML", "*.xml")],
        )
        if not output_path:
            return

        self._run_with_busy_cursor(
            lambda: Path(output_path).write_text(self.result.fa3_xml, encoding="utf-8"),
            "Zapisywanie pliku XML FA(3)...",
        )
        self._show_info("Zapisano", f"Plik zapisano:\n{output_path}")

    def save_source_batch_xml(self) -> None:
        if self.selected_record_id is None:
            self._show_warning("Brak wyboru", "Najpierw wybierz fakture z listy.")
            return
        row = next((item for item in self.record_rows if item["id"] == self.selected_record_id), None)
        if row is None or row["kind"] != "translated":
            self._show_warning("Brak wsadu", "Zbiorczy XML mozna wygenerowac tylko dla wczytanego pliku XML.")
            return
        document_key = row["document_key"]
        batch_result = self.batch_results.get(document_key)
        if batch_result is None:
            self._show_warning("Brak wsadu", "Nie znaleziono danych wsadu dla wybranej faktury.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Zapisz zbiorczy XML",
            defaultextension=".xml",
            initialfile=f"{Path(document_key).stem}_KSeF_{datetime.now().strftime('%Y-%m-%d')}.xml",
            filetypes=[("Pliki XML", "*.xml")],
        )
        if not output_path:
            return

        def _write_batch() -> None:
            xml_text = self.service.generate_source_like_xml(batch_result)
            Path(output_path).write_text(xml_text, encoding="utf-8")

        self._run_with_busy_cursor(_write_batch, "Zapisywanie zbiorczego pliku XML...")
        self._show_info("Zapisano", f"Zbiorczy XML zapisano:\n{output_path}")

    def _auto_save_result(self) -> Path | None:
        if self.result is None:
            return None
        if self.selected_record_id is None:
            return None
        item = self.work_items.get(self.selected_record_id)
        if item is None:
            return None
        customer_number = (self.result.invoice.buyer.customer_number or "").strip() or "brak_klienta"
        target_dir = self.output_dir / customer_number
        target_dir.mkdir(parents=True, exist_ok=True)
        source_stem = self._sanitize_file_part(Path(item.record.source_file_path).stem or "plik")
        invoice_number = self._sanitize_file_part(item.record.invoice_number or "wynik")
        date_stamp = datetime.now().strftime("%Y-%m-%d")
        target_path = target_dir / f"{source_stem}_FA3_{invoice_number}_{date_stamp}.xml"
        target_path.write_text(self.result.fa3_xml, encoding="utf-8")
        return target_path

    def clear_form(self) -> None:
        self.selected_file_var.set("")
        self.source_file_name_var.set("(brak pliku)")
        self.reference_file_var.set("")
        self.batch_results = {}
        self.work_items = {}
        self.record_rows = []
        self.preview_rows = {}
        self.result = None
        self.source_invoice = None
        self.preview_base_invoice = None
        self.comparison_report = None
        self.selected_record_id = None
        self.selected_customer_number = None
        self._set_issues_text("")
        self._set_xml_preview_text("")
        self._set_comparison_text("")
        self.customer_tree.selection_remove(self.customer_tree.selection())
        self._refresh_customer_table()
        self._populate_form(None, enable_validation=False)

    def add_customer(self) -> None:
        customer_number = self.customer_number_var.get().strip()
        if not customer_number:
            self._show_warning("Brak numeru", "Wpisz numer klienta.")
            return

        if not self.oracle_config_file.exists():
            self._show_warning(
                "Brak konfiguracji Oracle",
                "Nie mozna zweryfikowac klienta bez pliku oracle\\oracle_enrichment.ini.",
            )
            return

        self._refresh_service()
        try:
            preview = self._run_with_busy_cursor(
                lambda: self.oracle_enricher.preview_customer(customer_number),
                "Pobieranie danych klienta z Oracle...",
            )
        except Exception as exc:
            self._show_error("Blad Oracle", str(exc))
            return

        if preview is None:
            self._show_warning(
                "Nie znaleziono klienta",
                f"Nie znaleziono klienta o numerze {customer_number} w bazie Oracle.",
            )
            return

        preview_id = f"preview:{customer_number}"
        buyer_party = self._choose_preview_buyer(preview)
        recipient_party = self._choose_preview_recipient(preview, buyer_party)
        row = {
            "id": preview_id,
            "kind": "preview",
            "document_key": "",
            "customer_number": customer_number,
            "invoice_number": "",
            "buyer_name": buyer_party["name"],
            "recipient_name": recipient_party["name"],
            "status": "oracle",
        }
        self.preview_rows[preview_id] = row
        self._upsert_record_row(row)
        self._refresh_customer_table()
        self._select_customer_in_table(preview_id)
        self.preview_base_invoice = None
        self._populate_form_from_preview(preview)
        self._show_saved_or_empty_xml_preview(customer_number)

    def remove_selected_customer(self) -> None:
        selection = self.customer_tree.selection()
        if not selection:
            self._show_warning("Brak wyboru", "Najpierw wybierz klienta z listy.")
            return
        record_id = selection[0]
        self.record_rows = [item for item in self.record_rows if item["id"] != record_id]
        self.preview_rows.pop(record_id, None)
        self.work_items.pop(record_id, None)
        self._refresh_customer_table()
        if self.selected_record_id == record_id:
            self.selected_record_id = None
            self.selected_customer_number = None
            self.result = None
            self.source_invoice = None
            self.preview_base_invoice = None
            self._populate_form(None, enable_validation=False)
            self._set_issues_text("")
            self._show_xml_preview(None)

    def _on_customer_selected(self, _event=None) -> None:
        selection = self.customer_tree.selection()
        if not selection:
            return
        record_id = selection[0]
        row = next((item for item in self.record_rows if item["id"] == record_id), None)
        if row is None:
            return
        self.selected_record_id = record_id
        self.selected_customer_number = row["customer_number"]
        self.customer_number_var.set(row["customer_number"])

        if row["kind"] == "translated" and record_id in self.work_items:
            item = self.work_items[record_id]
            self.result = item.result
            self.source_invoice = item.record.invoice
            self.preview_base_invoice = item.result.invoice
            self.selected_file_var.set(item.record.source_file_path)
            self.source_file_name_var.set(Path(item.record.source_file_path).name)
            self._render_result(item.result, show_xml=True)
            return

        customer_number = row["customer_number"]
        if not self.oracle_config_file.exists():
            self.result = None
            self.source_invoice = None
            self.preview_base_invoice = None
            self._populate_form(None, enable_validation=False)
            self._show_saved_or_empty_xml_preview(customer_number)
            return

        self._refresh_service()
        try:
            preview = self._run_with_busy_cursor(
                lambda: self.oracle_enricher.preview_customer(customer_number),
                "Pobieranie podgladu klienta z Oracle...",
            )
        except Exception as exc:
            self._show_error("Blad Oracle", str(exc))
            return
        self.result = None
        self.source_invoice = None
        self.preview_base_invoice = None
        self._populate_form_from_preview(preview)
        self._show_saved_or_empty_xml_preview(customer_number)

    def _populate_form_from_preview(self, preview: OracleCustomerPreview | None) -> None:
        if preview is None:
            self._populate_form(None, enable_validation=False)
            return

        buyer_party = self._choose_preview_buyer(preview)
        recipient_party = self._choose_preview_recipient(preview, buyer_party)
        buyer_address = next((item for item in preview.addresses if item.source_slot == "ID_ADR_LOKAL"), None)
        recipient_address = next((item for item in preview.addresses if item.source_slot == "ID_ADR_LOKAL_KORES"), None)

        values = {
            "customer_number": preview.customer_number,
            "invoice_number": "",
            "issue_date": "",
            "period_from": "",
            "period_to": "",
            "currency_code": "",
            "net_total": "",
            "vat_total": "",
            "gross_total": "",
            "payment_method": "",
            "buyer_name": buyer_party["name"],
            "buyer_nip": buyer_party["nip"],
            "buyer_street_prefix": buyer_address.street_prefix if buyer_address else "",
            "buyer_street_name": buyer_address.street_name if buyer_address else "",
            "buyer_building_number": buyer_address.building_number if buyer_address else "",
            "buyer_postal_code": buyer_address.postal_code if buyer_address else "",
            "buyer_city": buyer_address.city if buyer_address else "",
            "buyer_jst_code": "",
            "buyer_gv_code": "",
            "recipient_name": recipient_party["name"],
            "recipient_nip": recipient_party["nip"],
            "recipient_internal_id": "",
            "recipient_street_prefix": recipient_address.street_prefix if recipient_address else "",
            "recipient_street_name": recipient_address.street_name if recipient_address else "",
            "recipient_building_number": recipient_address.building_number if recipient_address else "",
            "recipient_postal_code": recipient_address.postal_code if recipient_address else "",
            "recipient_city": recipient_address.city if recipient_address else "",
            "recipient_role_code": "8" if recipient_party["name"] else "",
            "issue_city": "",
            "bank_account": preview.bank_account or "",
        }
        self._set_form_values(values, enable_validation=False)
        self._set_correspondence_note(None)
        self._set_phone_numbers(None)
        self._set_invoice_lines([])

    def _render_result(self, result: TranslationResult, *, show_xml: bool) -> None:
        issue_lines: list[str] = []
        if result.enrichment_messages:
            for message in result.enrichment_messages:
                issue_lines.append(f"[INFO] {message}\n")
            issue_lines.append("\n")

        if result.issues:
            for issue in result.issues:
                issue_lines.append(f"[{issue.level.upper()}] {issue.code}: {issue.message}\n")
        elif not result.enrichment_messages:
            issue_lines.append("Brak problemow wykrytych przez walidator.\n")

        self._set_issues_text("".join(issue_lines))

        self._show_xml_preview(result.fa3_xml if show_xml else None)
        self._populate_form(result.invoice, enable_validation=True)

    def _refresh_issues_text(self) -> None:
        current = self._build_current_issues_text()
        self._set_issues_text(current)

    def _build_current_issues_text(self) -> str:
        if self.result is None:
            return ""
        issue_lines: list[str] = []
        if self.result.enrichment_messages:
            for message in self.result.enrichment_messages:
                issue_lines.append(f"[INFO] {message}\n")
            issue_lines.append("\n")
        if self.result.issues:
            for issue in self.result.issues:
                issue_lines.append(f"[{issue.level.upper()}] {issue.code}: {issue.message}\n")
        elif not self.result.enrichment_messages:
            issue_lines.append("Brak problemow wykrytych przez walidator.\n")
        return "".join(issue_lines)

    def _set_issues_text(self, text: str) -> None:
        if self.validation_text is None:
            return
        self.validation_text.delete("1.0", tk.END)
        if text:
            self.validation_text.insert(tk.END, text)

    def _append_issues_text(self, text: str) -> None:
        if self.validation_text is None:
            return
        self.validation_text.insert(tk.END, text)

    def _refresh_comparison_text(self) -> None:
        text = self.comparison_report.to_text() if self.comparison_report is not None else ""
        self._set_comparison_text(text)

    def _set_comparison_text(self, text: str) -> None:
        if self.comparison_window_text is None:
            return
        self.comparison_window_text.delete("1.0", tk.END)
        if text:
            self.comparison_window_text.insert(tk.END, text)

    def _populate_form(self, invoice: InvoiceData | None, *, enable_validation: bool) -> None:
        values = {
            "customer_number": invoice.buyer.customer_number if invoice else "",
            "invoice_number": invoice.invoice_number if invoice else "",
            "issue_date": invoice.issue_date if invoice else "",
            "period_from": invoice.period_from if invoice else "",
            "period_to": invoice.period_to if invoice else "",
            "currency_code": invoice.currency_code if invoice else "",
            "net_total": self._format_decimal(invoice.net_total) if invoice else "",
            "vat_total": self._format_decimal(invoice.vat_total) if invoice else "",
            "gross_total": self._format_decimal(invoice.gross_total) if invoice else "",
            "payment_method": invoice.payment.method_code if invoice else "",
            "buyer_name": invoice.buyer.name if invoice else "",
            "buyer_nip": invoice.buyer.nip if invoice else "",
            "buyer_street_prefix": invoice.buyer.street_prefix if invoice else "",
            "buyer_street_name": invoice.buyer.street_name if invoice else "",
            "buyer_building_number": invoice.buyer.building_number if invoice else "",
            "buyer_postal_code": invoice.buyer.postal_code if invoice else "",
            "buyer_city": invoice.buyer.city if invoice else "",
            "buyer_jst_code": invoice.buyer.jst_code if invoice else "",
            "buyer_gv_code": invoice.buyer.gv_code if invoice else "",
            "recipient_name": invoice.recipient.name if invoice and invoice.recipient else "",
            "recipient_nip": invoice.recipient.nip if invoice and invoice.recipient else "",
            "recipient_internal_id": invoice.recipient.internal_id if invoice and invoice.recipient else "",
            "recipient_street_prefix": invoice.recipient.street_prefix if invoice and invoice.recipient else "",
            "recipient_street_name": invoice.recipient.street_name if invoice and invoice.recipient else "",
            "recipient_building_number": invoice.recipient.building_number if invoice and invoice.recipient else "",
            "recipient_postal_code": invoice.recipient.postal_code if invoice and invoice.recipient else "",
            "recipient_city": invoice.recipient.city if invoice and invoice.recipient else "",
            "recipient_role_code": invoice.recipient.role_code if invoice and invoice.recipient else "",
            "issue_city": invoice.issue_city if invoice else "",
            "bank_account": invoice.payment.bank_account if invoice else "",
        }
        self._set_form_values(values, enable_validation=enable_validation)
        self._set_correspondence_note(invoice.correspondence_note if invoice else None)
        self._set_phone_numbers(invoice.phone_numbers if invoice else None)
        self._set_invoice_lines(invoice.lines if invoice else [])

    def _set_form_values(self, values: dict[str, str | None], *, enable_validation: bool) -> None:
        self.form_validation_active = enable_validation
        for key, var in self.readonly_vars.items():
            var.set(values.get(key) or "")
        for key, var in self.edit_vars.items():
            var.set(values.get(key) or "")
        self._refresh_form_validation()
        self._refresh_live_xml_preview()

    def _set_correspondence_note(self, note: str | None) -> None:
        if self.correspondence_text is not None:
            self.correspondence_text.configure(state=tk.NORMAL)
            self.correspondence_text.delete("1.0", tk.END)
            if note:
                self.correspondence_text.insert(tk.END, note)
            self.correspondence_text.configure(state=tk.DISABLED)
        self.correspondence_hint_var.set(self._classify_correspondence(note))

    def _set_phone_numbers(self, phone_numbers: str | None) -> None:
        if self.phone_numbers_text is None:
            return
        self.phone_numbers_text.configure(state=tk.NORMAL)
        self.phone_numbers_text.delete("1.0", tk.END)
        if phone_numbers:
            self.phone_numbers_text.insert(tk.END, phone_numbers)
        self.phone_numbers_text.configure(state=tk.DISABLED)

    def _set_invoice_lines(self, lines: list) -> None:
        if self.invoice_lines_tree is None:
            return
        for item in self.invoice_lines_tree.get_children():
            self.invoice_lines_tree.delete(item)
        for line in lines:
            self.invoice_lines_tree.insert(
                "",
                tk.END,
                values=(
                    line.line_number,
                    line.name,
                    self._format_decimal(line.quantity),
                    line.unit,
                    self._format_decimal(line.net_amount),
                    line.vat_rate,
                ),
            )

    @staticmethod
    def _classify_correspondence(note: str | None) -> str:
        text = (note or "").strip()
        if not text:
            return "Interpretacja: brak danych w polu korespondencja."
        compact = " ".join(text.split())
        if re.fullmatch(r"\d{10}-\d+", compact):
            return "Interpretacja: kandydat do IDWew (pelny identyfikator)."
        if re.fullmatch(r"ID\s+\d+", compact, re.IGNORECASE):
            return "Interpretacja: kandydat do IDWew po uzupelnieniu prefiksu z NIP nabywcy."
        return "Interpretacja: tekst dodatkowy z pola korespondencja."

    def _refresh_form_validation(self) -> None:
        if not self.form_validation_active:
            for entry in self.edit_entries.values():
                entry.configure(bg="white")
            return

        values = {name: var.get().strip() for name, var in self.edit_vars.items()}
        has_recipient = any(
            values[name]
            for name in (
                "recipient_name",
                "recipient_nip",
                "recipient_internal_id",
                "recipient_street_name",
                "recipient_city",
            )
        )
        recipient_required_by_jst = values.get("buyer_jst_code") == "1"

        for field_name, entry in self.edit_entries.items():
            bg = "white"
            value = values[field_name]
            required = False

            if field_name in {
                "buyer_name",
                "buyer_nip",
                "buyer_postal_code",
                "buyer_city",
                "buyer_jst_code",
                "buyer_gv_code",
                "issue_city",
                "bank_account",
            }:
                required = True
            if has_recipient and field_name in {"recipient_name", "recipient_role_code"}:
                required = True
            if recipient_required_by_jst and field_name == "recipient_nip":
                required = True
            if field_name == "recipient_nip" and has_recipient and not value and not values.get("recipient_internal_id"):
                required = True
            if field_name == "recipient_internal_id" and has_recipient and not value and not values.get("recipient_nip"):
                required = True

            if required and not value:
                bg = "#f8caca"
            elif value:
                if self._is_invalid_format(field_name, value):
                    bg = "#fff1a8"
                else:
                    bg = "#cfeccf"
            entry.configure(bg=bg)

    @staticmethod
    def _is_invalid_format(field_name: str, value: str) -> bool:
        if field_name in {"buyer_nip", "recipient_nip"}:
            digits = "".join(ch for ch in value if ch.isdigit())
            return len(digits) != 10
        if field_name in {"buyer_postal_code", "recipient_postal_code"}:
            return re.fullmatch(r"\d{2}-\d{3}", value) is None
        if field_name == "bank_account":
            digits = "".join(ch for ch in value if ch.isdigit())
            return len(digits) != 26
        if field_name in {"buyer_jst_code", "buyer_gv_code", "recipient_role_code"}:
            return re.fullmatch(r"\d+", value) is None
        return False

    def _refresh_service(self) -> None:
        self.service = TranslationService(
            oracle_enrichment_config_file=self.oracle_config_file if self.oracle_config_file.exists() else None,
        )
        self.oracle_enricher = OracleInvoiceEnricher(self.oracle_config_file if self.oracle_config_file.exists() else None)

    def _refresh_enrichment_status(self) -> None:
        if self.oracle_config_file.exists():
            try:
                display_name = str(self.oracle_config_file.relative_to(self.base_dir))
            except ValueError:
                display_name = self.oracle_config_file.name
            self.oracle_status_var.set(f"Oracle RO: {display_name}")
        else:
            self.oracle_status_var.set("Oracle RO: brak pliku oracle\\oracle_enrichment.ini")

    def _refresh_customer_table(self) -> None:
        for item in self.customer_tree.get_children():
            self.customer_tree.delete(item)
        for record in self.record_rows:
            self.customer_tree.insert(
                "",
                tk.END,
                iid=record["id"],
                values=(
                    record["customer_number"],
                    record["invoice_number"],
                    record["buyer_name"],
                    record["recipient_name"],
                    record["status"],
                ),
            )
    def _upsert_record_row(self, row: dict[str, str]) -> None:
        updated = False
        for idx, item in enumerate(self.record_rows):
            if item["id"] == row["id"]:
                self.record_rows[idx] = row
                updated = True
                break
        if not updated:
            self.record_rows.append(row)
        self.record_rows.sort(key=lambda item: (item["customer_number"], item["invoice_number"], item["id"]))

    def _mark_record_status(self, record_id: str | None, status: str) -> None:
        if not record_id:
            return
        for row in self.record_rows:
            if row["id"] == record_id:
                row["status"] = status
                break
        self._refresh_customer_table()
        self._select_customer_in_table(record_id)

    def _select_customer_in_table(self, record_id: str) -> None:
        if record_id not in self.customer_tree.get_children():
            return
        self.customer_tree.selection_set(record_id)
        self.customer_tree.focus(record_id)
        self.customer_tree.see(record_id)

    @staticmethod
    def _choose_preview_buyer(preview: OracleCustomerPreview) -> dict[str, str]:
        if not preview.parties:
            return {"name": "", "nip": ""}
        for party in preview.parties:
            if party.nip:
                return {"name": party.name, "nip": party.nip or ""}
        party = preview.parties[0]
        return {"name": party.name, "nip": party.nip or ""}

    @staticmethod
    def _choose_preview_recipient(preview: OracleCustomerPreview, buyer_party: dict[str, str]) -> dict[str, str]:
        for party in preview.parties:
            if buyer_party["nip"] and party.nip and party.nip != buyer_party["nip"]:
                return {"name": party.name, "nip": party.nip or ""}
        for party in preview.parties:
            if party.name != buyer_party["name"]:
                return {"name": party.name, "nip": party.nip or ""}
        return {"name": "", "nip": ""}

    @staticmethod
    def _format_decimal(value: Decimal) -> str:
        text = format(value.normalize(), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"

    @staticmethod
    def _format_xml_for_preview(xml_text: str) -> str:
        try:
            return minidom.parseString(xml_text.encode("utf-8")).toprettyxml(indent="  ")
        except Exception:
            return xml_text

    def _show_saved_or_empty_xml_preview(self, customer_number: str) -> None:
        saved_xml = self._load_latest_saved_xml_for_customer(customer_number)
        self._show_xml_preview(saved_xml)

    def _load_latest_saved_xml_for_customer(self, customer_number: str) -> str | None:
        target_dir = self.output_dir / customer_number
        if not target_dir.exists() or not target_dir.is_dir():
            return None
        candidates = sorted(target_dir.glob("*.xml"), key=lambda path: path.stat().st_mtime, reverse=True)
        if not candidates:
            return None
        try:
            return candidates[0].read_text(encoding="utf-8")
        except Exception:
            return None

    def _show_xml_preview(self, xml_text: str | None) -> None:
        self._set_xml_preview_text(self._format_xml_for_preview(xml_text) if xml_text else "")

    def _set_xml_preview_text(self, text: str) -> None:
        if self.xml_window_text is None:
            return
        self.xml_window_text.delete("1.0", tk.END)
        if text:
            self.xml_window_text.insert(tk.END, text)

    def _refresh_live_xml_preview(self) -> None:
        if self.xml_window_text is None:
            return
        if self.preview_base_invoice is not None:
            try:
                invoice = self._build_invoice_from_form(self.preview_base_invoice)
                xml_text = self.service.generator.generate_xml(invoice)
                self._set_xml_preview_text(self._format_xml_for_preview(xml_text))
                return
            except Exception:
                pass
        if self.selected_customer_number:
            saved_xml = self._load_latest_saved_xml_for_customer(self.selected_customer_number)
            self._set_xml_preview_text(self._format_xml_for_preview(saved_xml) if saved_xml else "")
            return
        self._set_xml_preview_text("")

    @staticmethod
    def _pack_with_scrollbars(parent: tk.Widget, text_widget: tk.Text) -> None:
        scroll_y = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=text_widget.yview)
        scroll_x = ttk.Scrollbar(parent, orient=tk.HORIZONTAL, command=text_widget.xview)
        text_widget.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    def _current_source_stem(self) -> str:
        raw = self.selected_file_var.get().strip()
        stem = Path(raw).stem if raw else "plik"
        return self._sanitize_file_part(stem)

    @staticmethod
    def _sanitize_file_part(value: str) -> str:
        cleaned = re.sub(r'[\\/:*?"<>|]+', "_", value).strip()
        cleaned = re.sub(r"\s+", "_", cleaned)
        cleaned = re.sub(r"_+", "_", cleaned)
        return cleaned.strip("._") or "plik"

    def _build_invoice_from_form(self, base_invoice: InvoiceData) -> InvoiceData:
        mapping = {name: var.get().strip() for name, var in self.edit_vars.items()}
        invoice = apply_mapping_to_invoice(base_invoice, mapping, prefer_existing=False)
        recipient_values = [
            mapping.get("recipient_name"),
            mapping.get("recipient_nip"),
            mapping.get("recipient_internal_id"),
            mapping.get("recipient_street_name"),
            mapping.get("recipient_city"),
        ]
        if any(value for value in recipient_values):
            invoice = replace(invoice, recipient=invoice.recipient or Party())
            invoice = apply_mapping_to_invoice(invoice, mapping, prefer_existing=False)
        return invoice

    def _set_busy_state(self, is_busy: bool, message: str) -> None:
        self.busy_message_var.set(message)
        overlay = self.busy_overlay
        if is_busy:
            self.root.configure(cursor="watch")
            if overlay is not None and self.busy_overlay_progress is not None:
                self.root.update_idletasks()
                width = 340
                height = 120
                x = self.root.winfo_rootx() + max((self.root.winfo_width() - width) // 2, 0)
                y = self.root.winfo_rooty() + max((self.root.winfo_height() - height) // 2, 0)
                overlay.geometry(f"{width}x{height}+{x}+{y}")
                overlay.deiconify()
                overlay.lift()
                self.busy_overlay_progress.configure(value=0, maximum=100)
                self.busy_overlay_progress.start(12)
        else:
            self.root.configure(cursor="")
            if overlay is not None and self.busy_overlay_progress is not None:
                self.busy_overlay_progress.stop()
                self.busy_overlay_progress.configure(value=0)
                overlay.withdraw()
        self.root.update()

    def _hide_busy_overlay_for_dialog(self) -> None:
        overlay = self.busy_overlay
        if overlay is not None and overlay.winfo_exists():
            try:
                overlay.withdraw()
            except Exception:
                pass
        self.root.configure(cursor="")
        self.root.update_idletasks()

    def _show_info(self, title: str, message: str) -> None:
        self._hide_busy_overlay_for_dialog()
        messagebox.showinfo(title, message, parent=self.root)

    def _show_warning(self, title: str, message: str) -> None:
        self._hide_busy_overlay_for_dialog()
        messagebox.showwarning(title, message, parent=self.root)

    def _show_error(self, title: str, message: str) -> None:
        self._hide_busy_overlay_for_dialog()
        messagebox.showerror(title, message, parent=self.root)

    def _run_with_busy_cursor(self, callback, message: str = "Trwa operacja..."):
        self._set_busy_state(True, message)
        try:
            return callback()
        finally:
            self._set_busy_state(False, "Trwa operacja...")

    def _handle_tk_exception(self, exc_type, exc_value, exc_traceback) -> None:
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        log_path = self.base_dir / "gui_error.log"
        try:
            log_path.write_text(details, encoding="utf-8")
        except Exception:
            pass
        self._show_error(
            "Blad aplikacji",
            "Wystapil blad podczas obslugi GUI.\n\n"
            f"Szczegoly: {exc_value}\n\n"
            f"Log: {log_path}",
        )

    def run(self) -> None:
        self.root.mainloop()
