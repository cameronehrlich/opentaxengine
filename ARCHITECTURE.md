# OpenTaxEngine Architecture

## Design Principles

1. **Rules are data, not code.** Tax rules change every year. They should be expressed in a declarative format (YAML/JSON), not buried in application logic. Adding a new tax year or form should never require changing the engine.

2. **Every number has a provenance.** Every computed value must trace back to either a source data input or a published IRS rule. The system is an audit trail, not a black box.

3. **Forms are projections, not the model.** The internal computation model is a graph of tax concepts (income, deductions, credits, etc.). Forms are just views projected onto that model. The same data can fill federal 1120-S, state 100S, and Schedule K-1 simultaneously.

4. **Correctness over completeness.** It's better to handle 1 entity type perfectly than 5 poorly. Start with S-Corp (1120-S), the simplest business return.

5. **Offline-first.** No servers, no accounts, no data leaves your machine. CLI-first, web UI optional.

---

## System Overview

```
                                     +------------------+
                                     |   IRS Form Defs  |
                                     |  (YAML per form) |
                                     +--------+---------+
                                              |
+------------------+    +------------+    +---v-----------+    +----------------+
|   Data Sources   |--->|  Importer  |--->|  Computation  |--->|    Renderer    |
|  (Xero, QBO,CSV) |    |  (Adapter) |    |    Engine     |    | (PDF/XML/JSON) |
+------------------+    +------------+    +---+-----------+    +----------------+
                                              |
                                     +--------v---------+
                                     |   Audit Trail    |
                                     | (why each value) |
                                     +------------------+
```

---

## Layer 1: Form Definitions (The Rule Layer)

Each IRS form is defined as a YAML file describing its fields, types, and computation rules.

### Example: `forms/federal/1120s/2025.yaml`

```yaml
form:
  id: f1120s
  name: "U.S. Income Tax Return for an S Corporation"
  tax_year: 2025
  irs_pdf: "https://www.irs.gov/pub/irs-pdf/f1120s.pdf"
  instructions: "https://www.irs.gov/pub/irs-pdf/i1120s.pdf"

fields:
  line_1a:
    label: "Gross receipts or sales"
    type: currency
    source: input
    maps_to: "revenue.gross_receipts"

  line_1b:
    label: "Returns and allowances"
    type: currency
    source: input
    maps_to: "revenue.returns_and_allowances"

  line_1c:
    label: "Balance"
    type: currency
    source: computed
    formula: "line_1a - line_1b"

  line_2:
    label: "Cost of goods sold"
    type: currency
    source: input  # or computed from Form 1125-A
    maps_to: "cogs.total"

  line_3:
    label: "Gross profit"
    type: currency
    source: computed
    formula: "line_1c - line_2"

  # ...

  line_6:
    label: "Total income (loss)"
    type: currency
    source: computed
    formula: "line_3 + line_4 + line_5"

  line_12:
    label: "Taxes and licenses"
    type: currency
    source: input
    maps_to: "expenses.taxes_and_licenses"
    attachments:
      - type: statement
        label: "Taxes and Licenses Detail"
        items: "expenses.taxes_and_licenses.items[]"

  line_20:
    label: "Other deductions"
    type: currency
    source: computed
    formula: "sum(other_deductions)"
    attachments:
      - type: statement
        label: "Other Deductions Detail"
        items: "expenses.other_deductions.items[]"

  line_21:
    label: "Total deductions"
    type: currency
    source: computed
    formula: "sum(line_7..line_20)"

  line_22:
    label: "Ordinary business income (loss)"
    type: currency
    source: computed
    formula: "line_6 - line_21"

schedules:
  schedule_k:
    file: "schedules/k/2025.yaml"
    inputs:
      ordinary_income: "line_22"

  schedule_k1:
    file: "schedules/k1/2025.yaml"
    per: shareholder
    inputs:
      from_schedule_k: true

  schedule_l:
    file: "schedules/l/2025.yaml"
    label: "Balance Sheets per Books"
```

### Key Design Decisions

- **`source: input`** means the value comes from the user's financial data
- **`source: computed`** means it's derived from other fields via `formula`
- **`maps_to`** links input fields to a canonical data model (so Xero, QBO, and CSV all map to the same concepts)
- **`attachments`** define required supporting statements (like the "Taxes and Licenses" detail)
- **Formulas** use a simple expression language: arithmetic operators, `sum()`, `max()`, `min()`, `if()`

