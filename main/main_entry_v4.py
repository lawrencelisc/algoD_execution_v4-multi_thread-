import pytz
import time
import datetime as dt

from datetime import datetime
from loguru import logger

from core.orchestrator import DataSourceConfig
from core.datacenter import DataCenterSrv
from core.algo_strat import AlgoStrategy
from core.execution import SignalExecution
from strategy.strat_method import CreateSignal


def algo_seq(BET_SIZE):
    start_time = dt.datetime.utcnow()
    logger.info('Starting algo_seq at (UTC) {}', start_time)

    # 1. Load strategy configuration
    ds = DataSourceConfig()
    ds.create_folder()
    strat_df = ds.load_info_dict()
    logger.info('Loaded strategy configuration with {} rows', len(strat_df))

    # 2. Build request / data frame
    dcs = DataCenterSrv(strat_df)
    request_df = dcs.create_df()
    logger.info(
        'Created request_df with shape {}',
        getattr(request_df, 'shape', None)
    )

    # 3. Collect market data
    algo = AlgoStrategy(strat_df)
    algo.data_collect()
    logger.info('Data collection completed')

    # 4. Generate trading signals
    gen_signal = CreateSignal(strat_df)
    signal_df = gen_signal.split_sub()
    logger.info('Generated {} signals', len(signal_df))

    # 5. Execute signals with per-symbol bet sizes
    signal_exec = SignalExecution(signal_df, BET_SIZE)
    signal_exec.create_market_order()
    logger.info('Executed market orders with bet_size mapping: {}', BET_SIZE)

    # Optional: debug / inspection
    logger.debug('Signal DF:\n{}', signal_df)

    end_time = dt.datetime.utcnow()
    logger.info('algo_seq finished at (UTC) {} (duration: {})', end_time, end_time - start_time)


def next_scheduler(xx_min):
    time.sleep(0.5)
    now_dt = dt.datetime.now(tz=pytz.UTC)
    next_hour = (now_dt + dt.timedelta(hours=1)).hour
    next_runtime = now_dt.replace(
        hour=next_hour,
        minute=xx_min,
        second=0,
        microsecond=0
    )
    logger.info(f"next runtime schedule: {next_runtime} in UTC time")
    return next_runtime


def scheduler(xx_min: int, BET_SIZE):
    count: int = 1
    try:
        while True:
            utc_now_dt = dt.datetime.now(tz=pytz.UTC)
            utc_now_hr: int = utc_now_dt.hour
            utc_now_min: int = utc_now_dt.minute
            utc_now_sec: int = utc_now_dt.second
            if (utc_now_min == xx_min) and (utc_now_sec == 0):
                logger.info(f'Start algo, UTC time={str(datetime.now(tz=pytz.UTC))}, count #: {count}')
                algo_seq(BET_SIZE)
                next_scheduler(xx_min)
                count += 1
            time.sleep(1)
        return
    except:
        pass


if __name__ == '__main__':
    BET_SIZE = {'BTC': 0.001, 'ETH': 0.01, }
    xx_min: int = 15
    try:
        logger.info('Starting unified scheduler + algo program at (UTC) {}', dt.datetime.utcnow())
        scheduler(xx_min, BET_SIZE)
    except KeyboardInterrupt:
        logger.warning('KeyboardInterrupt received; program terminated.')
    except Exception as e:
        logger.exception('Fatal error in main program: {}', e)