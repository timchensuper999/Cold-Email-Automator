"""
Runs the cold email pipeline on a recurring schedule.
Keep this running: python scheduler.py
"""

import json
import os
import time
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
import pytz

load_dotenv()

import database as db
import pipeline
import bounce_reply
import sheets_sync


def load_config():
    with open("config.json", encoding="utf-8") as f:
        return json.load(f)


def main_job():
    try:
        config = load_config()
        print(f"\n{'='*50}")
        print("Scheduled run: research + draft + send")
        print(f"{'='*50}")
        pipeline.run_full_cycle(config)
        sheets_sync.sync(config)
    except Exception as e:
        print(f"[scheduler] main_job failed, will retry next scheduled run: {e}")


def check_job():
    try:
        config = load_config()
        print(f"\n{'='*50}")
        print("Scheduled run: bounce + reply check")
        print(f"{'='*50}")
        bounce_reply.run_all()
        sheets_sync.sync(config)
    except Exception as e:
        print(f"[scheduler] check_job failed, will retry next scheduled run: {e}")


if __name__ == "__main__":
    db.init_db()
    config = load_config()
    sched_cfg = config["scheduling"]

    tz = pytz.timezone(sched_cfg["timezone"])
    send_time = sched_cfg["send_time"]
    hour, minute = send_time.split(":")
    interval_hours = sched_cfg["interval_hours"]

    scheduler = BlockingScheduler(timezone=tz)

    # Main pipeline job
    if interval_hours == 24:
        main_trigger = CronTrigger(hour=int(hour), minute=int(minute), timezone=tz)
        print(f"Main pipeline: daily at {send_time} {sched_cfg['timezone']}")
    else:
        main_trigger = IntervalTrigger(hours=interval_hours, timezone=tz)
        print(f"Main pipeline: every {interval_hours} hours")

    # misfire_grace_time defaults to 1 second in APScheduler — any jitter (a busy
    # process, a long-running previous job, brief system delay) beyond that causes
    # the run to be silently skipped rather than run late. Give both jobs a generous
    # grace window so a late fire still executes instead of vanishing until the next slot.
    scheduler.add_job(main_job, main_trigger, id="main_pipeline", misfire_grace_time=3600)

    # Bounce + reply check every 6 hours
    scheduler.add_job(
        check_job,
        IntervalTrigger(hours=6, timezone=tz),
        id="check_job",
        misfire_grace_time=3600,
    )

    print("Running first full cycle now...")
    main_job()

    # Bounce notifications aren't instant — give Gmail a moment to generate/deliver
    # them before checking, so the very first check doesn't race the sends it's
    # meant to catch (later periodic checks don't need this, they scan the whole
    # inbox regardless of timing).
    time.sleep(5)

    print("Running initial bounce/reply check...")
    check_job()

    print("\nScheduler started. Press Ctrl+C to stop.")
    scheduler.start()
