"""Baostock 财务数据归一化。

两处和 Tushare 路径不同，必须写死在这里：
1. 代码口径：baostock 用 `sh.600519`，库里用 `600519.SH`。
2. 日期口径：baostock 的 pubDate/statDate 是 `YYYY-MM-DD`；Tushare 是 `YYYYMMDD`。

字段口径：
- netProfit = 合并净利润（含少数股东损益），单位：元
- pubDate   = 该报告的首次披露日（2026-10-12 实测）→ 映射到 available_time
"""

from datetime import datetime

from src.domain.financial import FinancialRecord
from src.normalizers.base import BaseNormalizer

METRIC_MAP = {
    "net_income": "netProfit",
    "roe_avg": "roeAvg",
    "gp_margin": "gpMargin",
}


def to_float(value) -> float | None:
    """原始值 -> float 空值/非法返回 None，0，原样保存"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None

def to_ts_code(bs_code:str) -> str:
    """`sh.600519` -> `600519.SH`"""
    market, code = bs_code.split(".")
    return f"{code}.{market.upper()}"

def to_bs_code(ts_code: str) -> str:
    """`600519.SH` -> `sh.600519`"""
    code, market = ts_code.split(".")
    return f"{market.lower()}.{code}"


class BaostockFinancialNormalizer(BaseNormalizer):
    def normalize(self, raw):
        for record in self.normalize_many(raw):
            if record.metric_name == "net_income":
                return record
        raise ValueError(f"no net_income in baostock profit row: {raw.raw_data.get('code')}")
    
    def normalize_many(self, raw):
        data = raw.raw_data
        event_time = datetime.strptime(data["statDate"], "%Y-%m-%d")
        available_time = datetime.strptime(data["pubDate"], "%Y-%m-%d")

        records = []
        for metric_name, field in METRIC_MAP.items():
            value = to_float(data.get(field))
            if value is None:
                continue
            records.append(
                FinancialRecord(
                    symbol=to_ts_code(data["code"]),
                    metric_name=metric_name,
                    value=value,
                    event_time=event_time,
                    available_time=available_time,
                    processing_time=raw.ingest_time,
                    source=raw.source,
                )
            )
        return records