### Form Dependency Graph

Forms reference other forms:

```
1120-S
├── Schedule K (income/deduction allocation)
│   └── Schedule K-1 (per shareholder)
├── Schedule L (balance sheet)
├── Schedule M-1 (reconciliation)
├── Schedule M-2 (retained earnings)
├── Form 4562 (depreciation)
├── Form 1125-A (COGS) [if applicable]
└── Form 7203 (shareholder basis)

State: CA 100S
├── Schedule F (income/deductions with CA adjustments)
├── Schedule K-1 (CA version)
├── Schedule B (depreciation - CA differences)
└── Form 5806 (underpayment penalty)
```

---

## Layer 2: Data Model (The Canonical Ledger)

A normalized representation of business financial data that all importers produce and all forms consume.

```yaml
# Canonical data model - what every importer outputs
entity:
  name: "ACME CONSULTING"
  type: s_corp
  ein: "12-3456789"
  state_of_incorporation: CA
  address:
    street: "123 MAIN STREET"
    city: "ANYTOWN"
    state: CA
    zip: "90293"
  fiscal_year:
    start: "2025-01-01"
    end: "2025-12-31"
  officers:
    - name: "JANE DOE"
      title: "PRESIDENT"
      ssn: "***-**-****"  # encrypted at rest
      ownership_pct: 100.0
  business_activity_code: "541519"

revenue:
  gross_receipts: 27505.00
  returns_and_allowances: 0.00
  items:
    - category: "Sales"
      amount: 23617.81
    - category: "Service"
      amount: 3602.00
    - category: "Other Income"
      amount: 284.89
      # 234.33 other income + 50.56 miscellaneous

cogs:
  total: 0.00

expenses:
  taxes_and_licenses:
    total: 1023.00
    items:
      - description: "City of Los Angeles"
        amount: 223.00
      - description: "State Tax (CA FTB)"
        amount: 800.00
      # NOTE: Missing $204.86 County property tax!

  advertising:
    total: 4524.08

  other_deductions:
    total: 20040.00
    items:
      - description: "Bank Charges"
        amount: 181.00
      - description: "Dues and Subscriptions"
        amount: 6187.00
      - description: "Legal and Professional"
        amount: 9135.00
      - description: "Postage"
        amount: 122.00
      - description: "Telephone"
        amount: 4415.00

  depreciation:
    current_year: 1918.00
    schedule: # from Form 4562
      - description: "Computer Equipment"
        date_placed: "2017-07-01"
        cost: 3516.00
        method: "200DB"
        life: 5
        current_depreciation: 0.00
      # ... more assets
      - description: "Land"
        date_placed: "2018-07-01"
        cost: 910.00
        method: null  # land is not depreciated
        life: null
        current_depreciation: 0.00

balance_sheet:
  assets:
    cash: { boy: 0.00, eoy: 0.00 }
    depreciable_assets: { boy: 63765.00, eoy: 63765.00 }
    accumulated_depreciation: { boy: -59531.00, eoy: -61449.00 }
    land: { boy: 910.00, eoy: 910.00 }
    other_investments:
      - name: "SomeApp.com"
        boy: 0.00
        eoy: 0.00
      - name: "Side Project LLC"
        boy: 24997.00
        eoy: 24997.00
    total: { boy: 34367.00, eoy: 30566.00 }

shareholders:
  - name: "JANE DOE"
    ownership_pct: 100.0
    beginning_basis: 0.00  # computed on Form 7203
```

---

## Layer 3: Importers (Data Adapters)

Each accounting system gets an adapter that maps its chart of accounts to the canonical model.

### Planned Importers

| Source | Format | Priority |
|--------|--------|----------|
| Xero | API (OAuth2) | P0 - First |
| QuickBooks Online | API (OAuth2) | P1 |
| CSV/Spreadsheet | Manual mapping | P1 |
| Manual Entry | CLI prompts or YAML | P0 |
| Prior Year Return | PDF parsing | P2 |

### Xero Importer Example

