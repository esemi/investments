"""
Базовый интерфейс для клиента к поставщику курса валют.

Для разных юрисдикций поставщики различаются.

"""
import abc
import datetime
from abc import ABC
from typing import Optional, Dict

import pandas  # type: ignore

from investments.currency import Currency
from investments.money import Money


class ExchangeRatesInt(ABC):
    _year_from: int
    _sandbox_mode: bool
    _cache_dir: Optional[str]
    _frames_loaded: Dict[str, pandas.DataFrame]

    def __init__(self, year_from: int = 2000, cache_dir: str = None, sandbox_mode: bool = False):
        self._year_from = year_from
        self._cache_dir = cache_dir
        self._sandbox_mode = sandbox_mode
        self._frames_loaded = {}

    @property
    @abc.abstractmethod
    def base_currency(self) -> Currency:
        pass

    @abc.abstractmethod
    def load_rates(self, currency: Currency):
        pass

    def convert_to_base_currency(self, source: Money, rate_date: datetime.datetime) -> Money:
        assert isinstance(rate_date, datetime.datetime)

        if source.currency == self.base_currency:
            return Money(source.amount, self.base_currency)

        rate = self.get_rate(source.currency, rate_date)
        return Money(source.amount * rate.amount, rate.currency)

    def get_rate(self, currency: Currency, dt: datetime.datetime) -> Money:
        if self._sandbox_mode:
            return Money(1, self.base_currency)

        if currency is self.base_currency:
            return Money(1, self.base_currency)

        if currency.name not in self._frames_loaded:
            self.load_rates(currency)

        rates = self._frames_loaded.get(currency.name)
        assert rates is not None

        return rates.loc[dt].item()
