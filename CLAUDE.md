# OpenTaxEngine

## What This Is
Open-source tax computation engine. YAML-driven form definitions, safe expression evaluator, audit trail for every computed value.

## Architecture
- **`opentaxengine/engine.py`** — Core: `TaxReturn`, `FormDef`, `FieldDef`, `evaluate()`, `Provenance`
- **`opentaxengine/cli.py`** — CLI: `compute`, `inspect`, `explain`, `list-fields`, `fill`
- **`opentaxengine/data_model.py`** — Canonical `TaxEntity` dataclass
- **`opentaxengine/pdf_filler.py`** — PDF form filling (pypdf + pdftk fallback)
- **`forms/federal/{1040,1065,1120s}/2025.yaml`** — Form definitions (rules as data)
- **`forms/federal/1040/pdf_mapping.yaml`** — Maps engine fields to IRS PDF field names
- **`examples/`** — Test cases with expected values in comments

## Supported Entity Types
- **S-Corp** (Form 1120-S) — verified against real CPA return
- **Partnership** (Form 1065) — verified against real CPA return
- **Individual** (Form 1040) — MFJ with full bracket computation, Schedule 2 (Additional Medicare, NIIT, SE tax), child tax credit, estimated payments, PDF filling.

## Commands
```bash
uv run opentax compute examples/sample_individual_2025.yaml        # Single filer
uv run opentax compute examples/sample_family_2025.yaml            # MFJ family
uv run opentax compute examples/thirty_seven_2025.yaml             # S-Corp return
uv run opentax compute examples/sample_individual_2025.yaml --explain  # With audit trail
uv run opentax fill examples/sample_individual_2025.yaml output.pdf    # Fill IRS PDF
uv run opentax inspect forms/federal/1040/2025.yaml                # Show form structure
uv run opentax explain examples/sample_individual_2025.yaml line_15    # Single field audit
uv run opentax list-fields path/to/irs-form.pdf                    # Extract PDF fields
```

## How Form Definitions Work
Each YAML form defines fields with `source: input` or `source: computed`. Computed fields have `formula:` expressions using safe arithmetic (`+`, `-`, `*`, `/`, `max()`, `min()`, `sum()`, `if()`, `round()`). The engine resolves dependencies via multi-pass evaluation.

## Adding New Forms
1. Create `forms/federal/{form_number}/2025.yaml`
2. Add entity type routing in `cli.py:_get_form_dirs()`
3. Create example input in `examples/`
4. Validate computed values against a known return
5. Optionally add `pdf_mapping.yaml` for PDF filling

## 1040 Form Notes
- Tax brackets computed as separate fields (`bracket_1` through `bracket_7`), summed into `line_16`
- Currently hardcoded to MFJ 2025 brackets — would need conditional fields for other filing statuses
- Schedule 2 items (Additional Medicare, NIIT, SE tax) are inputs, not auto-computed
- Qualified dividend preferential rate not yet implemented
- The `fill` command downloads blank IRS PDFs and fills them with computed values
- PDF field mapping is in `forms/federal/1040/pdf_mapping.yaml`

## Personal Tax Returns
If you have private example files, keep them outside the repo (e.g., in iCloud or a gitignored directory). The `examples/` directory should only contain anonymized test cases.

## Dependencies
Python 3.10+, click, pyyaml, pypdf, rich. Install: `uv sync`