```python
class XeroImporter:
    """Maps Xero chart of accounts to canonical data model."""

    # Xero account code -> canonical path
    ACCOUNT_MAP = {
        "4000": "revenue.items[category=Sales]",
        "4100": "revenue.items[category=Service]",
        "5000": "cogs.items[category=Cost of Goods Sold]",
        "5300": "cogs.items[category=Subcontractors]",
        "6000": "expenses.advertising",
        "6020": "expenses.other_deductions.items[description=Bank Charges]",
        "6155": "expenses.other_deductions.items[description=Dues and Subscriptions]",
        "6730": "expenses.taxes_and_licenses.items[description=Property Taxes]",
        # ...
    }

    def import_trial_balance(self, from_date, to_date) -> CanonicalLedger:
        """Pull trial balance from Xero API and map to canonical model."""
        ...
```

### Account Mapping Challenge

This is the hardest part of the importer layer. Every business organizes their chart of accounts differently. The system needs:

1. **Default mappings** for common accounting software
2. **Interactive mapping** for first-time setup ("What does account 6155 'Dues & Subscriptions' map to on the 1120-S?")
3. **Saved mappings** that persist across years
4. **Validation** — flag unmapped accounts that have balances

---

## Layer 4: Computation Engine

The core engine that resolves the dependency graph and computes all form values.

### How It Works

1. **Parse** all form YAML definitions into a dependency graph
2. **Determine** which forms are required for this entity type
3. **Load** the canonical data model (from importer)
4. **Resolve** inputs — map `maps_to` paths to actual values
5. **Compute** — topological sort the graph, evaluate formulas in order
6. **Validate** — run IRS business rules (reject criteria)
7. **Output** — populated form data ready for rendering

### Expression Language

Formulas use a minimal, safe expression language:

```
# Arithmetic
line_1c = line_1a - line_1b

# Sum of a range
line_21 = sum(line_7, line_8, line_9, ..., line_20)

# Conditional
line_X = if(line_3 > line_7, line_3 - line_7, 0)

# Reference to another form
schedule_k.line_1 = f1120s.line_22

# Per-shareholder allocation
schedule_k1.line_1 = schedule_k.line_1 * shareholder.ownership_pct / 100

# Rounding
line_X = round(line_Y, 0)  # whole dollars
```

### Validation Rules

IRS publishes "business rules" — conditions that cause e-file rejection. These are encoded as assertions:

```yaml
validations:
  - rule: "F1120S-001"
    description: "Total income must equal sum of lines 3-5"
    assert: "line_6 == line_3 + line_4 + line_5"
    severity: reject

  - rule: "F1120S-034"
    description: "S election date must be provided"
    assert: "entity.s_election_date != null"
    severity: reject

  - rule: "WARN-001"
    description: "Taxes and licenses seems low for a CA S-Corp"
    assert: "line_12 >= 800"
    severity: warning
    message: "CA minimum franchise tax is $800 — verify this is included"
```

---

## Layer 5: Renderers (Output)

### PDF Renderer

Uses `pdftk` or `pypdf` to fill official IRS PDF forms:

1. Download official PDF from IRS
2. Map computed values to PDF field names (from OpenTaxForms field extraction)
3. Fill and flatten

### XML Renderer (MeF e-file)

Generates IRS Modernized e-File XML using the published XSD schemas:

1. Map computed values to XML element paths
2. Validate against XSD
3. Package as MeF submission

**Note:** Actually transmitting to IRS requires being an approved e-file provider. This renderer produces the XML; transmission is a separate concern.

### JSON/YAML Renderer

Machine-readable output for programmatic consumption.

### Human-Readable Report

Markdown or text summary showing all computed values with their provenance:

```
Form 1120-S, Line 22: Ordinary business income = $1,918
  = Line 6 (Total income: $27,505)
    - Line 21 (Total deductions: $25,587)
      = Line 12 (Taxes and licenses: $1,023)
        Source: Xero accounts 6730, 6740
        - City of Los Angeles: $223.00
        - State Tax: $800.00
      + Line 16 (Advertising: $4,524)
        Source: Xero account 6000
      + Line 19 (Depreciation: $1,918)
        Source: Form 4562, Line 22
      + Line 20 (Other deductions: $20,040)
        Source: Statement 2
        ...
```

