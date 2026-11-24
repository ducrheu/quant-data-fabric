from datetime import datetime

from src.domain.financial import FinancialRecord
from src.pipelines.financial_factor import FinancialFactorPipeline
from src.repositories.factor import FactorRepository
from src.repositories.financial import FinancialRepository


def _fact(metric_name="roe_avg", value=0.069596, symbol="600551.SH"):
    return FinancialRecord(
        symbol=symbol,
        metric_name=metric_name,
        value=value,
        event_time=datetime(2024, 12, 31),
        available_time=datetime(2025, 4, 12),
        processing_time=datetime(2025, 4, 13),
        source="baostock",
    )


def _pipeline(tmp_path):
    fact_repo = FinancialRepository(str(tmp_path / "fact.duckdb"))
    factor_repo = FactorRepository(str(tmp_path / "factor.duckdb"))
    return FinancialFactorPipeline(fact_repo, factor_repo), fact_repo, factor_repo


def test_list_facts_filters_by_metric(tmp_path):
    fact_repo = FinancialRepository(str(tmp_path / "fact.duckdb"))
    fact_repo.save(_fact(metric_name="roe_avg"))
    fact_repo.save(_fact(metric_name="gp_margin", value=0.100816))

    facts = fact_repo.list_facts("roe_avg", "baostock")

    assert len(facts) == 1
    assert facts[0].metric_name == "roe_avg"
    assert facts[0].revision_id == 1


def test_pipeline_derives_and_saves(tmp_path):
    pipeline, fact_repo, factor_repo = _pipeline(tmp_path)
    fact_repo.save(_fact(metric_name="roe_avg"))
    fact_repo.save(_fact(metric_name="gp_margin", value=0.100816))
    fact_repo.save(_fact(metric_name="net_income", value=4.05e8))

    result = pipeline.run()

    assert result.facts == 2
    assert result.factors == 2
    assert result.saved == 2


def test_pipeline_is_idempotent(tmp_path):
    pipeline, fact_repo, factor_repo = _pipeline(tmp_path)
    fact_repo.save(_fact())

    first = pipeline.run()
    second = pipeline.run()

    assert first.saved == 1
    assert second.saved == 0


def test_pipeline_ignores_other_source(tmp_path):
    pipeline, fact_repo, factor_repo = _pipeline(tmp_path)
    fact_repo.save(_fact())

    tushare_pipeline = FinancialFactorPipeline(
        fact_repo, factor_repo, source="tushare"
    )
    result = tushare_pipeline.run()

    assert result.facts == 0
    assert result.saved == 0