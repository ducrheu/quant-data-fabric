from datetime import datetime

import pytest

from src.domain.raw import RawRecord
from src.normalizers.baostock_financial import BaostockFinancialNormalizer, to_ts_code, to_bs_code

def test_symbol_mapping_covers_both_markets():
    assert to_ts_code("sh.600519") == "600519.SH"
    assert to_ts_code("sz.000024") == "000024.SZ"

def test_normalizer_maps_baostock_row():
    raw = RawRecord(
        source="baostock",
        raw_data={
            "code": "sh.600519",
            "pubDate": "2025-04-03",
            "statDate": "2024-12-31",
            "netProfit": "89334728025.90",
        },
        ingest_time=datetime(2026, 10, 12),
    )
    record = BaostockFinancialNormalizer().normalize(raw)

    assert record.symbol == "600519.SH"
    assert record.metric_name == "net_income"
    assert record.value == 89334728025.90
    assert record.event_time == datetime(2024, 12, 31)
    assert record.available_time == datetime(2025, 4, 3)
    assert record.source == "baostock"

def test_normalizer_rejects_compact_date():
    """baostock 是 YYYY-MM-DD。喂 YYYYMMDD 必须炸，不能静默错"""
    raw = RawRecord(
        source="baostock",
        raw_data={
            "code": "sh.600519",
            "pubDate": "20250403",
            "statDate": "20241231",
            "netProfit": "1",
        },
        ingest_time=datetime(2026, 10, 12)
    )

    with pytest.raises(ValueError):
        BaostockFinancialNormalizer().normalize(raw)


def test_reverse_symbol_mapping_round_trips():
    assert to_bs_code("600519.SH") == "sh.600519"
    assert to_bs_code("000024.SZ") == "sz.000024"
    assert to_ts_code(to_bs_code("600519.SH")) == "600519.SH"

def test_normalize_many_emits_three_metrics():
    raw = RawRecord(
        source="baostock",
        ingest_time=datetime(2025, 4, 13),
        raw_data={
            "code": "sh.600551",
            "statDate": "2024-12-31",
            "pubDate": "2025-04-12",
            "netProfit": "405058327.03",
            "roeAvg": "0.069596",
            "gpMargin": "0.100816",
        },
    )
    records = BaostockFinancialNormalizer().normalize_many(raw)

    assert [r.metric_name for r in records] == ["net_income", "roe_avg", "gp_margin"]
    assert records[1].value == 0.069596
    assert records[1].available_time == datetime(2025, 4, 12)

def test_normalize_many_skips_missing_metric_but_keeps_others():
    raw = RawRecord(
        source="baostock",
        ingest_time=datetime(2025, 4, 13),
        raw_data={
            "code": "sh.600551",
            "statDate": "2024-12-31",
            "pubDate": "2025-04-12",
            "netProfit": "405058327.03",
            "roeAvg": "0.069596",
            "gpMargin": "",
        },
    )
    records = BaostockFinancialNormalizer().normalize_many(raw)

    assert [r.metric_name for r in records] == ["net_income", "roe_avg"]

def test_normalize_many_keeps_zero_value():
    raw = RawRecord(
        source="baostock",
        ingest_time=datetime(2025, 4, 13),
        raw_data={
            "code": "sh.600551",
            "statDate": "2024-12-31",
            "pubDate": "2025-04-12",
            "netProfit": "0",
            "roeAvg": "0",
            "gpMargin": "0",
        },
    )
    records = BaostockFinancialNormalizer().normalize_many(raw)

    assert [r.value for r in records] == [0.0, 0.0, 0.0]