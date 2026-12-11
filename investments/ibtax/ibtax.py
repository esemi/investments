import argparse
import logging
import os
import sys

import pandas
from frozendict import frozendict  # type: ignore

from investments.calculators import compute_total_cost
from investments.data_providers import cbr, cnb, currency_rates
from investments.dividend import Dividend
from investments.fees import Fee
from investments.ibtax import country, report_presenter
from investments.interests import Interest
from investments.money import Money
from investments.report_parsers.ib import InteractiveBrokersReportParser
from investments.trades_fifo import FinishedTrade, TradesAnalyzer

REPORT_TYPES = frozendict(
    native=report_presenter.NativeReportPresenter,
    ndfl=report_presenter.NdflDetailsReportPresenter,
)

CURRENCY_CONVERTERS = frozendict(
    {
        country.CountryOfResidence.RU: cbr.ExchangeRatesRUB,
        country.CountryOfResidence.CZ: cnb.ExchangeRatesCZK,
    }
)


def prepare_trades_report(
    finished_trades: list[FinishedTrade],
    currency_converter: currency_rates.ExchangeRatesInt,
    country_specific: country.CountryOfResidence = country.CountryOfResidence.RU,
) -> pandas.DataFrame:
    """Расчёт финансового результата по закрытым сделкам.

    Общая методика расчёта расхода/дохода по сделке по НК РФ:
    [сумма сделки] * [курс валюты на дату поставки] +/- [сумма комиссий] * [курс валюты на дату сделки]

    Общая методика расчёта прибыли по сделке по НК Чешской Республики:
    ([сумма сделки] +/- [сумма комиссий]) * [курс валюты на дату закрытия сделки]

    """
    # расчёт в режиме доходы минус расходы, корректен для НК РФ
    income_and_expenses_mode = country_specific is country.CountryOfResidence.RU

    trade_date_column = 'trade_date'
    tax_date_column = 'settle_date'

    df = pandas.DataFrame(finished_trades, columns=finished_trades[0].fields)

    df[trade_date_column] = df[trade_date_column].dt.normalize()
    df['date'] = df[trade_date_column].dt.date
    df[tax_date_column] = pandas.to_datetime(df[tax_date_column])

    tax_years = df.groupby('N')[tax_date_column].max().map(lambda x: x.year).rename('tax_year')
    df = df.join(tax_years, how='left', on='N')

    df['fee'] = df.apply(lambda x: x['fee_per_piece'] * abs(x['quantity']), axis=1)
    df['settle_rate'] = df.apply(lambda x: currency_converter.get_rate(x['price'].currency, x[tax_date_column]), axis=1)
    df['total'] = df.apply(
        lambda x: compute_total_cost(x['quantity'], x['price'], x['fee_per_piece']),
        axis=1,
    )
    df['profit'] = df['total']
    profit = df.groupby('N')['profit'].sum().reset_index().set_index('N')
    df = df.join(profit, how='left', on='N', suffixes=('_delete', ''))
    df.loc[~df.index.isin(df.groupby('N')[trade_date_column].idxmax()), 'profit'] = 0

    empty_amount = Money(0, currency_converter.base_currency)
    if income_and_expenses_mode:
        df['price_local'] = df.apply(lambda x: currency_converter.convert_to_base_currency(x['price'], x[tax_date_column]), axis=1)
        df['fee_per_piece_local'] = df.apply(lambda x: currency_converter.convert_to_base_currency(x['fee_per_piece'], x[trade_date_column]), axis=1)
        df['fee_rate'] = df.apply(lambda x: currency_converter.get_rate(x['fee_per_piece'].currency, x[trade_date_column]), axis=1)
        df['total_local'] = df.apply(
            lambda x: compute_total_cost(x['quantity'], x['price_local'], x['fee_per_piece_local']),
            axis=1,
        )
        df['profit_local'] = df['total_local']
        profit_local = df.groupby('N')['profit_local'].sum().reset_index().set_index('N')
        df = df.join(profit_local, how='left', on='N', suffixes=('_delete', ''))
        df = df.drop(columns=['profit_local_delete'])

        df.loc[~df.index.isin(df.groupby('N')[trade_date_column].idxmax()), 'profit_local'] = empty_amount  # type: ignore[call-overload]

    else:
        df['rate'] = df['settle_rate']
        df['profit_local'] = df.apply(
            lambda x: currency_converter.convert_to_base_currency(x['profit'] or empty_amount, x[tax_date_column]),
            axis=1,
        )

    return df


