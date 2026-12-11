# Investments
Библиотека для анализа брокерских отчетов + утилиты для подготовки налоговой отчетности (РФ и Чехия)

![Tests status](https://github.com/esemi/investments/workflows/tests/badge.svg)

Изначально форк [cdump/investments](https://github.com/cdump/investments), сейчас развивается отдельно и в первую очередь под налоговое резидентство Чехии (`--country cz` по умолчанию).

## Установка/обновление
Нужен Python 3.14+ и [pipx](https://pipx.pypa.io/stable/installation/):
```
$ pipx install git+https://github.com/esemi/investments.git
```
Обновление:
```
$ pipx upgrade investments-cz
```
Конкретная версия (тег или ветка):
```
$ pipx install --force git+https://github.com/esemi/investments.git@<tag>
```

После установки доступны команды `ibtax` и `ibdds`.

> **Внимание:** пакет `investments` на PyPI — это оригинальный проект cdump, в нём нет `--country cz`.
> Не ставьте его через `pip install investments`: оба пакета используют один и тот же модуль `investments`
> и затирают друг друга, если оказываются в одном окружении. pipx ставит каждую утилиту в отдельное окружение,
> поэтому конфликта нет.

## Утилита ibtax
Расчет прибыли Interactive Brokers для уплаты налогов. По умолчанию считает для налоговых резидентов Чехии (`--country cz`),
режим для резидентов РФ включается через `--country ru`.

### ibtax для Чехии (по умолчанию)
- расчёт финансового результата в соответствии с налоговым кодексом ЧР - прибыль в валюте переводится в кроны по курсу на дату закрытия сделки
- конвертация по курсу [ČNB](https://www.cnb.cz/cs/financni-trhy/devizovy-trh/kurzy-devizoveho-trhu/kurzy-devizoveho-trhu/index.html)
- поддержка валют USD, RUB, EUR, AUD, GBP, CAD, CZK, DKK, HKD, HUF, KRW, NOK, PLN, SGD, ZAR, SEK, CHF, TRY, CNH

*Пример отчета:*
![ibtax report example](./images/ibtax_cz.jpg)

### ibtax для РФ (`--country ru`)
- расчёт финансового результата в соответствии с НК РФ - доходы минус расходы 
- расчет сделок по методу ФИФО, учет даты расчетов (settle date)
- конвертация по курсу ЦБ РФ
- поддержка валют USD, RUB, EUR, AUD, GBP, CAD, CZK, DKK, HKD, HUF, YEN, KRW, NOK, PLN, SGD, ZAR, SEK, CHF, TRY, CNH
- раздельный результат сделок по акциям и опционам + дивиденды
- учёт начисленных процентов на остаток по счету
- учёт комиссий по сделкам
- подготовка пояснительной записки к 3-НДФЛ в PDF формате
- пока **НЕ** поддерживаются сплиты
- пока **НЕ** поддерживаются сделки Forex, сделка пропускается и выводится сообщение о том, что это может повлиять на итоговый отчет

*Пример отчета:*
![ibtax report example](./images/ibtax_2020.jpg)


### Запуск
```
$ ibtax --activity-reports-dir /path/to/activity/dir --confirmation-reports-dir /path/to/confirmation/dir
```
Отчеты `activity` & `confirmation` должны:
- быть выгружены из IB в формате CSV
- лежать в разных директориях (см. *Подготовка отчетов Interactive Brokers*)

#### Просмотр неокругленных цифр в расчётах
```
$ ibtax --verbose ...
```

#### Экспорт отчёта в pdf файл
```
$ ibtax --save-to /path/to/ibtax-report.pdf ...
```

#### Расчёт для резидентов РФ
```
$ ibtax --country ru ...
```

#### Подготовка пояснительной записки с расчётами для подачи 3-НДФЛ (только РФ)
```
$ ibtax --country ru --years=2020 --report-type ndfl --save-to /path/to/ibtax-report.pdf ...
```


## Утилита ibdds
Утилита для подготовки отчёта о движении денежных средств по счетам у брокера Interactive Brokers (USA) для резидентов РФ

- выводит отчёт по каждой валюте счёта отдельно
- вывод максимально приближен к форме отчёта о ДДС

*Пример отчета:*
![ibdds report example](./images/ibdds_2020.png)

### Запуск
```
$ ibdds --activity-report-filepath /path/to/activity/report.csv
```
Отчет `activity` должен:
- быть выгружен из IB в формате CSV
- отражать активность за один год (см. *Подготовка отчетов Interactive Brokers*)


## Подготовка отчетов Interactive Brokers
Для работы нужно выгрузить из [личного кабинета](https://www.interactivebrokers.co.uk/sso/Login) два типа отчетов: *Activity statement* (сделки, дивиденды, информация по инструментам и т.п.) и *Trade Confirmation* (settlement date, необходимая для правильной конвертации сумм по курсу ЦБ)

Отчёты должны быть названы так, чтобы сортировались естественным образом по годам начиная от старого к новому. Такого можно достичь называя файл номером года (например 2019.csv).

### Activity statement
Для загрузки нужно перейти в **Reports / Tax Docs** > **Default Statements** > **Activity**

Выбрать `Format: CSV` и скачать данные за все доступное время (`Perioid: Annual` для прошлых лет + `Period: Year to Date` для текущего года)

**Обязательно выгрузите отчеты за все время существования вашего счета!**

![Activity Statement](./images/ib_report_activity.jpg)

### Trade Confirmation

Для загрузки нужно перейти в **Reports / Tax Docs** > **Flex Queries** > **Trade Confirmation Flex Query** и создать новый тип отчетов, выбрав в **Sections** > **Trade Confirmation** все пункты в группе **Executions**, остальные настройки - как на скриншоте:

![Trade Confirmation Flex Query](./images/ib_trade_confirmation_settings.jpg)

После этого в **Reports / Tax Docs** > **Custom Statements** выгрузите отчеты **за все время существования вашего счета**, используя `Custom date range` периодами по 1 году (больше IB поставить не дает):


![Trade Confirmation Statement](./images/ib_report_trade_confirmation.jpg)


## Разворачивание проекта для внесения изменений

- Install [poetry](https://python-poetry.org/docs/#installation) 2.x
- Clone & modify & run

```
$ git clone https://github.com/esemi/investments

$ cd investments

$ poetry install
$ poetry run ibtax
usage: ibtax [-h] --activity-reports-dir ACTIVITY_REPORTS_DIR --confirmation-reports-dir CONFIRMATION_REPORTS_DIR [--cache-dir CACHE_DIR] [--years YEARS] [--verbose]
ibtax: error: the following arguments are required: --activity-reports-dir, --confirmation-reports-dir

$ %apply u changes here%

$ poetry run ibtax # run updated version
$ poetry run pytest
$ poetry run ruff check investments tests && poetry run ruff format investments tests
$ poetry run mypy investments
```

Проект ставится в окружение poetry в editable-режиме. Если в этом же окружении оказался пакет `investments` с PyPI,
снесите его (`pip uninstall investments`) и повторите `poetry install`.

## Релиз
Пуш тега вида `X.Y.Z` запускает GitHub Actions: тесты, сборка wheel и GitHub Release с артефактами.
В PyPI пакет не публикуется.
