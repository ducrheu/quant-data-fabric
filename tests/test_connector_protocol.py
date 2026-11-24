import pytest

from src.connectors.baostock_connector import BaostockFinancialConnector
from src.connectors.tushare_connector import TushareConnector

@pytest.mark.parametrize("cls", [BaostockFinancialConnector, TushareConnector])
def test_connector_exposes_protocol(cls):
    connector = cls(object())          # 构造期只存 client，不会调用它
    assert callable(getattr(connector, "fetch", None))
    assert isinstance(connector.api, str)
    assert connector.api