---

## Layer 6: Audit Trail

Every computed value stores:

```python
@dataclass
class ComputedValue:
    form: str           # "f1120s"
    field: str          # "line_22"
    value: Decimal      # 1918.00
    formula: str        # "line_6 - line_21"
    inputs: dict        # {"line_6": 27505.00, "line_21": 25587.00}
    source_accounts: list  # ["xero:4000", "xero:4100", ...]
    irs_reference: str  # "Instructions p.23: Subtract line 21 from line 6"
```

This makes it possible to:
- **Diff** against a CPA-prepared return (catch errors like the missing county property tax)
- **Explain** any number to the IRS if audited
- **Debug** when something doesn't match expected values

---

## Technology Choices

| Component | Choice | Rationale |
|-----------|--------|-----------|
| Language | Python 3.11+ | Ecosystem (pypdf, pdfforms), accessibility for contributors |
| Package manager | uv | Fast, modern |
| Form definitions | YAML | Human-readable, diffable, version-controllable |
| Expression engine | Custom (simple) | ~200 lines, safer than eval(), auditable |
| Data model | Pydantic | Validation, serialization, type safety |
| PDF filling | pypdf or pdftk | Both proven for IRS forms |
| XML generation | lxml | XSD validation support |
| Database | None (file-based) | No server dependencies; YAML/JSON in, PDF/XML out |
| CLI framework | Click | Same as xero-cli, proven |
| Testing | pytest | Standard |

---

## Entity Type Roadmap

### Phase 1: S-Corporation (Form 1120-S)
- Federal: 1120-S, Schedule K, K-1, K-2, K-3, L, M-1, M-2
- Federal supporting: 4562, 1125-A, 1125-E, 7203, 8879-CORP
- State: CA 100S, Schedule B, F, K-1, 5806, 8453-C
- Importer: Xero, manual YAML

### Phase 2: Partnership (Form 1065)
- Very similar structure to 1120-S
- Different allocation rules

### Phase 3: C-Corporation (Form 1120)
- Simpler in some ways (no K-1 pass-through)
- More complex in others (corporate tax computation)

### Phase 4: Sole Proprietor (Schedule C)
- Simplest business return
- Already partially covered by HabuTax/UsTaxes

### Phase 5: Additional States
- NY, TX, FL, WA, etc.
- State forms follow similar patterns with adjustments

---

## CLI Interface

```bash
# Initialize a new tax return
opentax init --entity-type s-corp --year 2025

# Import financial data
opentax import xero --year 2025
opentax import csv --file trial-balance.csv --mapping mappings/my-coa.yaml

# Review imported data
opentax review  # interactive review of mapped data

# Compute all forms
opentax compute

# Validate against IRS rules
opentax validate

# Show audit trail for any line
opentax explain f1120s.line_22

# Diff against a CPA-prepared return (PDF)
opentax diff --cpa-return path/to/cpa-return.pdf

# Render outputs
opentax render pdf --output ./output/
opentax render xml --output ./output/  # MeF format
opentax render report --output ./output/summary.md

# Full pipeline
opentax file --entity-type s-corp --year 2025 --source xero
```

---

## What Success Looks Like

For the v0.1 milestone:

1. Define Form 1120-S (all lines) + Schedule K + Schedule K-1 + Schedule L as YAML
2. Import a Xero trial balance via API
3. Compute all form values correctly
4. Fill the official IRS PDF
5. Produce an audit trail report
6. **Match a CPA-prepared return dollar-for-dollar** (using a real S-Corp return as the test case)

If the tool can reproduce what a CPA charges $900 to do, for a straightforward S-Corp, it works.

---

## Open Questions

1. **E-filing:** Should we pursue becoming an IRS-approved transmitter, or stay PDF/print-and-mail only?
2. **LLM-assisted rule generation:** Can we use an LLM to read IRS form instructions and generate the YAML definitions semi-automatically? (Likely yes — the instructions are structured enough.)
3. **Multi-year:** How to handle prior-year carryforwards (NOLs, depreciation schedules, basis tracking)?
4. **Liability:** What disclaimers/warnings are needed? Should the tool require human review before filing?
5. **Community model:** How to attract contributors for form definitions across entity types and states?
