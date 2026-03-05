"""
Core computation engine. Loads form definitions, resolves the dependency graph,
and computes all field values.
"""
from __future__ import annotations

import operator
import re
from decimal import Decimal, ROUND_HALF_UP
from dataclasses import dataclass, field as datafield
from pathlib import Path
from typing import Any

import yaml


# ---------------------------------------------------------------------------
# Provenance — every computed value knows where it came from
# ---------------------------------------------------------------------------

@dataclass
class Provenance:
    """Audit trail for a single computed value."""
    form_id: str
    field_id: str
    value: Decimal
    formula: str | None = None
    inputs: dict[str, Decimal] = datafield(default_factory=dict)
    source: str | None = None  # e.g. "xero:6730" or "manual"
    note: str | None = None


# ---------------------------------------------------------------------------
# Expression evaluator — safe, no eval()
# ---------------------------------------------------------------------------

_OPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}


def _tokenize(expr: str) -> list[str]:
    """Split an expression into tokens, handling negative numbers."""
    return re.findall(r"[a-zA-Z_][\w.]*|[\d.]+|[+\-*/(),]", expr)


def evaluate(expr: str, context: dict[str, Decimal]) -> Decimal:
    """
    Evaluate a simple expression against a context of named values.

    Supports:
      - Field references: line_1a, schedule_k.line_1
      - Arithmetic: +, -, *, /
      - Functions: sum(...), max(...), min(...), if(cond, a, b), round(x, n)
      - Numeric literals: 100, 0.5
      - Comparisons in if(): >, <, >=, <=, ==, !=

    NOT a general-purpose expression language. Deliberately limited.
    """
    expr = expr.strip()

    # Handle sum(a, b, c, ...) — also sum(line_7..line_20)
    sum_match = re.match(r"^sum\((.+)\)$", expr)
    if sum_match:
        inner = sum_match.group(1).strip()
        # Range syntax: sum(line_7..line_20)
        range_match = re.match(r"(\w+)_(\d+)\.\.(\w+)_(\d+)", inner)
        if range_match:
            prefix_a, start, prefix_b, end = range_match.groups()
            total = Decimal("0")
            for i in range(int(start), int(end) + 1):
                key = f"{prefix_a}_{i}"
                total += context.get(key, Decimal("0"))
            return total
        # Comma-separated
        parts = _split_args(inner)
        return sum(evaluate(p, context) for p in parts)

    # Handle max(a, b)
    max_match = re.match(r"^max\((.+)\)$", expr)
    if max_match:
        parts = _split_args(max_match.group(1))
        return max(evaluate(p, context) for p in parts)

    # Handle min(a, b)
    min_match = re.match(r"^min\((.+)\)$", expr)
    if min_match:
        parts = _split_args(min_match.group(1))
        return min(evaluate(p, context) for p in parts)

    # Handle round(x, n)
    round_match = re.match(r"^round\((.+)\)$", expr)
    if round_match:
        parts = _split_args(round_match.group(1))
        val = evaluate(parts[0], context)
        places = int(evaluate(parts[1], context))
        quant = Decimal(10) ** -places
        return val.quantize(quant, rounding=ROUND_HALF_UP)

    # Handle if(cond, then, else)
    if_match = re.match(r"^if\((.+)\)$", expr)
    if if_match:
        parts = _split_args(if_match.group(1))
        if len(parts) != 3:
            raise ValueError(f"if() requires 3 args, got {len(parts)}: {expr}")
        cond_val = _eval_condition(parts[0].strip(), context)
        return evaluate(parts[1], context) if cond_val else evaluate(parts[2], context)

    # Simple arithmetic: walk left to right respecting * / before + -
    return _eval_arithmetic(expr, context)


def _split_args(s: str) -> list[str]:
    """Split on commas, respecting nested parentheses."""
    depth = 0
    parts = []
    current = []
    for ch in s:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        parts.append("".join(current).strip())
    return parts


