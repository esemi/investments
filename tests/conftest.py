import pathlib
import re
from types import SimpleNamespace

import pytest

CNB_FIXTURES_DIR = pathlib.Path(__file__).parent / 'data' / 'cnb'
CNB_EMPTY_YEAR = 'Date|1 AUD|1 CNY|1 EUR|100 JPY|100 RUB|1 USD\n'


def _fake_cnb_get(url: str, *args, **kwargs) -> SimpleNamespace:
    """ČNB yearly rates from local fixtures (Q1 only); other years are empty."""
    match = re.search(r'year=(\d{4})', url)
    assert match is not None, url
    fixture = CNB_FIXTURES_DIR / f'{match.group(1)}.txt'
    text = fixture.read_text() if fixture.exists() else CNB_EMPTY_YEAR
    return SimpleNamespace(text=text, raise_for_status=lambda: None)


@pytest.fixture(autouse=True)
def cnb_offline(monkeypatch):
    """Tests never hit cnb.cz: it is unreachable from CI runners and slow anyway."""
    # replace module reference only inside cnb, the global `requests` stays untouched for other providers
    monkeypatch.setattr('investments.data_providers.cnb.requests', SimpleNamespace(get=_fake_cnb_get))
