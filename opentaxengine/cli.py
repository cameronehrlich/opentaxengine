"""
CLI interface for OpenTaxEngine.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import click
import yaml
from rich.console import Console
from rich.table import Table

from .engine import TaxReturn

console = Console()
FORMS_DIR = Path(__file__).parent.parent / "forms"


@click.group()
def cli():
    """OpenTaxEngine — open-source tax computation for US returns."""
    pass


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--forms", type=click.Path(exists=True), default=None,
              help="Path to form definitions directory")
@click.option("--explain", is_flag=True, help="Show audit trail for all computed values")
def compute(input_file: str, forms: str | None, explain: bool):
    """Compute a tax return from a YAML input file."""
    input_path = Path(input_file)
    forms_path = Path(forms) if forms else FORMS_DIR

    # Load input data
    data = yaml.safe_load(input_path.read_text())
    entity_type = data.get("entity", {}).get("entity_type", "")
    tax_year = data.get("entity", {}).get("tax_year", 2025)

    # Determine which forms to load based on entity type
    form_dirs = _get_form_dirs(entity_type, tax_year, forms_path)

    # Build the return
    ret = TaxReturn()
    for fd in form_dirs:
        ret.load_forms_dir(fd)

    # Flatten inputs
    inputs = data.get("inputs", {})
    for k, v in inputs.items():
        ret.set_input(k, v, source=f"yaml:{input_path.name}")

    # Compute
    context = ret.compute()

    # Display results
    for form_id, form_def in ret.forms.items():
        table = Table(title=f"{form_def.name} ({form_id})")
        table.add_column("Line", style="cyan", width=12)
        table.add_column("Description", style="white", width=50)
        table.add_column("Amount", style="green", justify="right", width=15)

        for field_id, field_def in form_def.fields.items():
            full_key = f"{form_id}.{field_id}"
            value = context.get(full_key, context.get(field_id, Decimal("0")))
            if value != 0 or field_def.source == "computed":
                formatted = f"${value:,.0f}" if field_def.type == "currency" else str(value)
                table.add_row(field_id, field_def.label, formatted)

        console.print(table)
        console.print()

    if explain:
        console.print("\n[bold]Audit Trail[/bold]\n")
        console.print(ret.explain_all())


@cli.command()
@click.argument("form_path", type=click.Path(exists=True))
def inspect(form_path: str):
    """Inspect a form definition — show all fields and their rules."""
    from .engine import FormDef
    form_def = FormDef.from_yaml(Path(form_path))

    table = Table(title=f"{form_def.name} ({form_def.id}) — {form_def.tax_year}")
    table.add_column("Field", style="cyan", width=12)
    table.add_column("Label", width=45)
    table.add_column("Source", style="yellow", width=10)
    table.add_column("Formula / Maps To", style="dim", width=40)

    for field_id, field_def in form_def.fields.items():
        ref = field_def.formula or field_def.maps_to or ""
        table.add_row(field_id, field_def.label, field_def.source, ref)

    console.print(table)


@cli.command("list-fields")
@click.argument("pdf_path", type=click.Path(exists=True))
def list_fields(pdf_path: str):
    """List all fillable fields in a PDF form (for building field mappings)."""
    from .pdf_filler import list_pdf_fields
    fields = list_pdf_fields(Path(pdf_path))

    if not fields:
        console.print("[yellow]No fillable fields found in this PDF.[/yellow]")
        console.print("The PDF may use XFA forms — try pdftk instead:")
        console.print(f"  pdftk {pdf_path} dump_data_fields")
        return

    table = Table(title=f"PDF Fields: {pdf_path}")
    table.add_column("Field Name", style="cyan")
    table.add_column("Type", style="yellow")
    table.add_column("Current Value", style="dim")

    for name, info in sorted(fields.items()):
        table.add_row(name, str(info.get("type", "")), str(info.get("value", "")))

    console.print(table)
    console.print(f"\n[dim]{len(fields)} fields found[/dim]")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.argument("field")
@click.option("--forms", type=click.Path(exists=True), default=None)
def explain(input_file: str, field: str, forms: str | None):
    """Explain how a specific field value was computed."""
    input_path = Path(input_file)
    forms_path = Path(forms) if forms else FORMS_DIR

    data = yaml.safe_load(input_path.read_text())
    entity_type = data.get("entity", {}).get("entity_type", "")
    tax_year = data.get("entity", {}).get("tax_year", 2025)

    form_dirs = _get_form_dirs(entity_type, tax_year, forms_path)

    ret = TaxReturn()
    for fd in form_dirs:
        ret.load_forms_dir(fd)

    inputs = data.get("inputs", {})
    for k, v in inputs.items():
        ret.set_input(k, v, source=f"yaml:{input_path.name}")

    ret.compute()
    console.print(ret.explain(field))


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.argument("output_pdf", type=click.Path())
@click.option("--pdf-source", type=click.Path(exists=True), default=None,
              help="Path to blank IRS PDF form (downloads if not provided)")
@click.option("--mapping", type=click.Path(exists=True), default=None,
              help="Path to PDF field mapping YAML")
@click.option("--forms", type=click.Path(exists=True), default=None)
def fill(input_file: str, output_pdf: str, pdf_source: str | None,
         mapping: str | None, forms: str | None):
    """Compute a return and fill the official IRS PDF form."""
    import urllib.request
    from .pdf_filler import fill_pdf

    input_path = Path(input_file)
    output_path = Path(output_pdf)
    forms_path = Path(forms) if forms else FORMS_DIR

    # Load and compute
    data = yaml.safe_load(input_path.read_text())
    entity_type = data.get("entity", {}).get("entity_type", "")
    entity_info = data.get("entity", {})
    tax_year = data.get("entity", {}).get("tax_year", 2025)

    form_dirs = _get_form_dirs(entity_type, tax_year, forms_path)
    ret = TaxReturn()
    for fd in form_dirs:
        ret.load_forms_dir(fd)

    inputs = data.get("inputs", {})
    for k, v in inputs.items():
        ret.set_input(k, v, source=f"yaml:{input_path.name}")

    context = ret.compute()

    # Load PDF field mapping
    if mapping:
        mapping_path = Path(mapping)
    else:
        # Auto-detect mapping based on entity type
        mapping_path = _find_mapping(entity_type, tax_year, forms_path)

    if not mapping_path or not mapping_path.exists():
        console.print("[red]No PDF mapping found. Use --mapping to specify one.[/red]")
        raise SystemExit(1)

    mapping_data = yaml.safe_load(mapping_path.read_text())

    # Get or download the blank PDF
    if pdf_source:
        pdf_path = Path(pdf_source)
    else:
        pdf_url = mapping_data.get("pdf_source", "")
        if not pdf_url:
            console.print("[red]No pdf_source in mapping and no --pdf-source provided.[/red]")
            raise SystemExit(1)
        pdf_path = Path(f"/tmp/opentax_{mapping_path.stem}.pdf")
        if not pdf_path.exists():
            console.print(f"[dim]Downloading {pdf_url}...[/dim]")
            urllib.request.urlretrieve(pdf_url, str(pdf_path))

    # Build the PDF field values from computed context + entity info
    prefix_p1 = mapping_data.get("prefix_page1", "topmostSubform[0].Page1[0]")
    prefix_p2 = mapping_data.get("prefix_page2", "topmostSubform[0].Page2[0]")

    pdf_values = {}

    def _set(pdf_field: str, value, page: int = 1):
        prefix = prefix_p1 if page == 1 else prefix_p2
        full_name = f"{prefix}.{pdf_field}[0]"
        pdf_values[full_name] = str(value)

    def _fmt_dollars(val) -> str:
        """Format a decimal as dollar amount for IRS forms (no $ sign, commas)."""
        d = Decimal(str(val))
        rounded = int(d.quantize(Decimal("1")))
        if rounded < 0:
            return f"({abs(rounded):,})"
        return f"{rounded:,}" if rounded != 0 else ""

    # Fill header from entity info
    name = entity_info.get("name", "")
    if "," in name:
        parts = name.split(",", 1)
        last = parts[0].strip()
        first = parts[1].strip()
    elif " AND " in name.upper():
        # "FIRST AND SPOUSE" pattern — extract first taxpayer name
        first = name.split(" AND ")[0].strip()
        last = first.rsplit(" ", 1)[0] if " " in first else first
    else:
        parts = name.rsplit(" ", 1)
        first = parts[0] if len(parts) > 1 else name
        last = parts[1] if len(parts) > 1 else ""

    header = mapping_data.get("header", {})
    # Fill header fields from entity info if available
    if entity_info.get("taxpayer_first_name"):
        _set(header.get("taxpayer_first_name", ""), entity_info["taxpayer_first_name"])
    if entity_info.get("taxpayer_last_name"):
        _set(header.get("taxpayer_last_name", ""), entity_info["taxpayer_last_name"])
    if entity_info.get("spouse_first_name"):
        _set(header.get("spouse_first_name", ""), entity_info["spouse_first_name"])
    if entity_info.get("spouse_last_name"):
        _set(header.get("spouse_last_name", ""), entity_info["spouse_last_name"])
    if entity_info.get("address"):
        _set(header.get("address_street", ""), entity_info["address"])
    if entity_info.get("city"):
        _set(header.get("address_city", ""), entity_info["city"])
    if entity_info.get("state_code"):
        _set(header.get("address_state", ""), entity_info["state_code"])
    if entity_info.get("zip"):
        _set(header.get("address_zip", ""), entity_info["zip"])

    # Fill dependents
    dep_fields = mapping_data.get("dependents", {})
    for dep in entity_info.get("dependents", []):
        if dep.get("first_name") and dep_fields.get("dep1_first_name"):
            _set(dep_fields["dep1_first_name"], dep["first_name"])
        if dep.get("last_name") and dep_fields.get("dep1_last_name"):
            _set(dep_fields["dep1_last_name"], dep["last_name"])
        if dep.get("relationship") and dep_fields.get("dep1_relationship"):
            _set(dep_fields["dep1_relationship"], dep["relationship"])
        break  # Only first dependent for now

    # Fill income lines
    income_map = mapping_data.get("income", {})
    for engine_field, pdf_field in income_map.items():
        val = context.get(f"f1040.{engine_field}", context.get(engine_field, Decimal("0")))
        formatted = _fmt_dollars(val)
        if formatted:
            _set(pdf_field, formatted)

    # For 1040, line_1z = line_1a (since we don't have sub-wage items)
    if "line_1z" in income_map:
        val = context.get("f1040.line_1a", context.get("line_1a", Decimal("0")))
        formatted = _fmt_dollars(val)
        if formatted:
            _set(income_map["line_1z"], formatted)

    # Fill tax/credits (page 2)
    tax_map = mapping_data.get("tax_credits", {})
    for engine_field, pdf_field in tax_map.items():
        val = context.get(f"f1040.{engine_field.replace('line_11b', 'line_11')}",
                         context.get(engine_field, Decimal("0")))
        # line_11b on PDF = line_11 (AGI) in engine
        if engine_field == "line_11b":
            val = context.get("f1040.line_11", context.get("line_11", Decimal("0")))
        elif engine_field == "line_12":
            val = context.get("f1040.line_12", context.get("line_12", Decimal("0")))
        elif engine_field == "line_14":
            val = context.get("f1040.line_14", context.get("line_14", Decimal("0")))
        else:
            val = context.get(f"f1040.{engine_field}", context.get(engine_field, Decimal("0")))
        formatted = _fmt_dollars(val)
        if formatted:
            _set(pdf_field, formatted, page=2)

    # Fill payments (page 2)
    pay_map = mapping_data.get("payments", {})
    for engine_field, pdf_field in pay_map.items():
        val = context.get(f"f1040.{engine_field}", context.get(engine_field, Decimal("0")))
        formatted = _fmt_dollars(val)
        if formatted:
            _set(pdf_field, formatted, page=2)

    # Fill result (page 2)
    result_map = mapping_data.get("result", {})
    for engine_field, pdf_field in result_map.items():
        val = context.get(f"f1040.{engine_field}", context.get(engine_field, Decimal("0")))
        formatted = _fmt_dollars(val)
        if formatted:
            _set(pdf_field, formatted, page=2)

    # Fill the PDF
    filled = fill_pdf(pdf_path, output_path, pdf_values, flatten=False)
    console.print(f"[green]Filled PDF saved to {filled}[/green]")
    console.print(f"[dim]{len(pdf_values)} fields filled[/dim]")


def _find_mapping(entity_type: str, tax_year: int, base: Path) -> Path | None:
    """Find a PDF mapping file for the given entity type."""
    if entity_type in ("individual", "single", "mfj", "mfs", "hoh"):
        p = base / "federal" / "1040" / "pdf_mapping.yaml"
        if p.exists():
            return p
    elif entity_type == "partnership":
        p = base / "federal" / "1065" / "pdf_mapping.yaml"
        if p.exists():
            return p
    elif entity_type == "s_corp":
        p = base / "federal" / "1120s" / "pdf_mapping.yaml"
        if p.exists():
            return p
    return None


def _get_form_dirs(entity_type: str, tax_year: int, base: Path) -> list[Path]:
    """Determine which form directories to load based on entity type."""
    dirs = []

    if entity_type == "s_corp":
        d = base / "federal" / "1120s"
        if d.exists():
            dirs.append(d)
    elif entity_type in ("individual", "single", "mfj", "mfs", "hoh"):
        d = base / "federal" / "1040"
        if d.exists():
            dirs.append(d)
    elif entity_type == "partnership":
        d = base / "federal" / "1065"
        if d.exists():
            dirs.append(d)
    elif entity_type == "c_corp":
        d = base / "federal" / "1120"
        if d.exists():
            dirs.append(d)
    else:
        # Load everything
        for d in base.rglob("*"):
            if d.is_dir() and list(d.glob("*.yaml")):
                dirs.append(d)

    # Also load state forms if available
    state_dir = base / "state"
    if state_dir.exists():
        for d in state_dir.rglob("*"):
            if d.is_dir() and list(d.glob("*.yaml")):
                dirs.append(d)

    return dirs