def _eval_condition(cond: str, context: dict[str, Decimal]) -> bool:
    """Evaluate a simple comparison: a > b, a == b, etc."""
    for op_str, op_fn in [(">=", operator.ge), ("<=", operator.le),
                           ("!=", operator.ne), ("==", operator.eq),
                           (">", operator.gt), ("<", operator.lt)]:
        if op_str in cond:
            left, right = cond.split(op_str, 1)
            return op_fn(evaluate(left.strip(), context),
                         evaluate(right.strip(), context))
    raise ValueError(f"Cannot parse condition: {cond}")


def _eval_arithmetic(expr: str, context: dict[str, Decimal]) -> Decimal:
    """Evaluate arithmetic with correct precedence (* / before + -)."""
    # First pass: split on + and - (not inside parens)
    terms = _split_on_additive(expr)
    if len(terms) > 1:
        result = Decimal("0")
        for op, term in terms:
            val = _eval_arithmetic(term, context)
            if op == "-":
                result -= val
            else:
                result += val
        return result

    # Second pass: split on * and /
    factors = _split_on_multiplicative(expr)
    if len(factors) > 1:
        result = _resolve_atom(factors[0][1], context)
        for op, factor in factors[1:]:
            val = _resolve_atom(factor, context)
            result = _OPS[op](result, val)
        return result

    return _resolve_atom(expr.strip(), context)


def _split_on_additive(expr: str) -> list[tuple[str, str]]:
    """Split expression on + and - at top level."""
    depth = 0
    parts = []
    current = []
    current_op = "+"
    for i, ch in enumerate(expr):
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch in "+-" and depth == 0 and i > 0 and current:
            parts.append((current_op, "".join(current).strip()))
            current = []
            current_op = ch
        else:
            current.append(ch)
    if current:
        parts.append((current_op, "".join(current).strip()))
    return parts


def _split_on_multiplicative(expr: str) -> list[tuple[str, str]]:
    """Split expression on * and / at top level."""
    depth = 0
    parts = []
    current = []
    current_op = "*"
    for i, ch in enumerate(expr):
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch in "*/" and depth == 0:
            parts.append((current_op, "".join(current).strip()))
            current = []
            current_op = ch
        else:
            current.append(ch)
    if current:
        parts.append((current_op, "".join(current).strip()))
    return parts if len(parts) > 1 else [("+", expr.strip())]


def _resolve_atom(token: str, context: dict[str, Decimal]) -> Decimal:
    """Resolve a single token — either a number or a field reference."""
    token = token.strip()
    if not token:
        return Decimal("0")

    # Parenthesized expression
    if token.startswith("(") and token.endswith(")"):
        return evaluate(token[1:-1], context)

    # Function call — delegate back
    if "(" in token:
        return evaluate(token, context)

    # Numeric literal
    try:
        return Decimal(token)
    except Exception:
        pass

    # Field reference
    if token in context:
        return context[token]

    # Try without dots (form.field -> form_field)
    alt = token.replace(".", "_")
    if alt in context:
        return context[alt]

    # Unknown field — default to 0 (common for optional lines)
    return Decimal("0")


# ---------------------------------------------------------------------------
# Form definition loader
# ---------------------------------------------------------------------------

@dataclass
class FieldDef:
    """Definition of a single field on a tax form."""
    id: str
    label: str
    type: str = "currency"
    source: str = "input"        # "input", "computed", "constant"
    formula: str | None = None
    maps_to: str | None = None   # path in canonical data model
    default: Decimal = Decimal("0")
    round_to: int = 0            # decimal places


@dataclass
class FormDef:
    """Definition of a tax form — its fields and metadata."""
    id: str
    name: str
    tax_year: int
    fields: dict[str, FieldDef]
    schedules: dict[str, str] = datafield(default_factory=dict)  # name -> file path
    metadata: dict[str, Any] = datafield(default_factory=dict)

    @classmethod
    def from_yaml(cls, path: Path) -> "FormDef":
        """Load a form definition from a YAML file."""
        data = yaml.safe_load(path.read_text())
        form_info = data.get("form", {})
        fields = {}
        for fid, fdef in data.get("fields", {}).items():
            fields[fid] = FieldDef(
                id=fid,
                label=fdef.get("label", fid),
                type=fdef.get("type", "currency"),
                source=fdef.get("source", "input"),
                formula=fdef.get("formula"),
                maps_to=fdef.get("maps_to"),
                default=Decimal(str(fdef.get("default", "0"))),
                round_to=fdef.get("round_to", 0),
            )
        return cls(
            id=form_info.get("id", path.stem),
            name=form_info.get("name", ""),
            tax_year=form_info.get("tax_year", 2025),
            fields=fields,
            schedules=data.get("schedules", {}),
            metadata=form_info,
        )


