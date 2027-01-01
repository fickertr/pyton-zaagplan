from __future__ import annotations

import tkinter as tk
from math import isfinite
from tkinter import filedialog, messagebox, ttk

from .csv_io import read_parts_csv, write_csv_template, write_parts_csv
from .models import Part, Plan, SheetType, format_mm, format_price
from .optimizer import optimize
from .pdf_export import write_pdf

GOAL_LABELS = {
    "Minimale plaatoppervlakte": "material",
    "Minimaal aantal platen": "sheets",
}


def default_sheet_types() -> list[SheetType]:
    return [
        SheetType(1220, 2440, 18, "Standaard 18 mm"),
        SheetType(1250, 2500, 18, "Ruime plaat 18 mm"),
        SheetType(1220, 3050, 18, "XL-plaat 18 mm"),
        SheetType(1220, 2440, 12, "Standaard 12 mm"),
        SheetType(1220, 2440, 6, "Standaard 6 mm"),
    ]


def _positive_float(value: str, label: str) -> float:
    try:
        number = float(value.strip().replace(",", "."))
    except ValueError as error:
        raise ValueError(f"{label} moet een getal zijn.") from error
    if not isfinite(number) or number <= 0:
        raise ValueError(f"{label} moet een positief getal zijn.")
    return number


def _nonnegative_float(value: str, label: str) -> float:
    try:
        number = float(value.strip().replace(",", "."))
    except ValueError as error:
        raise ValueError(f"{label} moet een getal zijn.") from error
    if not isfinite(number) or number < 0:
        raise ValueError(f"{label} moet een niet-negatief getal zijn.")
    return number


def _positive_int(value: str, label: str) -> int:
    try:
        number = int(value.strip())
    except ValueError as error:
        raise ValueError(f"{label} moet een geheel getal zijn.") from error
    if number < 1:
        raise ValueError(f"{label} moet minstens 1 zijn.")
    return number


class _ModalDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        self.container = ttk.Frame(self, padding=12)
        self.container.grid(row=0, column=0, sticky="nsew")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())

    def add_field(self, row: int, label: str, variable: tk.StringVar, width: int = 24) -> ttk.Entry:
        ttk.Label(self.container, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        entry = ttk.Entry(self.container, textvariable=variable, width=width)
        entry.grid(row=row, column=1, sticky="ew", pady=4)
        return entry

    def add_buttons(self, row: int) -> None:
        buttons = ttk.Frame(self.container)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Annuleren", command=self.destroy).grid(row=0, column=0, padx=(0, 6))
        ttk.Button(buttons, text="OK", command=self.accept).grid(row=0, column=1)
        self.bind("<Return>", lambda _event: self.accept())

    def accept(self) -> None:
        raise NotImplementedError

    def show(self):
        self.wait_visibility()
        self.grab_set()
        self.wait_window()
        return self.result


class PartDialog(_ModalDialog):
    def __init__(self, master: tk.Misc, part: Part | None = None) -> None:
        super().__init__(master, "Onderdeel bewerken" if part else "Onderdeel toevoegen")
        self.label = tk.StringVar(value=part.label if part else "")
        self.width = tk.StringVar(value=format_mm(part.width) if part else "600")
        self.height = tk.StringVar(value=format_mm(part.height) if part else "800")
        self.thickness = tk.StringVar(value=format_mm(part.thickness) if part else "18")
        self.quantity = tk.StringVar(value=str(part.quantity) if part else "1")
        self.rotation = tk.BooleanVar(value=part.allow_rotation if part else True)

        first_entry = self.add_field(0, "Naam", self.label, 30)
        self.add_field(1, "Lengte (mm)", self.height)
        self.add_field(2, "Breedte (mm)", self.width)
        self.add_field(3, "Dikte (mm)", self.thickness)
        self.add_field(4, "Aantal", self.quantity)
        ttk.Checkbutton(self.container, text="Mag 90 graden draaien", variable=self.rotation).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=4
        )
        self.add_buttons(6)
        first_entry.focus_set()

    def accept(self) -> None:
        try:
            self.result = Part(
                label=self.label.get().strip(),
                width=_positive_float(self.width.get(), "Breedte"),
                height=_positive_float(self.height.get(), "Lengte"),
                thickness=_positive_float(self.thickness.get(), "Dikte"),
                quantity=_positive_int(self.quantity.get(), "Aantal"),
                allow_rotation=self.rotation.get(),
            )
        except ValueError as error:
            messagebox.showerror("Ongeldige invoer", str(error), parent=self)
            return
        self.destroy()


