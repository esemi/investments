"""
Базовый интерфейс для клиента к поставщику курса валют.

Для разных юрисдикций поставщики различаются.

"""
import abc
import datetime
import logging
from typing import Dict, List, Optional, Tuple, cast

import pandas

from investments.currency import Currency
from investments.data_providers.cache import DataFrameCache
from investments.money import Money


class ExchangeRatesInt(abc.ABC):
    _year_from: int
    _sandbox_mode: bool
    _cache_dir: Optional[str]
    _frames_loaded: Dict[str, pandas.DataFrame]

    def __init__(self, year_from: int = 2000, cache_dir: Optional[str] = None, sandbox_mode: bool = False):
        self._year_from = year_from
        self._cache_dir = cache_dir
        self._sandbox_mode = sandbox_mode
        self._frames_loaded = {}

    @property
    @abc.abstractmethod
    def base_currency(self) -> Currency:
        pass

    @abc.abstractmethod
    def get_cache_key(self, currency: Currency) -> str:
        return ''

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

        self.load_rates(currency)

        rates = self._frames_loaded.get(currency.name)
        assert rates is not None

        return cast(Money, rates.at[pandas.Timestamp(dt), 'rate'])

    def load_rates(self, currency: Currency):
        """Загружаем курс запрошенной валюты из кеша или с источника."""
        frame_key = currency.name
        if frame_key in self._frames_loaded:
            return

        cache_key = self.get_cache_key(currency)
        logging.info(f'load currency rates {currency} {cache_key}')

        cache = DataFrameCache(self._cache_dir, cache_key, datetime.timedelta(days=1))
        df = cache.get()
        if df is not None:
            logging.info('cache hit')
            self._frames_loaded[frame_key] = df
            return

        rates_data = self._load_rates(currency)
        df = pandas.DataFrame(rates_data, columns=['date', 'rate'])
        df = df.set_index('date')
        df.index = pandas.to_datetime(df.index)
        today = datetime.datetime.now(datetime.UTC).date()
        df = df.reindex(pandas.date_range(df.index.min(), today))
        df['rate'] = df['rate'].ffill()

        cache.put(df)
        self._frames_loaded[frame_key] = df

    @abc.abstractmethod
    def _load_rates(self, currency: Currency) -> List[Tuple[datetime.date, Money]]:
        pass
