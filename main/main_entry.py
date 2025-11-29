import time
import datetime as dt

def scheduler(dur_hours: int | None = None):
    count = 0
    end_time = None if dur_hours is None else dt.datetime.now() + dt.timedelta(hours=dur_hours)
    last_shown_seconds = None
    last_hour_key = None

    try:
        while True:
            now = dt.datetime.now()
            if end_time is not None and now >= end_time:
                break
            next_hour = now.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
            remain = (next_hour - now).total_seconds()

            remaining_whole = int(remain)
            if remaining_whole > 3600:
                remaining_whole = 3600  # Cap at 60:00 if more than an hour (though this shouldn't happen)
            elif remaining_whole < 0:
                remaining_whole = 0

            # Update countdown display if seconds changed
            if remaining_whole != last_shown_seconds:
                mm, ss = divmod(remaining_whole, 60)
                # Use padding to overwrite any longer previous lines
                print(f'\r{mm:02d}:{ss:02d} remaining     ', end='', flush=True)
                last_shown_seconds = remaining_whole

            # At exactly 00:00 remaining, print "hello world" once per hour
            current_hour_key = now.replace(minute=0, second=0, microsecond=0)
            if remaining_whole == 0 and current_hour_key != last_hour_key:
                count += 1
                print(f'\nhello world ({count})', flush=True)
                last_hour_key = current_hour_key
                # Recalculate next_hour immediately for the next cycle
                next_hour = now.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
                continue  # Skip sleep to start next countdown immediately

            # Sleep until the next whole second
            now = dt.datetime.now()
            to_sleep = 1.0 - now.microsecond / 1_000_000.0
            time.sleep(max(0.0, to_sleep))

    except KeyboardInterrupt:
        pass
    finally:
        print(f'\nTotal hello world count: {count}')


if __name__ == '__main__':
    # Run indefinitely; pass a number to run for that many hours, e.g., scheduler(2)
    scheduler()