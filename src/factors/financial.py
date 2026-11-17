"""财报因子的纯函数实现：ROE / 毛利率 / 资产周转。

口径：
- 主实现直接取 Baostock 已算好的字段：roeAvg / gpMargin / dupontAssetTurn
- 自算 ROE 只用于对账，不参与因子排序
- 存储复用 factor_daily，trade_time = 披露日（PIT 闸门）
"""

from __future__ import annotations

import math
from datetime import datetime

from src.domain.factor import FactorRecord

FACTOR_ROE = "fin_roe_avg"
FACTOR_GP_MARGIN = "fin_gp_margin"
FACTOR_ASSET_TURN = "fin_asset_turn"

from src.domain.financial import FinancialRecord

FACTOR_METRIC_MAP = {
    "roe_avg": FACTOR_ROE,
    "gp_margin": FACTOR_GP_MARGIN,
}

RATIO_SANITY_LIMIT = 5.0

def is_usable_ratio(value: float | None) -> bool:
    """比率字段不能用：必须是有限数，且绝对值不超过500%"""
    if value is None:
        return False
    if not math.isfinite(value):
        return False
    return abs(value) <= RATIO_SANITY_LIMIT

def compute_roe(
        net_profit: float | None,
        equity_begin: float | None,
        equity_end: float | None,
) -> float | None:
    """自算 ROE（平均净资产口径），只用于对账。"""
    if net_profit is None or equity_begin is None or equity_end is None:
        return None
    if equity_begin <= 0 or equity_end <= 0:
        return None
    average_equity = (equity_begin + equity_end) / 2
    return net_profit / average_equity

def to_factor_record(
        symbol: str,
        factor_name: str,
        pub_date: datetime,
        value: float | None,
) -> FactorRecord | None:
    """把一个比率字段包成 FactorRecord；不可用返回 None，不是 0。"""
    if not is_usable_ratio(value):
        return None
    return FactorRecord(
        symbol=symbol,
        factor_name=factor_name,
        trade_time=pub_date,
        value=value,
    )

def fact_to_factor(fact: FinancialRecord) -> FactorRecord | None:
    """一条财务事实 -> 一条因子；不是因子指标则返回 None。"""
    factor_name = FACTOR_METRIC_MAP.get(fact.metric_name)
    if factor_name is None:
        return None
    if not is_usable_ratio(fact.value):
        return None
    return FactorRecord(
        symbol=fact.symbol,
        factor_name=factor_name,
        trade_time=fact.available_time,
        value=fact.value,
    )

def facts_to_factors(facts: list[FinancialRecord]) -> list[FactorRecord]:
    """批量派生，逐条过滤掉非因子指标与不可用值。"""
    factors = []
    for fact in facts:
        factor = fact_to_factor(fact)
        if factor is not None:
            factors.append(factor)
    return factors
