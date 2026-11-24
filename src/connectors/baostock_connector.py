"""Baostock 财务数据连接器（季频）。

baostock 是游标式 API（fields + next() + get_row_data()），不是 DataFrame，
所以不能照抄 Tushare 那种 df.iterrows()。

只负责"取回来"，不校验、不映射字段——那是 validator 和 normalizer 的活。
client 注入：真实用法传 baostock 模块本身（需已 login），测试传假 client，全程离线。

接口由构造参数 api 决定（profit / dupont）。接口名是对象的身份：
既是"取哪张表"的依据，也是血缘里 api_name 的唯一来源。
"""

from datetime import datetime

from src.domain.raw import RawRecord


class BaostockFinancialConnector:
    QUERIES = {
        "profit": "query_profit_data",
        "dupont": "query_dupont_data",
    }

    def __init__(self, client, api: str = "profit"):
        if api not in self.QUERIES:
            raise ValueError(f"unknown baostock financial api: {api}")
        self.client = client
        self.api = api

    def _rows_from(self, result) -> list[RawRecord]:
        if result.error_code != "0":
            raise RuntimeError(f"baostock error {result.error_code}: {result.error_msg}")

        records = []
        while result.next():
            row = dict(zip(result.fields, result.get_row_data()))
            records.append(
                RawRecord(source="baostock", raw_data=row, ingest_time=datetime.now())
            )
        return records

    def fetch(self, code: str, year: int, quarter: int) -> list[RawRecord]:
        method = getattr(self.client, self.QUERIES[self.api])
        return self._rows_from(method(code=code, year=year, quarter=quarter))