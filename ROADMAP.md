# OpenTaxEngine Roadmap

## Current State (v0.1)

Working computation engine with:
- Form 1040 (Individual, MFJ) — full bracket computation, PDF filling
- Form 1120-S (S-Corporation) — income, deductions, Schedule K
- Form 1065 (Partnership) — income, deductions, Schedule K
- Safe expression evaluator (no eval, supports +, -, *, /, if, max, min, sum, round)
- Full audit trail (provenance for every computed value)
- CLI with compute, inspect, explain, fill, list-fields commands

## Phase 1: Complete 1040 (Individual Return)

### Auto-compute Schedule 2 items
Currently Additional Medicare Tax, NIIT, and SE tax are manual inputs. These should be computed from wages, investment income, and SE income.
- [ ] Additional Medicare Tax: 0.9% on wages over $200K (single) / $250K (MFJ)
- [ ] NIIT: 3.8% on lesser of net investment income or MAGI over threshold
- [ ] Self-employment tax: 92.35% of SE income x 15.3%/2.9%
- [ ] Deductible half of SE tax (flows to Schedule 1 adjustments)

### Add Schedule D as a computed form
Capital gains are currently a single input (line 7). Schedule D should compute:
- [ ] Short-term gains/losses with wash sale adjustments
- [ ] Long-term gains/losses
- [ ] Section 1256 (60/40 split)
- [ ] Capital loss carryover from prior year
- [ ] Net capital gain/loss with $3,000 limitation
- [ ] New carryforward computation

### Qualified dividend rate
- [ ] Qualified Dividends and Capital Gain Tax Worksheet
- [ ] Preferential 0%/15%/20% rates for qualified dividends and LTCG

### Filing status support
- [ ] Single, MFJ, MFS, HoH, QSS bracket tables
- [ ] Conditional standard deduction based on filing status
- [ ] Filing-status-aware thresholds (AMT, credits, phaseouts)

### Schedule 1 as a computed form
- [ ] Part I: Additional income (state refunds, business income, Sch E totals)
- [ ] Part II: Adjustments (HSA, SE tax deduction, student loan interest)

### Schedule A (Itemized Deductions)
- [ ] SALT cap ($10,000)
- [ ] Mortgage interest limitation
- [ ] Charitable contributions
- [ ] Standard vs. itemized comparison

### AMT (Form 6251)
- [ ] AMT preference items (ISO exercise spread, etc.)
- [ ] AMT exemption and phaseout
- [ ] Tentative minimum tax vs. regular tax comparison

## Phase 2: State Returns

### California Form 540
- [ ] CA tax brackets
- [ ] CA adjustments (federal/state differences)
- [ ] CA credits (renter's credit, etc.)
- [ ] CA Schedule CA (federal adjustments)
- [ ] PDF mapping and filling

### Other high-population states
- [ ] New York (IT-201)
- [ ] Texas (no income tax, but franchise tax for businesses)
- [ ] Florida (no income tax)

## Phase 3: Business Returns

### Complete 1120-S
- [ ] Schedule K full line-by-line
- [ ] K-1 generation per shareholder
- [ ] Balance sheet (Schedule L)
- [ ] Reconciliation (Schedule M-1/M-2)
- [ ] Form 7203 (Shareholder Basis)
- [ ] PDF mapping and filling

### Complete 1065
- [ ] Schedule K full line-by-line
- [ ] K-1 generation per partner (with allocation percentages)
- [ ] Balance sheet (Schedule L)
- [ ] PDF mapping and filling

### Form 1120 (C-Corporation)
- [ ] Form definition
- [ ] Corporate tax rate computation
- [ ] Schedule J (tax computation)

## Phase 4: Data Import

### Accounting system importers
- [ ] CSV import (universal format)
- [ ] Xero API adapter
- [ ] QuickBooks API adapter
- [ ] Wave adapter
- [ ] Chart of accounts mapping

### Document extraction
- [ ] W-2 PDF parsing
- [ ] 1099 PDF parsing
- [ ] K-1 PDF parsing
- [ ] Brokerage 1099 consolidated statement parsing

## Phase 5: Validation & E-Filing

### IRS business rules
- [ ] Parse IRS Modernized e-File (MeF) business rules
- [ ] Pre-submission validation
- [ ] Error/warning reporting

### E-filing (MeF XML)
- [ ] Generate MeF-compliant XML
- [ ] Schema validation
- [ ] Integration with IRS e-file system (transmitter partnership)

## Contributing

Contributions welcome. The best way to contribute:

1. **Add a new form definition** — Pick an IRS form, read the instructions, create the YAML
2. **Add a PDF mapping** — Use `list-fields` to map IRS PDF fields, create a mapping YAML
3. **Add computed logic** — Convert manual inputs into computed fields (e.g., Schedule 2 taxes)
4. **Add examples** — Create anonymized test cases that exercise different scenarios
5. **Add state forms** — Pick your state, define the form YAML
6. **Add importers** — Parse W-2s, 1099s, or connect to accounting APIs

### How to add a new form

```bash
# 1. Create the form definition
forms/federal/{form_number}/2025.yaml

# 2. Add entity type routing in cli.py:_get_form_dirs()

# 3. Create an example with expected values
examples/sample_{scenario}_2025.yaml

# 4. Run and validate
uv run opentax compute examples/sample_{scenario}_2025.yaml --explain

# 5. Optionally add PDF mapping
forms/federal/{form_number}/pdf_mapping.yaml
```

### Expression language

Formulas support: `+`, `-`, `*`, `/`, `max()`, `min()`, `sum()`, `if(cond, then, else)`, `round(x, n)`

Conditions support: `>`, `<`, `>=`, `<=`, `==`, `!=`

Field references: `line_1a`, `bracket_1`, etc.
