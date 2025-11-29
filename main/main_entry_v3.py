import asyncio
import datetime as dt
from loguru import logger

from core.orchestrator import DataSourceConfig
from core.datacenter import DataCenterSrv
from core.algo_strat import AlgoStrategy
from core.execution import SignalExecution
from strategy.strat_method import CreateSignal


BET_SIZE = {
    'BTC': 0.001,
    'ETH': 0.01,
}


def algo_seq():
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


def next_XX_15(now: dt.datetime | None = None):
    if now is None:
        now = dt.datetime.utcnow()
    run_time = now.replace(minute=15, second=0, microsecond=0)
    if now >= run_time:
        run_time = run_time + dt.timedelta(hours=1)
    wait_seconds = max((run_time - now).total_seconds(), 0.0)
    logger.debug(
        'next_XX_15: now(UTC)={}, run_time(UTC)={}, wait_seconds={}',
        now,
        run_time,
        wait_seconds,
    )
    return wait_seconds


async def main():
    logger.info('Starting unified scheduler + algo program at (UTC) {}', dt.datetime.utcnow())
    try:
        while True:
            now = dt.datetime.utcnow()
            wait_seconds = next_XX_15(now)
            target_run_time = now + dt.timedelta(seconds=wait_seconds)

            logger.info(
                'Next algo_seq scheduled at (UTC) {} (in {:.1f} seconds / {:.2f} minutes)',
                target_run_time,
                wait_seconds,
                wait_seconds / 60.0,
            )

            # This sleep is where SIGINT/KeyboardInterrupt will typically hit.
            await asyncio.sleep(wait_seconds)

            try:
                trigger_time = dt.datetime.utcnow()
                logger.info('Triggering algo_seq at (UTC) {}', trigger_time)
                await asyncio.to_thread(algo_seq)
            except Exception as e:
                logger.exception('algo_seq run failed: {}', e)

    except asyncio.CancelledError:
        # This is raised if the task running main() is cancelled
        logger.warning('Main scheduler task was cancelled; shutting down gracefully...')
        raise  # Let asyncio.run handle final cleanup
    except KeyboardInterrupt:
        # Optional: if you want direct handling here instead of only in __main__
        logger.warning('KeyboardInterrupt received in main(); stopping scheduler loop...')


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning('KeyboardInterrupt received; program terminated.')
    except Exception as e:
        logger.exception('Fatal error in main program: {}', e)