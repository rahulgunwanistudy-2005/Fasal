from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Market:
    market_id: str
    name: str
    district: str
    latitude: float
    longitude: float
    distance_km: float
    duration_minutes: int
    operating_weekdays: tuple[int, ...]
    commission_rate: float
    fixed_transport_inr: float
    variable_transport_inr_per_km: float
    handling_inr: float
    packing_inr: float
    route_data_as_of: str


@dataclass(frozen=True, slots=True)
class Forecast:
    market_id: str
    day: int
    p10: float
    p50: float
    p90: float


@dataclass(frozen=True, slots=True)
class ActionCandidate:
    action_id: str
    market: Market
    day: int
    sale_window: str
    is_open: bool
    is_baseline: bool = False


@dataclass(frozen=True, slots=True)
class Scenario:
    scenario_id: int
    price_by_action_id: dict[str, float]


@dataclass(frozen=True, slots=True)
class Economics:
    gross_inr: float
    transport_inr: float
    commission_inr: float
    handling_inr: float
    packing_inr: float
    net_inr: float
    sellable_quantity_quintal: float
    estimated_spoilage_quantity_quintal: float


@dataclass(frozen=True, slots=True)
class ScoredAction:
    candidate: ActionCandidate
    scenario_prices: tuple[float, ...]
    scenario_net: tuple[float, ...]
    scenario_economics: tuple[Economics, ...]
    expected_net: float
    p10_net: float
    cvar_net: float
    risk_adjusted_net: float
