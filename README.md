# OpenTaxEngine

An open-source tax computation engine for US tax returns — personal, S-Corp, partnership, and more.

**Status:** Working engine with Form 1040, 1120-S, and 1065 support. Computes returns, provides full audit trails, and fills official IRS PDFs.

## Quick Start

```bash
# Install
git clone https://github.com/cameronehrlich/opentaxengine.git
cd opentaxengine
uv sync  # or: pip install -e .

# Compute a return
uv run opentax compute examples/sample_individual_2025.yaml

# Compute with full audit trail
uv run opentax compute examples/sample_individual_2025.yaml --explain

# Fill the official IRS PDF
uv run opentax fill examples/sample_individual_2025.yaml my_1040.pdf
```

## What It Does

1. **Computes** every line of a tax return from YAML-defined rules
2. **Fills** official IRS PDF forms with computed values
3. **Explains** every number with a full audit trail (formula + inputs)
4. **Supports** multiple entity types: Individual (1040), S-Corp (1120-S), Partnership (1065)

```
$ uv run opentax compute examples/sample_individual_2025.yaml

            U.S. Individual Income Tax Return (f1040)
┏━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━┓
┃ Line       ┃ Description                      ┃   Amount ┃
┡━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━┩
│ line_1a    │ Wages, salaries, tips (W-2 box 1)│  $85,000 │
│ line_9     │ Total income                     │  $85,650 │
│ line_11    │ Adjusted gross income (AGI)      │  $82,650 │
│ line_15    │ Taxable income                   │  $66,950 │
│ line_16    │ Tax (computed from brackets)      │  $10,198 │
│ line_24    │ Total tax                        │  $10,198 │
│ line_33    │ Total payments                   │  $12,000 │
│ line_34    │ Overpayment (refund)             │   $1,802 │
└────────────┴──────────────────────────────────┴──────────┘
```

## How It Works

Tax forms are defined as YAML files with **rules as data**:

```yaml
fields:
  line_9:
    label: "Total income"
    source: computed
    formula: "line_1a + line_2b + line_3b + line_4b + line_5b + line_6b + line_7 + line_8"

  line_15:
    label: "Taxable income"
    source: computed
    formula: "max(line_11 - line_14, 0)"

  bracket_1:
    label: "10% bracket"
    source: computed
    formula: "min(line_15, 23850) * 0.10"
```

Your specific numbers go in a separate YAML input file. The engine resolves all dependencies, computes every field, and records provenance for each value.

### Audit Trail

Every computed value knows exactly where it came from:

```
$ uv run opentax explain examples/sample_individual_2025.yaml line_15

line_15 = 66950
  formula: max(line_11 - line_14, 0)
    line_11 = 82650
    line_14 = 15700
```

### PDF Filling

The `fill` command downloads the blank IRS PDF and fills it with your computed values:

```bash
uv run opentax fill examples/sample_individual_2025.yaml output.pdf
# Filled PDF saved to output.pdf (26 fields filled)
```

## Supported Forms

| Form | Entity Type | Status |
|------|------------|--------|
| **1040** | Individual (Single, MFJ) | Full bracket computation, Schedule 2, credits, PDF filling |
| **1120-S** | S-Corporation | Income, deductions, Schedule K. Verified against CPA return |
| **1065** | Partnership | Income, deductions, Schedule K. Verified against CPA return |

## Project Structure

```
opentaxengine/
  engine.py          # Core: TaxReturn, FormDef, evaluate(), Provenance
  cli.py             # CLI: compute, inspect, explain, fill, list-fields
  pdf_filler.py      # PDF form filling (pypdf)
forms/
  federal/
    1040/2025.yaml   # Form 1040 definition (MFJ brackets, all lines)
    1040/pdf_mapping.yaml  # Maps engine fields -> IRS PDF field names
    1065/2025.yaml   # Form 1065 definition
    1120s/2025.yaml  # Form 1120-S definition
examples/
  sample_individual_2025.yaml  # Single filer example
  sample_family_2025.yaml      # MFJ family example
  thirty_seven_2025.yaml       # S-Corp example
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `compute <input.yaml>` | Compute a return and display results |
| `compute <input.yaml> --explain` | Include full audit trail |
| `fill <input.yaml> <output.pdf>` | Compute and fill the official IRS PDF |
| `inspect <form.yaml>` | Show a form's fields and rules |
| `explain <input.yaml> <field>` | Explain one specific field's computation |
| `list-fields <form.pdf>` | List fillable fields in an IRS PDF |

## The Problem

There is no open-source tool that can prepare a complete US tax return with audit trail and PDF output. Every existing project is either personal-only, schema-only, or policy-analysis-only.

Small business owners pay $500-2000+/year for CPAs to do work that is fundamentally mechanical: read financial data, apply published rules, fill in forms. The rules are public. The forms are public. The math is arithmetic.

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the full development roadmap and contribution opportunities.

**Next priorities:**
- Auto-compute Schedule 2 items (Additional Medicare, NIIT, SE tax) from inputs
- Add Schedule D (capital gains) as a full computed form
- Add California Form 540 (state return)
- Qualified dividend preferential rate computation
- Filing-status-aware bracket selection (currently MFJ only)
- Import from CSV/Xero/QuickBooks

## Prior Art

| Project | What It Does | Limitation |
|---------|-------------|------------|
| [HabuTax](https://github.com/habutax/habutax) | Extensible tax solver (Python) | Personal returns only |
| [UsTaxes](https://github.com/ustaxes/UsTaxes) | Web-based tax filing | Personal returns only |
| [IRS Direct File](https://github.com/IRS-Public/direct-file) | IRS's own free filing tool | Simple 1040 only |
| [PolicyEngine US](https://github.com/PolicyEngine/policyengine-us) | Full US tax rules engine | Policy analysis, not form-filling |
| [OpenTaxForms](https://github.com/jsaponara/opentaxforms) | Parses IRS PDFs into field maps | No computation engine |
| [OpenTaxSolver](https://opentaxsolver.sourceforge.net/) | Desktop tax calculator | Personal returns only |

## Requirements

- Python 3.10+
- Dependencies: click, pyyaml, pypdf, rich
- Install: `uv sync` or `pip install -e .`

## License

MIT