def prepare_dividends_report(
    dividends: list[Dividend],
    currency_converter: currency_rates.ExchangeRatesInt,
    verbose: bool,
) -> pandas.DataFrame:
    operation_date_column = 'date'
    if not verbose:
        dividends = [x for x in dividends if x.amount.amount != 0 or x.tax.amount != 0]  # remove reversed dividends

    df_data = [(i + 1, x.ticker, pandas.to_datetime(x.date), x.amount, x.tax) for i, x in enumerate(dividends)]
    df = pandas.DataFrame(df_data, columns=['N', 'ticker', 'date', 'amount', 'tax_paid'])

    df['tax_year'] = df[operation_date_column].map(lambda x: x.year)
    df['rate'] = df.apply(lambda x: currency_converter.get_rate(x['amount'].currency, x[operation_date_column]), axis=1)
    df['amount_local'] = df.apply(lambda x: currency_converter.convert_to_base_currency(x['amount'], x[operation_date_column]), axis=1)
    df['tax_paid_local'] = df.apply(lambda x: currency_converter.convert_to_base_currency(x['tax_paid'], x[operation_date_column]), axis=1)
    df['tax_rate'] = df.apply(lambda x: round(x['tax_paid'].amount * 100 / x['amount'].amount, 2), axis=1)

    return df


def prepare_fees_report(fees: list[Fee], currency_converter: currency_rates.ExchangeRatesInt, verbose: bool) -> pandas.DataFrame:
    operation_date_column = 'date'
    df_data = [(i + 1, pandas.to_datetime(x.date), x.amount, x.description, x.date.year) for i, x in enumerate(fees)]
    df = pandas.DataFrame(df_data, columns=['N', operation_date_column, 'amount', 'description', 'tax_year'])

    df['rate'] = df.apply(lambda x: currency_converter.get_rate(x['amount'].currency, x[operation_date_column]), axis=1)
    df['amount_local'] = df.apply(lambda x: currency_converter.convert_to_base_currency(x['amount'], x[operation_date_column]), axis=1)

    if not verbose:
        df['abs_amount_del'] = df.apply(lambda x: abs(x.amount.amount), axis=1)
        df['currency_del'] = df.apply(lambda x: x.amount.currency, axis=1)
        df['sign_del'] = df.apply(lambda x: 1 if x.amount.amount > 0 else -1 if x.amount.amount < 0 else 0, axis=1)
        reversal_key = [operation_date_column, 'description', 'currency_del', 'abs_amount_del']
        df['reversal_number_del'] = df.groupby([*reversal_key, 'sign_del']).cumcount()
        df = df.drop_duplicates(subset=[*reversal_key, 'reversal_number_del'], keep=False)
        df = df.drop(columns=['abs_amount_del', 'currency_del', 'sign_del', 'reversal_number_del'])
        df['N'] = range(1, len(df) + 1)

    return df


def prepare_interests_report(interests: list[Interest], currency_converter: currency_rates.ExchangeRatesInt) -> pandas.DataFrame:
    operation_date_column = 'date'
    df_data = [(i + 1, pandas.to_datetime(x.date), x.amount, x.description, x.date.year) for i, x in enumerate(interests)]
    df = pandas.DataFrame(df_data, columns=['N', operation_date_column, 'amount', 'description', 'tax_year'])
    df['rate'] = df.apply(lambda x: currency_converter.get_rate(x['amount'].currency, x[operation_date_column]), axis=1)
    df['amount_local'] = df.apply(lambda x: currency_converter.convert_to_base_currency(x['amount'], x[operation_date_column]), axis=1)
    return df


def csvs_in_dir(directory: str):
    ret = []
    for filename in os.scandir(directory):
        if not filename.is_file():
            continue
        if not filename.name.lower().endswith('.csv'):
            continue
        ret.append(filename.path)
    return sorted(ret)


