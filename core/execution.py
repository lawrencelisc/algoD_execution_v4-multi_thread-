import time
import ccxt
import os
import gc
import sys
import pandas as pd
from loguru import logger

from pathlib import Path
from datetime import datetime, timezone
from ccxt.base.exchange import Exchange
from core.orchestrator import DataSourceConfig
from utils.trade_record import TradeRecord

class SignalExecution:
    # constant
    strat_folder = Path('..') / 'data' / 'StratData'
    signal_folder = Path('..') / 'data' / 'Signal'
    prev_signal_filename = 'prev_signal_table.csv'
    signal_filename = 'signal_table.csv'
    signal_plus_filename = 'signal_table_plus.csv'
    prev_signal_path = signal_folder / prev_signal_filename
    signal_path = signal_folder / signal_filename
    signal_plus_path = signal_folder / signal_plus_filename



    def __init__(self, signal_df: pd.DataFrame, bet_size: dict):
        self.signal_df = signal_df
        self.bet_size = bet_size
        return None


    def get_exchange_info(self, symbol: str):
        try:
            bybit_cfg = DataSourceConfig()
            bybit_api = bybit_cfg.load_bybit_api_config(symbol)
            self.bybit = ccxt.bybit({
                'apiKey': bybit_api[symbol + '_HR_API_KEY'],
                'secret': bybit_api[symbol + '_HR_SECRET_KEY'],
                'options': {'adjustForTimeDifference': True},
            })
            self.markets = self.bybit.load_markets()
        except Exception as e:
            logger.exception('Failed to load exchange info for %s: %s', symbol, e)
            raise
        market_symbol = f'{symbol}/USDT:USDT'
        try:
            market = self.markets[market_symbol]
            return market
        except KeyError:
            logger.error('No matching market for %s', symbol)
            return None


    def get_pos_status(self, symbol: str):
        # initialization
        leverage: int = 1
        product_symbol = f'{symbol}USDT'

        market = self.get_exchange_info(symbol)
        position_info_dict: dict = self.bybit.fetch_positions(product_symbol)[0]['info']
        current_leverage = float(position_info_dict.get('leverage', 0))
        if current_leverage != leverage:
            try:
                self.bybit.set_leverage(leverage, product_symbol)
            except ccxt.BadRequest as exc:
                if 'leverage not modified' not in str(exc):
                    raise

        print(position_info_dict)
        side: str = position_info_dict.get('side')
        pos_size: float = abs(float(position_info_dict.get('size')))
        markPrice: str = position_info_dict.get('markPrice')
        balance = self.bybit.fetch_balance()
        logger.debug(f"Raw balance: {balance}")

        if balance is None:
            raise RuntimeError("fetch_balance() returned None")

        usdt_info = balance.get('USDT')
        if usdt_info is None:
            raise RuntimeError(f"'USDT' key missing in balance: {balance}")

        usdt_bal_raw = usdt_info.get('total')
        if usdt_bal_raw is None:
            raise RuntimeError(f"'total' field missing in USDT balance: {usdt_info}")

        usdt_bal: float = float(usdt_bal_raw)
        logger.info(f'Product symbol ({product_symbol}), '
                    f'current price: {markPrice} usdt. '
                    f'USDT Account balance = {str(usdt_bal)}')

        time.sleep(0.05)
        gc.collect()
        pos_status = {
            'product_symbol': product_symbol,
            'leverage': leverage,
            'side': side,
            'pos_size': pos_size,
            'usdt_bal': usdt_bal,
            'markPrice': markPrice
        }
        return pos_status


    def prev_signal_df(self):
        signal_df = self.signal_df
        file_exists = os.path.isfile(self.prev_signal_path)
        if os.path.exists(self.prev_signal_path):
            try:
                prev_signal_df = pd.read_csv(self.prev_signal_path)
            except pd.errors.EmptyDataError:
                prev_signal_df = pd.DataFrame()
                logger.error(f'Failed to read existing CSV {self.prev_signal_filename}: {e}')
        else:
            prev_signal_df = signal_df.copy()
            prev_signal_df['signal'] = 0

        signal_df.to_csv(self.prev_signal_path, index=False)
        signal_df_s1 = prev_signal_df.copy()
        signal_df_s1 = signal_df_s1.reset_index()
        signal_df_s1.rename(columns={'date': 'date_s1', 'signal': 'signal_s1'}, inplace=True)
        signal_df_s1 = signal_df_s1.drop(columns=['name', 'symbol', 'saved_csv'])
        return signal_df_s1


    def create_market_order(self):
        signal_df = self.signal_df
        signal_df_s1 = self.prev_signal_df()
        trade = TradeRecord(self.signal_df)
        hr_traded = trade.hr_traded()
        print('hr_traded ?????????????', hr_traded)

        result_signal_df = pd.concat([signal_df.reset_index(), signal_df_s1], axis=1)
        result_signal_df.drop(columns=['index', 'index'], inplace=True)
        result_signal_df = result_signal_df[['date', 'date_s1', 'name', 'symbol', 'saved_csv', 'signal', 'signal_s1']]
        result_signal_df['signal_plus'] = (result_signal_df['signal_s1'].astype(str) +
                                           result_signal_df['signal'].astype(str))
        print(result_signal_df)
        print('===================== result_signal_df =====================')
        file_exists = os.path.isfile(self.signal_plus_path)
        result_signal_df.to_csv(
            self.signal_plus_path,
            mode='a',
            index=False,
            header=not file_exists
        )

        nowtime_str = pd.Timestamp.today().strftime('%Y-%m-%d %H:%M:%S')
        unix_now = int(pd.Timestamp.utcnow().timestamp())
        last_ts = result_signal_df['date'].iloc[-1]
        unix_existing_ts = int(pd.to_datetime(last_ts)
                           .tz_localize('UTC')
                           .tz_convert('Asia/Hong_Kong')
                           .timestamp()
                           )
        diff_ts_hrs = (unix_now - unix_existing_ts) > (75 * 60)

        # mapping from signal_plus to human‑readable bucket
        signal_map = {
            '11': 'L/L', '10': 'L/0', '1-1': 'L/S',
            '01': '0/L', '00': '0/0', '0-1': '0/S',
            '-11': 'S/L', '-10': 'S/0', '-1-1': 'S/S'
        }

        # the full, desired column order
        cols = ['L/L', 'L/0', 'L/S', '0/L', '0/0', '0/S', 'S/L', 'S/0', 'S/S']

        exec_list_df = (
            result_signal_df
            .assign(signal_bulk=lambda d: d['signal_plus'].map(signal_map))
            .assign(signal_bulk=lambda d: pd.Categorical(d['signal_bulk'], categories=cols, ordered=False))
            .pivot_table(
                index='symbol',
                columns='signal_bulk',
                values='signal',
                aggfunc='count',
                fill_value=0,
                observed=False
            )
            .reindex(columns=cols, fill_value=0)  # keep fixed order
            .rename_axis('index', axis=1)
            .reset_index()
        )
        print(exec_list_df)

        print('################## hr_trade ??????: ', hr_traded)
        hr_traded = False                         # bypass for trade
        # hr_traded = True                          # bypass not trade

        if (not hr_traded):
            for _, row in exec_list_df.iterrows():
                symbol: str = row['symbol']
                total_bet: float = 0
                bet_size = float(self.bet_size.get(symbol, 0))
                pos_status: dict = self.get_pos_status(symbol)

                symbol: str = symbol
                leverage: float = pos_status['leverage']
                side: str = pos_status['side']
                pos_size: float = pos_status['pos_size']
                usdt_bal: float = pos_status['usdt_bal']
                markPrice: float = pos_status['markPrice']
                print(f'symbol: {symbol} / leverage: {leverage} / side: {side}'
                      f'pos_size: {pos_size} / usdt_bal: {usdt_bal} / markPrice: {markPrice}')

                # Trading signal >>>>>>>>>>>>> L/L
                if (int(row['L/L']) > 0):
                    print('L/L: ', row['L/L'])
                    logger.info('check account status whether has LONG side')

                # Trading signal >>>>>>>>>>>>> L/0
                if (int(row['L/0']) > 0):
                    print('L/0: ', row['L/0'])
                    print('LONG side > flat')
                    total_bet = int(row['L/0']) * bet_size
                    record_df = trade.trade_short(symbol, total_bet)
                    print(record_df)

                    after_signal_df = result_signal_df[
                        (result_signal_df['symbol'] == symbol) &
                        (result_signal_df['signal_plus'] == '10')
                        ]

                    trade.trade_record_combine(after_signal_df, record_df)

                # Trading signal >>>>>>>>>>>>> L/S
                if (int(row['L/S']) > 0):
                    print('L/S: ', row['L/S'])
                    print('LONG side > flat > SHORT side')
                    total_bet = int(row['L/S']) * bet_size * 2
                    record_df = trade.trade_short(symbol, total_bet)
                    print(record_df)

                    after_signal_df = result_signal_df[
                        (result_signal_df['symbol'] == symbol) &
                        (result_signal_df['signal_plus'] == '1-1')
                        ]

                    trade.trade_record_combine(after_signal_df, record_df)

                # Trading signal >>>>>>>>>>>>> 0/L
                if (int(row['0/L']) > 0):
                    print('0/L: ', row['0/L'])
                    print('check account status, flat > LONG side')
                    total_bet = int(row['0/L']) * bet_size
                    print('total_bet: ', total_bet)
                    record_df = trade.trade_long(symbol, total_bet)
                    print(record_df)

                    after_signal_df = result_signal_df[
                        (result_signal_df['symbol'] == symbol) &
                        (result_signal_df['signal_plus'] == '01')
                        ]

                    trade.trade_record_combine(after_signal_df, record_df)

                # Trading signal >>>>>>>>>>>>> 0/0
                if (int(row['0/0']) > 0):
                    print('0/0: ', row['0/0'])
                    logger.info('check account status that has empty side')

                # Trading signal >>>>>>>>>>>>> 0/S
                if (int(row['0/S']) > 0):
                    print('0/S: ', row['0/S'])
                    print('check account status, flat > SHORT side')
                    total_bet = int(row['0/S']) * bet_size
                    record_df = trade.trade_short(symbol, total_bet)
                    print(record_df)

                    after_signal_df = result_signal_df[
                        (result_signal_df['symbol'] == symbol) &
                        (result_signal_df['signal_plus'] == '0-1')
                        ]

                    trade.trade_record_combine(after_signal_df, record_df)

                # Trading signal >>>>>>>>>>>>> S/L
                if (int(row['S/L']) > 0):
                    print('S/L: ', row['S/L'])
                    print('SHORT side > flat > LONG side')
                    total_bet = int(row['S/L']) * bet_size * 2
                    print('total_bet: ', total_bet)
                    record_df = trade.trade_long(symbol, total_bet)
                    print(record_df)

                    after_signal_df = result_signal_df[
                        (result_signal_df['symbol'] == symbol) &
                        (result_signal_df['signal_plus'] == '-11')
                        ]

                    trade.trade_record_combine(after_signal_df, record_df)

                # Trading signal >>>>>>>>>>>>> S/0
                if (int(row['S/0']) > 0):
                    print('S/0: ', row['S/0'])
                    print('SHORT side > flat')
                    total_bet = int(row['S/0']) * bet_size
                    print('total_bet: ', total_bet)
                    record_df = trade.trade_long(symbol, total_bet)
                    print(record_df)

                    after_signal_df = result_signal_df[
                        (result_signal_df['symbol'] == symbol) &
                        (result_signal_df['signal_plus'] == '-10')
                        ]
                    trade.trade_record_combine(after_signal_df, record_df)

                # Trading signal >>>>>>>>>>>>> S/S
                if (int(row['S/S']) > 0):
                    print('S/S: ', row['S/S'])
                    logger.info('check account status whether has SHORT side')
        else:
            logger.info('No trade within hour')