class SheetDialog(_ModalDialog):
    def __init__(self, master: tk.Misc, sheet_type: SheetType | None = None) -> None:
        super().__init__(master, "Plaatmaat bewerken" if sheet_type else "Plaatmaat toevoegen")
        self.name = tk.StringVar(value=sheet_type.name if sheet_type else "")
        self.width = tk.StringVar(value=format_mm(sheet_type.width) if sheet_type else "1220")
        self.height = tk.StringVar(value=format_mm(sheet_type.height) if sheet_type else "2440")
        self.thickness = tk.StringVar(value=format_mm(sheet_type.thickness) if sheet_type else "18")
        self.price = tk.StringVar(value=format_mm(sheet_type.price) if sheet_type else "0")

        first_entry = self.add_field(0, "Naam (optioneel)", self.name, 30)
        self.add_field(1, "Lengte (mm)", self.height)
        self.add_field(2, "Breedte (mm)", self.width)
        self.add_field(3, "Dikte (mm)", self.thickness)
        self.add_field(4, "Prijs per plaat (€)", self.price)
        self.add_buttons(5)
        first_entry.focus_set()

    def accept(self) -> None:
        try:
            self.result = SheetType(
                name=self.name.get().strip(),
                width=_positive_float(self.width.get(), "Breedte"),
                height=_positive_float(self.height.get(), "Lengte"),
                thickness=_positive_float(self.thickness.get(), "Dikte"),
                price=_nonnegative_float(self.price.get(), "Prijs per plaat"),
            )
        except ValueError as error:
            messagebox.showerror("Ongeldige invoer", str(error), parent=self)
            return
        self.destroy()


class ZaagplanApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Python Zaagplan")
        self.root.geometry("1200x760")
        self.root.minsize(1000, 650)
        self.parts: list[Part] = []
        self.sheet_types = default_sheet_types()
        self.last_plan: Plan | None = None
        self.kerf = tk.StringVar(value="4")
        self.edge_margin = tk.StringVar(value="0")
        self.sheet_length = tk.StringVar(value="2440")
        self.sheet_width = tk.StringVar(value="1220")
        self.sheet_thickness = tk.StringVar(value="18")
        self.sheet_price = tk.StringVar(value="0")
        self.goal = tk.StringVar(value="Minimale plaatoppervlakte")
        self.status = tk.StringVar(value="Klaar")
        self.summary = tk.StringVar(
            value="Voeg onderdelen toe of importeer een CSV-bestand en kies vervolgens de beschikbare plaatmaten."
        )

        container = ttk.Frame(root, padding=10)
        container.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(1, weight=1)

        self._build_settings(container)
        self._build_notebook(container)
        self._build_output(container)
        self._refresh_parts()
        self._refresh_sheets()

    def _build_settings(self, container: ttk.Frame) -> None:
        settings = ttk.LabelFrame(container, text="Plaat- en zaaginstellingen", padding=8)
        settings.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        ttk.Label(settings, text="Plaatlengte (mm)").grid(row=0, column=0, padx=4, pady=4)
        ttk.Entry(settings, textvariable=self.sheet_length, width=9).grid(row=0, column=1, padx=4)
        ttk.Label(settings, text="Plaatbreedte (mm)").grid(row=0, column=2, padx=4)
        ttk.Entry(settings, textvariable=self.sheet_width, width=9).grid(row=0, column=3, padx=4)
        ttk.Label(settings, text="Dikte (mm)").grid(row=0, column=4, padx=4)
        ttk.Entry(settings, textvariable=self.sheet_thickness, width=7).grid(row=0, column=5, padx=4)
        ttk.Label(settings, text="Prijs per plaat (€)").grid(row=0, column=6, padx=4)
        ttk.Entry(settings, textvariable=self.sheet_price, width=9).grid(row=0, column=7, padx=4)
        ttk.Button(settings, text="Plaat toevoegen", command=self._add_quick_sheet).grid(row=0, column=8, padx=4)

        ttk.Label(settings, text="Zaagsnede (mm)").grid(row=1, column=0, padx=4, pady=4)
        ttk.Entry(settings, textvariable=self.kerf, width=9).grid(row=1, column=1, padx=4)
        ttk.Label(settings, text="Kantlijn rondom (mm)").grid(row=1, column=2, padx=4)
        ttk.Entry(settings, textvariable=self.edge_margin, width=9).grid(row=1, column=3, padx=4)
        ttk.Label(settings, text="Optimalisatie").grid(row=1, column=4, padx=4)
        ttk.Combobox(
            settings,
            textvariable=self.goal,
            values=tuple(GOAL_LABELS),
            state="readonly",
            width=28,
        ).grid(row=1, column=5, columnspan=3, sticky="w", padx=4)

    def _build_notebook(self, container: ttk.Frame) -> None:
        notebook = ttk.Notebook(container)
        notebook.grid(row=1, column=0, sticky="nsew")
        parts_tab = ttk.Frame(notebook, padding=6)
        sheets_tab = ttk.Frame(notebook, padding=6)
        notebook.add(parts_tab, text="Onderdelen")
        notebook.add(sheets_tab, text="Plaatmaten")

        part_columns = ("label", "height", "width", "thickness", "quantity", "rotation")
        self.parts_tree = ttk.Treeview(parts_tab, columns=part_columns, show="headings", selectmode="browse")
        part_headings = {
            "label": "Onderdeel",
            "width": "Breedte (mm)",
            "height": "Lengte (mm)",
            "thickness": "Dikte (mm)",
            "quantity": "Aantal",
            "rotation": "Mag draaien",
        }
        part_widths = {"label": 260, "width": 110, "height": 110, "thickness": 100, "quantity": 70, "rotation": 80}
        for column in part_columns:
            self.parts_tree.heading(column, text=part_headings[column])
            self.parts_tree.column(column, width=part_widths[column], anchor="w")
        self.parts_tree.grid(row=0, column=0, sticky="nsew")
        parts_tab.rowconfigure(0, weight=1)
        parts_tab.columnconfigure(0, weight=1)
        parts_scroll = ttk.Scrollbar(parts_tab, orient="vertical", command=self.parts_tree.yview)
        parts_scroll.grid(row=0, column=1, sticky="ns")
        self.parts_tree.configure(yscrollcommand=parts_scroll.set)
        self.parts_tree.bind("<Double-1>", lambda _event: self._edit_part())

        part_buttons = ttk.Frame(parts_tab)
        part_buttons.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(part_buttons, text="+ Onderdeel toevoegen", command=self._add_part).grid(row=0, column=0, padx=(0, 4))
        ttk.Button(part_buttons, text="Bewerken", command=self._edit_part).grid(row=0, column=1, padx=4)
        ttk.Button(part_buttons, text="Verwijderen", command=self._delete_part).grid(row=0, column=2, padx=4)
        ttk.Button(part_buttons, text="CSV importeren", command=self._import_csv).grid(row=0, column=3, padx=4)
        ttk.Button(part_buttons, text="CSV exporteren", command=self._export_csv).grid(row=0, column=4, padx=4)
        ttk.Button(part_buttons, text="CSV-sjabloon", command=self._write_template).grid(row=0, column=5, padx=4)

        sheet_columns = ("name", "height", "width", "thickness", "price")
        self.sheets_tree = ttk.Treeview(sheets_tab, columns=sheet_columns, show="headings", selectmode="browse")
        sheet_headings = {
            "name": "Naam",
            "width": "Breedte (mm)",
            "height": "Lengte (mm)",
            "thickness": "Dikte (mm)",
            "price": "Prijs per plaat",
        }
        for column in sheet_columns:
            self.sheets_tree.heading(column, text=sheet_headings[column])
            self.sheets_tree.column(column, width=200 if column == "name" else 135, anchor="w")
        self.sheets_tree.grid(row=0, column=0, sticky="nsew")
        sheets_tab.rowconfigure(0, weight=1)
        sheets_tab.columnconfigure(0, weight=1)
        sheets_scroll = ttk.Scrollbar(sheets_tab, orient="vertical", command=self.sheets_tree.yview)
        sheets_scroll.grid(row=0, column=1, sticky="ns")
        self.sheets_tree.configure(yscrollcommand=sheets_scroll.set)
        self.sheets_tree.bind("<Double-1>", lambda _event: self._edit_sheet())

        sheet_buttons = ttk.Frame(sheets_tab)
        sheet_buttons.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(sheet_buttons, text="Toevoegen", command=self._add_sheet).grid(row=0, column=0, padx=(0, 4))
        ttk.Button(sheet_buttons, text="Bewerken", command=self._edit_sheet).grid(row=0, column=1, padx=4)
        ttk.Button(sheet_buttons, text="Verwijderen", command=self._delete_sheet).grid(row=0, column=2, padx=4)

    def _build_output(self, container: ttk.Frame) -> None:
        output = ttk.LabelFrame(container, text="Resultaat", padding=8)
        output.grid(row=2, column=0, sticky="ew", pady=8)
        output.columnconfigure(0, weight=1)
        ttk.Label(output, textvariable=self.summary, justify="left", wraplength=1000).grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Button(container, text="Print zaagplan / PDF opslaan", command=self._calculate).grid(
            row=3, column=0, sticky="ew"
        )
        ttk.Label(container, textvariable=self.status).grid(row=4, column=0, sticky="w", pady=(5, 0))

    def _refresh_parts(self) -> None:
        self.parts_tree.delete(*self.parts_tree.get_children())
        for part in self.parts:
            self.parts_tree.insert(
                "",
                "end",
                values=(
                    part.label,
                    format_mm(part.height),
                    format_mm(part.width),
                    format_mm(part.thickness),
                    part.quantity,
                    "ja" if part.allow_rotation else "nee",
                ),
            )

    def _refresh_sheets(self) -> None:
        self.sheets_tree.delete(*self.sheets_tree.get_children())
        for sheet_type in self.sheet_types:
            self.sheets_tree.insert(
                "",
                "end",
                values=(
                    sheet_type.name,
                    format_mm(sheet_type.height),
                    format_mm(sheet_type.width),
                    format_mm(sheet_type.thickness),
                    format_price(sheet_type.price),
                ),
            )

    @staticmethod
    def _selected_index(tree: ttk.Treeview) -> int | None:
        selection = tree.selection()
        return tree.index(selection[0]) if selection else None

    def _add_part(self) -> None:
        part = PartDialog(self.root).show()
        if part is not None:
            self.parts.append(part)
            self._refresh_parts()

    def _edit_part(self) -> None:
        index = self._selected_index(self.parts_tree)
        if index is None:
            messagebox.showinfo("Onderdeel bewerken", "Selecteer eerst een onderdeel.", parent=self.root)
            return
        part = PartDialog(self.root, self.parts[index]).show()
        if part is not None:
            self.parts[index] = part
            self._refresh_parts()

    def _delete_part(self) -> None:
        index = self._selected_index(self.parts_tree)
        if index is None:
            return
        if messagebox.askyesno("Onderdeel verwijderen", "Geselecteerd onderdeel verwijderen?", parent=self.root):
            del self.parts[index]
            self._refresh_parts()

    def _add_quick_sheet(self) -> None:
        try:
            sheet_type = SheetType(
                width=_positive_float(self.sheet_width.get(), "Plaatbreedte"),
                height=_positive_float(self.sheet_length.get(), "Plaatlengte"),
                thickness=_positive_float(self.sheet_thickness.get(), "Plaatdikte"),
                price=_nonnegative_float(self.sheet_price.get(), "Prijs per plaat"),
            )
        except ValueError as error:
            messagebox.showerror("Ongeldige plaatmaat", str(error), parent=self.root)
            return
        self.sheet_types.append(sheet_type)
        self._refresh_sheets()
        self.status.set(f"Plaatmaat toegevoegd: {sheet_type.label}")

    def _add_sheet(self) -> None:
        sheet_type = SheetDialog(self.root).show()
        if sheet_type is not None:
            self.sheet_types.append(sheet_type)
            self._refresh_sheets()

    def _edit_sheet(self) -> None:
        index = self._selected_index(self.sheets_tree)
        if index is None:
            messagebox.showinfo("Plaatmaat bewerken", "Selecteer eerst een plaatmaat.", parent=self.root)
            return
        sheet_type = SheetDialog(self.root, self.sheet_types[index]).show()
        if sheet_type is not None:
            self.sheet_types[index] = sheet_type
            self._refresh_sheets()

    def _delete_sheet(self) -> None:
        index = self._selected_index(self.sheets_tree)
        if index is None:
            return
        if messagebox.askyesno("Plaatmaat verwijderen", "Geselecteerde plaatmaat verwijderen?", parent=self.root):
            del self.sheet_types[index]
            self._refresh_sheets()

    def _import_csv(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Onderdelen-CSV importeren",
            filetypes=(("CSV-bestanden", "*.csv"), ("Alle bestanden", "*.*")),
        )
        if not path:
            return
        try:
            imported = read_parts_csv(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("CSV importeren mislukt", str(error), parent=self.root)
            return
        replace = True
        if self.parts:
            replace = messagebox.askyesno(
                "CSV importeren",
                "Bestaande onderdelen vervangen? Kies Nee om de geïmporteerde onderdelen toe te voegen.",
                parent=self.root,
            )
        self.parts = imported if replace else self.parts + imported
        self._refresh_parts()
        self.status.set(f"{len(imported)} onderdelen geïmporteerd uit {path}")

    def _export_csv(self) -> None:
        if not self.parts:
            messagebox.showinfo("CSV exporteren", "Er zijn geen onderdelen om te exporteren.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Onderdelen-CSV exporteren",
            defaultextension=".csv",
            initialfile="onderdelen.csv",
            filetypes=(("CSV-bestanden", "*.csv"),),
        )
        if not path:
            return
        try:
            write_parts_csv(path, self.parts)
        except OSError as error:
            messagebox.showerror("CSV exporteren mislukt", str(error), parent=self.root)
            return
        self.status.set(f"Onderdelen geëxporteerd naar {path}")

    def _write_template(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="CSV-sjabloon opslaan",
            defaultextension=".csv",
            initialfile="onderdelen_sjabloon.csv",
            filetypes=(("CSV-bestanden", "*.csv"),),
        )
        if not path:
            return
        try:
            write_csv_template(path)
        except OSError as error:
            messagebox.showerror("CSV-sjabloon mislukt", str(error), parent=self.root)
            return
        self.status.set(f"CSV-sjabloon opgeslagen als {path}")

    def _calculate(self) -> None:
        output = filedialog.asksaveasfilename(
            parent=self.root,
            title="PDF-zaagplan opslaan",
            defaultextension=".pdf",
            initialfile="zaagplan.pdf",
            filetypes=(("PDF-bestanden", "*.pdf"),),
        )
        if not output:
            return
        try:
            kerf = _nonnegative_float(self.kerf.get(), "Zaagsnede")
            edge_margin = _nonnegative_float(self.edge_margin.get(), "Kantlijn rondom")
            goal = GOAL_LABELS[self.goal.get()]
            self.status.set("Zaagplan wordt berekend...")
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
            plan = optimize(
                self.parts,
                self.sheet_types,
                kerf=kerf,
                goal=goal,
                edge_margin=edge_margin,
            )
            write_pdf(plan, output)
        except (OSError, ValueError, KeyError) as error:
            self.status.set("Zaagplan mislukt")
            messagebox.showerror("Zaagplan maken mislukt", str(error), parent=self.root)
            return
        finally:
            self.root.configure(cursor="")

        self.last_plan = plan
        lines = [
            f"{plan.placed_parts} onderdelen op {len(plan.sheets)} platen en {plan.strip_count} stroken.",
            f"Totale benutting: {plan.utilization * 100:.1f}% | Rest- en zaagverlies: {plan.waste_area / 1_000_000:.3f} m².",
            f"Kantlijn rondom: {format_mm(plan.edge_margin)} mm | Totale plaatprijs: {format_price(plan.total_price)}.",
            "Zaagwijze: platenzaag - uitsluitend volledige kant-tot-kant snedes op het huidige werkstuk.",
        ]
        for sheet in plan.sheets[:6]:
            lines.append(
                f"Plaat {sheet.number}: {sheet.sheet_type.dimensions}, "
                f"{format_mm(sheet.sheet_type.thickness)} mm - {len(sheet.placements)} onderdelen - "
                f"{format_price(sheet.sheet_type.price)}."
            )
        if len(plan.sheets) > 6:
            lines.append(f"... en {len(plan.sheets) - 6} platen extra in de PDF.")
        self.summary.set("\n".join(lines))
        self.status.set(f"PDF opgeslagen als {output}")
        messagebox.showinfo("Zaagplan gereed", f"Het PDF-zaagplan is opgeslagen als:\n{output}", parent=self.root)


def main() -> None:
    root = tk.Tk()
    ZaagplanApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