def parse_reports(activity_reports_dir: str, confirmation_reports_dir: str) -> InteractiveBrokersReportParser:
    parser_object = InteractiveBrokersReportParser()

    activity_reports = csvs_in_dir(activity_reports_dir)
    confirmation_reports = csvs_in_dir(confirmation_reports_dir)

    for apath in activity_reports:
        logging.info('Activity report %s', apath)
    for cpath in confirmation_reports:
        logging.info('Confirmation report %s', cpath)

    logging.info('start reports parse')
    parser_object.parse_csv(
        activity_csvs=activity_reports,
        trade_confirmation_csvs=confirmation_reports,
    )
    logging.info(f'end reports parse {parser_object}')

    return parser_object


def _parse_cli_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument('--activity-reports-dir', type=str, required=True, help='directory with InteractiveBrokers .csv activity reports')
    parser.add_argument('--confirmation-reports-dir', type=str, required=True, help='directory with InteractiveBrokers .csv confirmation reports')
    parser.add_argument('--cache-dir', type=str, default='.', help='directory for caching (CBR RUB exchange rates)')
    parser.add_argument('--years', type=lambda x: [int(v.strip()) for v in x.split(',')], default=[], help='comma separated years for final report, omit for all')
    parser.add_argument('--verbose', nargs='?', default=False, const=True, help='do not "prune" reversed dividends, show dividends tax percent, disable rounding & etc.')
    parser.add_argument('--quiet', nargs='?', default=False, const=True, help='suppress non-error messages')
    parser.add_argument('--report-type', type=str, default='native', choices=REPORT_TYPES.keys(), help='report type [native by default]')
    parser.add_argument(
        '--country',
        type=country.CountryOfResidence,
        default=country.CountryOfResidence.CZ,
        choices=list(country.CountryOfResidence),
        help='country of tax residence [cz by default]',
    )
    parser.add_argument('--save-to', type=str, default=None, help='filepath for save report')
    parser.add_argument('--disable-currency-convert', nargs='?', default=False, const=True, help='disable all currency conversions')

    args = parser.parse_args()
    if args.report_type == 'ndfl' and args.country is not country.CountryOfResidence.RU:
        parser.error('--report-type ndfl requires --country ru')
    return args


def main():
    sys.stdout.reconfigure(encoding='utf-8')

    args = _parse_cli_args()

    if args.verbose:
        logging.basicConfig(level=logging.INFO)
    elif args.quiet:
        logging.basicConfig(level=logging.ERROR)

    if os.path.abspath(args.activity_reports_dir) == os.path.abspath(args.confirmation_reports_dir):
        logging.error('--activity-reports-dir and --confirmation-reports-dir MUST be different directories')
        return

    parser_object = parse_reports(args.activity_reports_dir, args.confirmation_reports_dir)

    trades = parser_object.trades
    dividends = parser_object.dividends
    fees = parser_object.fees
    interests = parser_object.interests

    if not trades:
        logging.error('no trades found')
        return

    first_year = min(trades[0].trade_date.year, dividends[0].date.year) if dividends else trades[0].trade_date.year
    currency_converter = CURRENCY_CONVERTERS.get(args.country)(
        year_from=first_year - 1,
        cache_dir=args.cache_dir,
        sandbox_mode=args.disable_currency_convert,
    )

    dividends_report = prepare_dividends_report(dividends, currency_converter, args.verbose) if dividends else None
    fees_report = prepare_fees_report(fees, currency_converter, args.verbose) if fees else None
    interests_report = prepare_interests_report(interests, currency_converter) if interests else None

    analyzer = TradesAnalyzer(trades)
    finished_trades = analyzer.finished_trades
    portfolio = analyzer.final_portfolio

    trades_report = (
        prepare_trades_report(
            finished_trades,
            currency_converter,
            args.country,
        )
        if finished_trades
        else None
    )

    presenter = REPORT_TYPES.get(args.report_type)(args.verbose, args.save_to, args.country)
    presenter.prepare_report(trades_report, dividends_report, fees_report, interests_report, portfolio, args.years)
    presenter.present()


if __name__ == '__main__':
    main()
