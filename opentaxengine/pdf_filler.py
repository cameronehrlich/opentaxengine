"""
PDF form filler. Takes computed values and fills official IRS PDF forms.
"""
from __future__ import annotations

import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter


def list_pdf_fields(pdf_path: Path) -> dict[str, Any]:
    """Extract all fillable field names from a PDF form."""
    reader = PdfReader(str(pdf_path))
    fields = {}
    if reader.get_fields():
        for name, field in reader.get_fields().items():
            fields[name] = {
                "type": field.get("/FT", ""),
                "value": field.get("/V", ""),
                "options": field.get("/Opt", []),
            }
    return fields


def fill_pdf(pdf_path: Path, output_path: Path, field_values: dict[str, str],
             flatten: bool = True) -> Path:
    """
    Fill a PDF form with the given values and save.

    Args:
        pdf_path: Path to the source PDF form
        output_path: Where to save the filled PDF
        field_values: Mapping of PDF field name -> value string
        flatten: If True, flatten the form (no longer editable)
    """
    reader = PdfReader(str(pdf_path))
    writer = PdfWriter()
    writer.append(reader)

    # Fill fields across all pages
    for page_num in range(len(writer.pages)):
        writer.update_page_form_field_values(
            writer.pages[page_num],
            field_values,
        )

    if flatten:
        # Set fields as read-only
        for page in writer.pages:
            if "/Annots" in page:
                for annot in page["/Annots"]:
                    annot_obj = annot.get_object()
                    if annot_obj.get("/FT") == "/Tx":
                        annot_obj.update({"/Ff": 1})  # read-only flag

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as f:
        writer.write(f)

    return output_path


def fill_pdf_pdftk(pdf_path: Path, output_path: Path, field_values: dict[str, str],
                    flatten: bool = True) -> Path:
    """
    Fill a PDF form using pdftk (fallback if pypdf has issues with XFA forms).
    Requires pdftk to be installed.
    """
    # Generate FDF data
    fdf_lines = ["%FDF-1.2\n1 0 obj\n<< /FDF << /Fields ["]
    for name, value in field_values.items():
        escaped_name = name.replace("(", "\\(").replace(")", "\\)")
        escaped_value = str(value).replace("(", "\\(").replace(")", "\\)")
        fdf_lines.append(f"<< /T ({escaped_name}) /V ({escaped_value}) >>")
    fdf_lines.append("] >> >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF")
    fdf_content = "\n".join(fdf_lines)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(suffix=".fdf", mode="w", delete=False) as f:
        f.write(fdf_content)
        fdf_path = f.name

    cmd = ["pdftk", str(pdf_path), "fill_form", fdf_path, "output", str(output_path)]
    if flatten:
        cmd.append("flatten")

    subprocess.run(cmd, check=True)
    Path(fdf_path).unlink()
    return output_path
