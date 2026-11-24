from src.domain.financial import FinancialRecord
from datetime import datetime
from src.domain.factor import FactorRecord
from src.factors.financial import (
    FACTOR_ROE,
    compute_roe,
    fact_to_factor,
    facts_to_factors,
    is_usable_ratio,
    to_factor_record,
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

def test_roe_uses_average_equity():
    assert compute_roe(100.0, 800.0, 1200.0) == 0.1

def test_roe_is_none_when_any_input_missing():
    assert compute_roe(100.0, None, 1200.0) is None
    assert compute_roe(None, 800.0, 1200.0) is None

def test_roe_is_none_when_equity_not_positive():
    assert compute_roe(100.0, -500.0, -300.0) is None
    assert compute_roe(100.0, -100.0, 300.0) is None

def test_ratio_rejects_nan_and_out_of_range():
    assert is_usable_ratio(float("nan")) is False
    assert is_usable_ratio(6.0) is False
    assert is_usable_ratio(0.069596) is True

def test_factor_record_carries_pub_date():
    record = to_factor_record("600551.SH", FACTOR_ROE, datetime(2025, 4, 12), 0.69596)
    assert isinstance(record, FactorRecord)
    assert record.trade_time == datetime(2025, 4, 12)
    assert record.value == 0.69596