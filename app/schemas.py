from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RunMode(StrEnum):
    LIVE = "live"
    REPLAY = "replay"
    SYNTHETIC = "synthetic"


class RiskProfile(StrEnum):
    CAREFUL = "careful"
    BALANCED = "balanced"
    OPPORTUNISTIC = "opportunistic"


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    crop: str = Field(default="tomato", min_length=2, max_length=40)
    variety: str = Field(default="other", min_length=1, max_length=60)
    quantity_quintal: float = Field(gt=0, le=100)
    origin: str = Field(default="Kolar, Karnataka", min_length=2, max_length=120)
    harvest_time: datetime | None = None
    cash_deadline_days: int = Field(default=3, ge=0, le=7)
    max_distance_km: float = Field(default=85, ge=0, le=500)
    vehicle_capacity_quintal: float = Field(default=10, gt=0, le=100)
    spoilage_rate_per_day: float = Field(default=0.045, ge=0, lt=0.5)
    risk_profile: RiskProfile = RiskProfile.BALANCED
    risk_beta: float | None = Field(default=None, ge=0, le=1)
    alpha: float = Field(default=0.90, gt=0.5, lt=1)
    min_probability_beat_baseline: float = Field(default=0.60, ge=0, le=1)
    min_p10_uplift_inr: float = Field(default=0, ge=-100_000, le=100_000)
    min_expected_uplift_inr: float = Field(default=150, ge=0, le=100_000)
    mode: RunMode = RunMode.REPLAY
    replay_id: str = Field(
        default="kolar-tomato-demo-001",
        min_length=3,
        max_length=100,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{2,99}$",
    )
    language: Literal["en", "hi", "kn"] = "en"

    @field_validator("crop")
    @classmethod
    def normalize_crop(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_capacity(self) -> RecommendationRequest:
        if self.quantity_quintal > self.vehicle_capacity_quintal:
            raise ValueError("quantity exceeds single-trip vehicle capacity")
        if self.crop != "tomato":
            raise ValueError("the validated winning build currently supports tomato only")
        return self

    def resolved_risk_beta(self) -> float:
        if self.risk_beta is not None:
            return self.risk_beta
        return {
            RiskProfile.CAREFUL: 0.80,
            RiskProfile.BALANCED: 0.55,
            RiskProfile.OPPORTUNISTIC: 0.20,
        }[self.risk_profile]


class TranscriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    transcript: str = Field(min_length=3, max_length=1000)
    language: Literal["en", "hi", "kn"] = "en"


class ExtractedConstraints(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    crop: str | None = Field(default=None, min_length=2, max_length=40)
    crop_supported: bool = False
    quantity_quintal: float | None = Field(default=None, gt=0, le=100)
    origin: str | None = Field(default=None, min_length=2, max_length=120)
    cash_deadline_days: int | None = Field(default=None, ge=0, le=7)
    max_distance_km: float | None = Field(default=None, ge=0, le=500)
    confidence: float = Field(ge=0, le=1)
    needs_confirmation: list[str] = Field(default_factory=list)
    extraction_method: str


class MoneyBreakdown(BaseModel):
    gross_inr: float
    transport_inr: float
    commission_inr: float
    handling_inr: float
    packing_inr: float
    net_inr: float
    sellable_quantity_quintal: float
    estimated_spoilage_quantity_quintal: float


class UpliftDecomposition(BaseModel):
    price_effect_inr: float
    spoilage_effect_inr: float
    transport_effect_inr: float
    commission_effect_inr: float
    handling_effect_inr: float
    packing_effect_inr: float
    total_uplift_inr: float
    reconciliation_error_inr: float


class ActionView(BaseModel):
    action_id: str
    action: Literal["sell", "hold_then_sell"]
    market_id: str
    market_name: str
    day: int
    sale_window: str
    distance_km: float
    duration_minutes: int
    quantity_quintal: float
    is_baseline: bool = False


class EconomicsView(BaseModel):
    expected_net_inr: float
    p10_net_inr: float
    lower_cvar_net_inr: float
    expected_price_inr_per_quintal: float
    expected_breakdown: MoneyBreakdown


class RiskView(BaseModel):
    alpha: float
    beta: float
    probability_beat_baseline: float
    p10_uplift_inr: float
    lower_cvar_uplift_inr: float
    safety_gate_passed: bool
    safety_gate_reasons: list[str]


class BaselineView(BaseModel):
    policy: str
    action: ActionView
    expected_net_inr: float
    p10_net_inr: float


class PlanComparison(BaseModel):
    label: str
    action: ActionView
    expected_net_inr: float
    p10_net_inr: float
    lower_cvar_net_inr: float
    probability_beat_baseline: float
    selected: bool = False


class DataFreshness(BaseModel):
    price_data_as_of: str
    route_data_as_of: str
    is_stale: bool
    warning: str | None = None


class Provenance(BaseModel):
    evidence_classification: Literal["synthetic_fixture", "historical_replay", "live_observation"]
    data_source: str
    replay_id: str | None = None
    data_hash: str
    model_version: str
    solver_version: str
    scenario_seed: int
    scenario_count: int
    generated_at: str
    claim_safe: bool


class SolverMetadata(BaseModel):
    algorithm: str
    candidate_count: int
    feasible_candidate_count: int
    excluded_actions: dict[str, list[str]]
    latency_ms: float
    objective: str


class DecisionInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop: str
    variety: str
    quantity_quintal: float
    origin: str
    cash_deadline_days: int
    max_distance_km: float
    vehicle_capacity_quintal: float
    spoilage_rate_per_day: float
    risk_profile: RiskProfile
    risk_beta: float
    alpha: float
    min_probability_beat_baseline: float
    min_p10_uplift_inr: float
    min_expected_uplift_inr: float
    mode: RunMode
    replay_id: str
    language: Literal["en", "hi", "kn"]


class DecisionReceipt(BaseModel):
    recommendation_id: str
    trace_id: str
    receipt_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    mode: RunMode
    status: Literal["recommended", "safe_fallback", "infeasible"]
    action: ActionView
    economics: EconomicsView
    baseline: BaselineView
    expected_uplift_inr: float
    risk: RiskView
    decomposition: UpliftDecomposition
    comparisons: list[PlanComparison]
    assumptions: list[str]
    data_freshness: DataFreshness
    fallback: ActionView
    explanation_facts: list[str]
    solver: SolverMetadata
    provenance: Provenance
    decision_inputs: DecisionInputs


class ReplaySummary(BaseModel):
    replay_id: str
    title: str
    crop: str
    origin: str
    evidence_classification: str
    description: str


class BacktestMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mean_uplift_inr: float
    median_uplift_inr: float
    mean_uplift_inr_per_quintal: float
    median_uplift_inr_per_quintal: float
    mean_uplift_pct: float
    probability_better_than_baseline: float = Field(ge=0, le=1)
    p10_uplift_inr: float
    lower_tail_cvar_uplift_inr: float
    mean_regret_vs_oracle_inr: float = Field(ge=0)
    worst_case_uplift_inr: float


class PolicyMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mean_net_inr: float
    median_net_inr: float
    p10_net_inr: float


class ForecastEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pinball_loss: dict[Literal["p10", "p50", "p90"], float]
    empirical_interval_coverage: float = Field(ge=0, le=1)
    target_interval_coverage: float = Field(ge=0, le=1)
    mean_interval_width_inr_per_quintal: float = Field(ge=0)
    calibration_warning: str | None = None


class EvaluationDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selection_counts_by_market: dict[str, int]
    selection_counts_by_day: dict[str, int]
    fallback_rate: float = Field(ge=0, le=1)
    infeasible_action_rate: float = Field(ge=0, le=1)
    data_coverage_exclusions: int = Field(ge=0)


class AblationMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    forecasting_value_vs_nearest_inr: float
    economics_value_vs_forecast_inr: float
    risk_aware_value_vs_risk_neutral_inr: float
    spoilage_modeling_enabled: bool
    hard_feasibility_enabled: bool


class BacktestSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_classification: Literal["synthetic_fixture", "historical_replay"]
    generated_at: datetime
    evaluation_days: int = Field(gt=0)
    primary_baseline: str = Field(min_length=3)
    metrics: BacktestMetrics
    policies: dict[str, PolicyMetrics]
    selection_counts: dict[str, int]
    forecast_evaluation: ForecastEvaluation
    diagnostics: EvaluationDiagnostics
    ablations: AblationMetrics
    data_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    model_version: str
    solver_version: str
    claim_safe: bool
    warning: str = Field(min_length=10)

    @model_validator(mode="after")
    def validate_required_policies(self) -> BacktestSummary:
        required = {"B0", "B1", "B2", "B3", "B4", "Oracle"}
        missing = required - self.policies.keys()
        if missing:
            raise ValueError(f"backtest is missing required policies: {sorted(missing)}")
        if self.evidence_classification == "synthetic_fixture" and self.claim_safe:
            raise ValueError("synthetic evidence cannot be claim safe")
        return self
