"""
Клиент к API ЦБ РФ с курсами валют относительно рубля.

Необходим для перевода сумм сделок в других валютах в рубли по курсу ЦБ на дату поставки в соответствии с НК РФ

"""

import datetime
import xml.etree.ElementTree as ET

import requests

from investments.currency import Currency
from investments.data_providers.currency_rates import ExchangeRatesInt
from investments.money import Money


class ExchangeRatesRUB(ExchangeRatesInt):
    @property
    def base_currency(self) -> Currency:
        return Currency.RUB

    def get_cache_key(self, currency: Currency) -> str:
        return f'cbrates_{currency.name}_since{self._year_from}.cache'

    def _load_rates(self, currency: Currency) -> list[tuple[datetime.date, Money]]:
        """Загружаем курс запрошенной валюты из кеша или с cbr.ru."""
        end_date = (datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=1)).strftime('%d/%m/%Y')
        r = requests.get(f'https://www.cbr.ru/scripts/XML_dynamic.asp?date_req1=01/01/{self._year_from}&date_req2={end_date}&VAL_NM_RQ={currency.cbr_code}', timeout=30)

        tree = ET.fromstring(r.text)

        rates_data: list[tuple[datetime.date, Money]] = []
        for rec in tree.findall('Record'):
            assert rec.get('Id') == currency.cbr_code
            d = datetime.datetime.strptime(rec.attrib['Date'], '%d.%m.%Y').date()
            unit_rate = rec.findtext('VunitRate')
            if unit_rate is not None:
                rate = Money(unit_rate.replace(',', '.'), self.base_currency)
            else:
                value = rec.findtext('Value')
                nominal = rec.findtext('Nominal')
                assert isinstance(value, str)
                assert isinstance(nominal, str)
                rate = Money(value.replace(',', '.'), self.base_currency) / int(nominal)
            rates_data.append((d, rate))

        return rates_data
