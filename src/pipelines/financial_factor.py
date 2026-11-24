"""财报因子派生流水线：financial_fact -> factor_daily。

不联网、不取数，只做两件本地事：读事实、派生、写因子。
源用哪个由调用方传入，默认 baostock。
"""

from pydantic import BaseModel

from src.factors.financial import FACTOR_METRIC_MAP, facts_to_factors

DEFAULT_METRICS = tuple(FACTOR_METRIC_MAP.keys())


class FactorDeriveResult(BaseModel):
    facts: int = 0      # 读到的事实条数
    factors: int = 0    # 派生出的因子条数（已过滤非因子指标）
    saved: int = 0      # 实际新插入的行数（重复的算 0）


class FinancialFactorPipeline:
    def __init__(
        self,
        fact_repository,
        factor_repository,
        source: str = "baostock",
        metric_names: tuple[str, ...] = DEFAULT_METRICS,
    ):
        self.fact_repository = fact_repository
        self.factor_repository = factor_repository
        self.source = source
        self.metric_names = metric_names

    def run(self) -> FactorDeriveResult:
        facts = []
        for metric_name in self.metric_names:
            facts.extend(self.fact_repository.list_facts(metric_name, self.source))

        factors = facts_to_factors(facts)

        result = FactorDeriveResult(facts=len(facts), factors=len(factors))
        for factor in factors:
            result.saved += self.factor_repository.save(factor)
        return result