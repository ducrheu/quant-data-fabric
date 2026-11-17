from src.domain.financial import FinancialRecord
from datetime import datetime
from src.factors.financial import (
    FACTOR_ROE,
    fact_to_factor,
    facts_to_factors,
)


def _fact(metric_name="roe_avg", value=0.069596):
    return FinancialRecord(
        symbol="600551.SH",
        metric_name=metric_name,
        value=value,
        event_time=datetime(2024, 12, 31),
        available_time=datetime(2025, 4, 12),
        processing_time=datetime(2025, 4, 13),
        source="baostock",
    )


def test_fact_to_factor_uses_available_time():
    factor = fact_to_factor(_fact())

    assert factor is not None
    assert factor.factor_name == FACTOR_ROE
    assert factor.trade_time == datetime(2025, 4, 12)
    assert factor.trade_time != datetime(2024, 12, 31)


def test_net_income_is_not_a_factor():
    assert fact_to_factor(_fact(metric_name="net_income", value=4.05e8)) is None


def test_unknown_metric_is_not_a_factor():
    assert fact_to_factor(_fact(metric_name="eps_ttm", value=1.23)) is None


def test_unusable_value_is_dropped():
    assert fact_to_factor(_fact(value=6.0)) is None
    assert fact_to_factor(_fact(value=float("nan"))) is None


def test_facts_to_factors_keeps_only_factor_metrics():
    facts = [
        _fact(metric_name="roe_avg", value=0.069596),
        _fact(metric_name="net_income", value=4.05e8),
        _fact(metric_name="gp_margin", value=0.100816),
    ]

    factors = facts_to_factors(facts)

    assert [f.factor_name for f in factors] == ["fin_roe_avg", "fin_gp_margin"]