# ---------------------------------------------------------------------------
# Tax Return — the main orchestrator
# ---------------------------------------------------------------------------

@dataclass
class TaxReturn:
    """
    A complete tax return. Holds form definitions, input data, computed values,
    and full provenance for every number.
    """
    forms: dict[str, FormDef] = datafield(default_factory=dict)
    inputs: dict[str, Decimal] = datafield(default_factory=dict)
    computed: dict[str, Decimal] = datafield(default_factory=dict)
    provenance: dict[str, Provenance] = datafield(default_factory=dict)

    def load_form(self, path: Path):
        """Load a form definition from YAML."""
        form_def = FormDef.from_yaml(path)
        self.forms[form_def.id] = form_def

    def load_forms_dir(self, directory: Path):
        """Load all .yaml form definitions from a directory (recursively)."""
        for p in sorted(directory.rglob("*.yaml")):
            self.load_form(p)

    def set_input(self, key: str, value, source: str = "manual"):
        """Set an input value. Key format: form_id.field_id or just field_id."""
        self.inputs[key] = Decimal(str(value))
        self.provenance[key] = Provenance(
            form_id=key.split(".")[0] if "." in key else "",
            field_id=key,
            value=Decimal(str(value)),
            source=source,
        )

    def set_inputs_from_dict(self, data: dict, source: str = "manual"):
        """Bulk set inputs from a flat dict."""
        for k, v in data.items():
            self.set_input(k, v, source=source)

    def compute(self) -> dict[str, Decimal]:
        """
        Resolve all computed fields across all loaded forms.
        Returns the full context (inputs + computed values).
        """
        context = dict(self.inputs)

        # Multiple passes to resolve cross-form dependencies
        max_passes = 10
        for _pass in range(max_passes):
            changed = False
            for form_id, form_def in self.forms.items():
                for field_id, field_def in form_def.fields.items():
                    if field_def.source != "computed" or not field_def.formula:
                        continue

                    # Build the full key and aliases
                    full_key = f"{form_id}.{field_id}"
                    short_key = field_id

                    try:
                        value = evaluate(field_def.formula, context)
                    except Exception:
                        continue  # dependency not yet available

                    if field_def.round_to == 0:
                        value = value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

                    old = context.get(full_key)
                    if old != value:
                        changed = True
                        context[full_key] = value
                        context[short_key] = value  # also available by short name
                        self.computed[full_key] = value

                        # Record provenance
                        input_vals = {}
                        for ref in re.findall(r"[a-zA-Z_][\w.]*", field_def.formula):
                            if ref in context and ref not in ("sum", "max", "min", "if", "round"):
                                input_vals[ref] = context[ref]

                        self.provenance[full_key] = Provenance(
                            form_id=form_id,
                            field_id=field_id,
                            value=value,
                            formula=field_def.formula,
                            inputs=input_vals,
                        )

            if not changed:
                break

        self.computed.update(context)
        return context

    def explain(self, key: str) -> str:
        """Return a human-readable explanation of how a value was computed."""
        prov = self.provenance.get(key)
        if not prov:
            return f"{key}: not found"

        lines = [f"{key} = {prov.value}"]
        if prov.formula:
            lines.append(f"  formula: {prov.formula}")
            for inp_key, inp_val in prov.inputs.items():
                lines.append(f"    {inp_key} = {inp_val}")
        if prov.source:
            lines.append(f"  source: {prov.source}")
        return "\n".join(lines)

    def explain_all(self, form_id: str | None = None) -> str:
        """Explain all computed values, optionally filtered to a form."""
        lines = []
        for key, prov in sorted(self.provenance.items()):
            if form_id and not key.startswith(form_id):
                continue
            if prov.formula:
                lines.append(self.explain(key))
                lines.append("")
        return "\n".join(lines)
