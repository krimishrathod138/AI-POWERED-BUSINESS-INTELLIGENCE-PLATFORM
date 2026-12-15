"""Automatic business-role detection for columns (revenue, cost, date, product, ...).

Datasets do not share column names, so we score each column against keyword lists and
semantic types. Users can override the result through the metric configuration API.
"""
from __future__ import annotations

import re

ROLES = (
    "date", "revenue", "cost", "expense", "profit", "quantity", "unit_price", "product", "category",
    "region", "customer", "vendor", "department", "expense_category", "order_id", "channel", "segment",
)

NUMERIC_ROLES = {"revenue", "cost", "expense", "profit", "quantity", "unit_price"}
DIMENSION_ROLES = {"product", "category", "region", "customer", "vendor", "department", "expense_category", "channel", "segment"}

# (pattern, score). Higher score wins. Patterns are matched against a normalized column name.
_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "date": [(r"^(order|invoice|transaction|sale|sales|expense|txn|posting)?_?date$", 10), (r"date", 6), (r"(month|period|timestamp|time)", 3)],
    "revenue": [(r"^(net_|gross_|total_)?(sales|revenue)(_amount|_value)?$", 10), (r"revenue", 8), (r"sales", 6),
                (r"turnover|income", 5), (r"^(line_)?total$|^amount$", 3)],
    "cost": [(r"^(total_)?(cost|cogs)(_amount)?$", 10), (r"cost_of_goods|cogs", 9), (r"cost", 5)],
    "expense": [(r"^(expense|spend)(_amount)?$", 10), (r"expense|spend", 7), (r"^amount$", 2),
                # purchase / payables registers (applied only in expense-like datasets, see below)
                (r"^(total_|net_|gross_)?(invoice|bill|purchase|payable)_?(amount|value|total)$", 9),
                (r"^(total|net|gross)_amount$", 6), (r"taxable_(amount|value)", 5)],
    "profit": [(r"^(gross_|net_)?profit$", 10), (r"profit", 6)],
    "quantity": [(r"^(qty|quantity|units)(_sold)?$", 10), (r"qty|quantity|units", 6)],
    "unit_price": [(r"unit_?price|^price$|list_price", 9), (r"price", 4)],
    "product": [(r"^product(_name)?$", 10), (r"product|item|sku", 5)],
    "category": [(r"^(product_)?category$", 9), (r"category", 5)],
    "region": [(r"^region$", 10), (r"region|territory|zone", 7), (r"country|state|city|area|market", 4)],
    "customer": [(r"^customer(_name|_id)?$", 10), (r"customer|client|account_name", 6)],
    "vendor": [(r"^(vendor|supplier|party|payee)(_name)?$", 10), (r"(name_of_(the_)?)?(vendor|supplier|payee)", 9), (r"party_name", 8)],
    "department": [(r"^department$|^dept$", 10), (r"department|dept|cost_cent", 7)],
    "expense_category": [(r"^expense_(category|type)$", 10), (r"expense_(category|type|head)", 8),
                         (r"nature_of_(the_)?expense", 9), (r"(ledger|account|gl)_?(head|name|account)?$", 5)],
    "order_id": [(r"^(order|invoice|transaction|txn)_?(id|no|number)$", 10), (r"order_id|invoice", 6)],
    "channel": [(r"channel", 8)],
    "segment": [(r"segment|tier", 7)],
}


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def detect_roles(columns: list[dict]) -> dict[str, str]:
    """columns: [{'name', 'semantic_type'}]. Returns {role: column_name}."""
    candidates: list[tuple[int, str, str]] = []
    names = [c["name"] for c in columns]
    is_expense_ds = any(re.search(r"expense|department|dept|cost_cent|vendor|supplier|payee|purchase|inward|payable|gstin", norm(n))
                        for n in names)
    for col in columns:
        n = norm(col["name"])
        st = col["semantic_type"]
        for role, pats in _KEYWORDS.items():
            score = max((s for p, s in pats if re.search(p, n)), default=0)
            if score == 0:
                continue
            if role in NUMERIC_ROLES and st != "numeric":
                continue
            if role == "date" and st != "date":
                continue
            if role in DIMENSION_ROLES and st not in ("categorical", "text", "identifier"):
                continue
            if role == "customer" and st == "identifier" and not n.endswith("id"):
                score -= 1
            # Purchase-register amounts are spend, never revenue
            if role == "expense" and score in (9, 6, 5) and not is_expense_ds:
                continue
            if role == "revenue" and is_expense_ds and not re.search(r"revenue|sales", n):
                continue
            # Generic "amount" is an expense in expense-like datasets, otherwise revenue
            if n == "amount":
                score = 8 if (role == "expense") == is_expense_ds else 1
            if role == "category" and is_expense_ds and "expense_category" not in n:
                candidates.append((score - 1, "expense_category", col["name"]))
            candidates.append((score, role, col["name"]))
    roles: dict[str, str] = {}
    used: set[str] = set()
    for score, role, col in sorted(candidates, key=lambda t: -t[0]):
        if role in roles or col in used:
            continue
        roles[role] = col
        used.add(col)
    # Fallback date: the first date column
    if "date" not in roles:
        for c in columns:
            if c["semantic_type"] == "date" and c["name"] not in used:
                roles["date"] = c["name"]
                break
    return roles


def dataset_kind(roles: dict[str, str]) -> str:
    if "revenue" in roles:
        return "sales"
    if "expense" in roles or ("department" in roles and ("cost" in roles or "expense" in roles)):
        return "expenses"
    if "customer" in roles and "revenue" not in roles and "product" not in roles:
        return "customers"
    if "product" in roles and "revenue" not in roles:
        return "products"
    return "generic"
