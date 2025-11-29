import time
from loguru import logger
import datetime as dt

from core.orchestrator import DataSourceConfig
from core.datacenter import DataCenterSrv
from core.algo_strat import AlgoStrategy
from core.execution import SignalExecution
from strategy.strat_method import CreateSignal


def algo_seq():
    ds = DataSourceConfig()
    ds.create_folder()
    strat_df = ds.load_info_dict()

    dcs = DataCenterSrv(strat_df)
    request_df = dcs.create_df()

    algo = AlgoStrategy(strat_df)
    algo.data_collect()

    gen_signal = CreateSignal(strat_df)
    signal_df = gen_signal.split_sub()

    signal_exec = SignalExecution(signal_df, bet_size)
    signal_exec.create_market_order()
    print(signal_df)
    print(bet_size)


def scheduler(dur_hrs: int | None = None, count_min: int = 60):
    start_time = dt.datetime.now()
    end_time = None if dur_hrs is None else start_time + dt.timedelta(hours=dur_hrs)
    count = 0
    next_time = start_time + dt.timedelta(minutes=count_min)
    logger.info(f'algo ({count_min}-MIN) start, end at {next_time.strftime("%H:%M:%S")}')

    try:
        while True:
            now = dt.datetime.now()
            if end_time is not None and now >= end_time:
                break
            count_dn_sec = count_min * 60
            last_shown_seconds = None

            while count_dn_sec >= 0:
                now = dt.datetime.now()
                if end_time is not None and now >= end_time:
                    break
                if now >= next_time:
                    count += 1
                    print(f'\nhello world ({count}) at {now.strftime("%H:%M:%S")}', flush=True)
                    next_time += dt.timedelta(minutes=count_min)
                    logger.info(f'algo ({count_min}-MIN) start, end at {next_time.strftime("%H:%M:%S")}')
                    algo_seq()
                mm, ss = divmod(count_dn_sec, 60)
                if count_dn_sec != last_shown_seconds:
                    print(f'\r{mm:02d}:{ss:02d} remaining     ', end='', flush=True)
                    last_shown_seconds = count_dn_sec

                time.sleep(1)
                count_dn_sec -= 1

            if end_time is not None and dt.datetime.now() >= end_time:
                break

    except KeyboardInterrupt:
        pass
    finally:
        print(f'\nbye & count: {count}')


if __name__ == '__main__':
    bet_size = {'BTC': 0.001, 'ETH': 0.01}
    scheduler(dur_hrs=None, count_min=1)