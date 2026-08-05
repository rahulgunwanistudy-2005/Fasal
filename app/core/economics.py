from __future__ import annotations

from math import exp

from app.core.domain import ActionCandidate, Economics


def sellable_quantity(quantity_quintal: float, spoilage_rate_per_day: float, day: int) -> float:
    if quantity_quintal <= 0:
        raise ValueError("quantity must be positive")
    if not 0 <= spoilage_rate_per_day < 1:
        raise ValueError("spoilage rate must be in [0, 1)")
    if day < 0:
        raise ValueError("day must be non-negative")
    return quantity_quintal * exp(-spoilage_rate_per_day * day)


def calculate_economics(
    candidate: ActionCandidate,
    price_inr_per_quintal: float,
    quantity_quintal: float,
    spoilage_rate_per_day: float,
) -> Economics:
    if price_inr_per_quintal < 0:
        raise ValueError("price cannot be negative")
    sellable = sellable_quantity(quantity_quintal, spoilage_rate_per_day, candidate.day)
    lost = quantity_quintal - sellable
    gross = price_inr_per_quintal * sellable
    market = candidate.market
    transport = market.fixed_transport_inr + (
        market.variable_transport_inr_per_km * market.distance_km
    )
    commission = gross * market.commission_rate
    net = gross - transport - commission - market.handling_inr - market.packing_inr
    return Economics(
        gross_inr=gross,
        transport_inr=transport,
        commission_inr=commission,
        handling_inr=market.handling_inr,
        packing_inr=market.packing_inr,
        net_inr=net,
        sellable_quantity_quintal=sellable,
        estimated_spoilage_quantity_quintal=lost,
    )
