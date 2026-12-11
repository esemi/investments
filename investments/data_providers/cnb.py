"""
Клиент к API ČNB с курсами валют относительно кроны.

Необходим для перевода прибыли/убытка от сделок и дивидендов в других валютах в кроны по курсу ČNB
на дату операции в соответствии с НК ЧР

"""

import datetime
from decimal import Decimal
from typing import ClassVar

import requests

from investments.currency import Currency
from investments.data_providers.currency_rates import ExchangeRatesInt
from investments.money import Money


class ExchangeRatesCZK(ExchangeRatesInt):
    # IB reports offshore yuan as CNH, ČNB publishes it as CNY
    _cnb_codes: ClassVar[dict[Currency, str]] = {Currency.CNH: 'CNY'}

    @property
    def base_currency(self) -> Currency:
        return Currency.CZK

    def get_cache_key(self, currency: Currency) -> str:
        return f'cnb_rates_{currency.name}_since{self._year_from}.cache'

    def _load_rates(self, currency: Currency) -> list[tuple[datetime.date, Money]]:
        source_url_template = 'https://www.cnb.cz/en/financial-markets/foreign-exchange-market/central-bank-exchange-rate-fixing/central-bank-exchange-rate-fixing/year.txt?year=%d'

        rates_data: list[tuple[datetime.date, Money]] = []
        for year in range(self._year_from, datetime.datetime.now(datetime.UTC).year + 1):
            response = requests.get(source_url_template % year, timeout=30)
            response.raise_for_status()
            rates_data += self._parse_rates(currency, response.text)

        return rates_data

    def _parse_rates(self, currency: Currency, source: str) -> list[tuple[datetime.date, Money]]:
        parsed_rates: list[tuple[datetime.date, Money]] = []
        currency_rate_index = None
        currency_rate_factor = None
        for row in source.splitlines():
            fields = row.split('|')

            if fields[0] == 'Date':
                currency_rate_index, currency_rate_factor = parse_rate_properties(fields, self._cnb_codes.get(currency, currency.name))

            elif currency_rate_index is not None and currency_rate_factor is not None:
                rate_date = datetime.datetime.strptime(fields[0], '%d.%m.%Y').date()
                rate_value = Decimal(fields[currency_rate_index]) / currency_rate_factor
                parsed_rates.append(
                    (
                        rate_date,
                        Money(rate_value, self.base_currency),
                    )
                )

        return parsed_rates


def parse_rate_properties(fields: list[str], currency_name: str) -> tuple[int | None, Decimal | None]:
    for i, v in enumerate(fields):
        parts = v.split(' ')
        if len(parts) != 2:
            continue
        if parts[1] == currency_name:
            return i, Decimal(parts[0])
    return None, None
