"""
Клиент к API ČNB с курсами валют относительно кроны.

Необходим для перевода прибыли/убытка от сделок и дивидендов в других валютах в кроны по курсу ČNB
на дату операции в соответствии с НК ЧР

"""

import datetime
import logging
from decimal import Decimal
from typing import List, Tuple, Dict

import pandas  # type: ignore
import requests

from investments.currency import Currency
from investments.data_providers.currency_rates import ExchangeRatesInt
from investments.money import Money


class ExchangeRatesCZK(ExchangeRatesInt):
    def __init__(self, year_from: int = 2000, sandbox_mode: bool = False):
        self._year_from = year_from
        self._sandbox_mode = sandbox_mode
        self._frames_loaded = {}

    @property
    def base_currency(self) -> Currency:
        return Currency.CZK

    def get_rate(self, currency: Currency, dt: datetime.datetime) -> Money:
        if self._sandbox_mode:
            return Money(1, self.base_currency)

        if currency is self.base_currency:
            return Money(1, self.base_currency)

        if currency.name not in self._frames_loaded:
            self._fetch_currency_rates(currency)

        rates = self._frames_loaded.get(currency.name)
        assert rates is not None

        return rates.loc[dt].item()

    def _fetch_currency_rates(self, currency: Currency):
        logging.info(f'load currency rates from cnb.cz {currency}')
        frame_key = currency.name
        source_url_template = 'https://www.cnb.cz/en/financial-markets/foreign-exchange-market/central-bank-exchange-rate-fixing/central-bank-exchange-rate-fixing/year.txt?year=%d'

        # todo cache
        rates_data: List[Tuple[datetime.date, Money]] = []
        for year in range(self._year_from, datetime.datetime.utcnow().year + 1):
            response = requests.get(source_url_template % year)
            response.raise_for_status()
            rates_data += self._parse_rates(currency, response.text)

        df = pandas.DataFrame(rates_data, columns=['date', 'rate'])
        df.set_index(['date'], inplace=True)
        today = datetime.datetime.utcnow().date()
        df = df.reindex(pandas.date_range(df.index.min(), today))
        df['rate'].fillna(method='pad', inplace=True)
        self._frames_loaded[frame_key] = df

    def _parse_rates(self, currency: Currency, source: str) -> List[Tuple[datetime.date, Money]]:
        parsed_rates: List[Tuple[datetime.date, Money]] = []
        currency_rate_index = None
        currency_rate_factor = None
        for row in source.splitlines():
            fields = row.split('|')
            if fields[0] == 'Date':
                currency_rate_index = None
                currency_rate_factor = None
                for i, v in enumerate(fields):
                    parts = v.split(' ')
                    if len(parts) != 2:
                        continue
                    if parts[1] == currency.name:
                        currency_rate_index = i
                        currency_rate_factor = Decimal(parts[0])
                        break
                continue

            if currency_rate_index:
                dt_key = datetime.datetime.strptime(fields[0], '%d.%m.%Y').date()
                value = Decimal(fields[currency_rate_index]) / currency_rate_factor
                parsed_rates.append((
                    dt_key,
                    Money(value, self.base_currency),
                ))

        return parsed_rates
