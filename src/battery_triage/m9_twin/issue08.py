from __future__ import annotations


def accounting_total(parts: dict[str, float]) -> dict[str, float]:
    """Reconcile gross value and cash-cost components; shadow prices are intentionally absent."""
    operating = (
        parts["sale_value"] + parts["outsourced_gross_value"]
        - parts["tier1_cost"] - parts["inspection_cost"] - parts["holding_cost"]
        - parts["outsourced_cost"] - parts["transport_cost"]
    )
    terminal = operating + parts["terminal_value"]
    return {
        "net_operating_total": operating,
        "net_terminal_total": terminal,
        "net_terminal_after_equip_total": terminal - parts["equipment_cost"],
    }
