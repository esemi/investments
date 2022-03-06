"""
Базовый интерфейс для клиента к поставщику курса валют.

Для разных юрисдикций поставщики различаются.

"""
import abc
import datetime
from abc import ABC

import pandas  # type: ignore

from investments.currency import Currency
from investments.money import Money


class ExchangeRatesInt(ABC):
    @property
    @abc.abstractmethod
    def base_currency(self) -> Currency:
        pass

    @abc.abstractmethod
    def get_rate(self, currency: Currency, dt: datetime.datetime) -> Money:
        pass

    def convert_to_base_currency(self, source: Money, rate_date: datetime.datetime) -> Money:
        assert isinstance(rate_date, datetime.datetime)

        if source.currency == self.base_currency:
            return Money(source.amount, self.base_currency)

        rate = self.get_rate(source.currency, rate_date)
        return Money(source.amount * rate.amount, rate.currency)
