"""pipeline.py — IPL ETL Orchestrator"""
import argparse, sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config import SCHEDULE_HOUR, SCHEDULE_MINUTE
from src.extractor import ExtractResult, run_extract
from src.loader import LoadResult, run_load
from src.logger import get_logger
from src.reporter import build_report
from src.transformer import TransformResult, run_transform

log = get_logger("pipeline")

def run_pipeline(skip_extract=False, force=False):
    run_start = datetime.now()
    log.info("="*60)
    log.info(f"PIPELINE RUN STARTED  {run_start.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("="*60)
    er = ExtractResult(); tr = TransformResult(); lr = LoadResult()

    if skip_extract:
        log.info("STEP 1/3  Extract — SKIPPED")
        er.success = True; er.new_data = True
    else:
        log.info("STEP 1/3  Extract")
        er = run_extract()
        if not er.success:
            log.error(f"Extract failed: {er.error}")
            _finish(er,tr,lr,run_start); return False
        if not er.new_data and not force:
            log.info("No new data — skipping processing.")
            _finish(er,tr,lr,run_start); return True

    log.info("STEP 2/3  Transform")
    tr = run_transform()
    if not tr.success:
        log.error(f"Transform failed: {tr.error}")
        _finish(er,tr,lr,run_start); return False

    log.info("STEP 3/3  Load")
    lr = run_load(tr)
    _finish(er,tr,lr,run_start)
    return lr.success

def _finish(er, tr, lr, run_start):
    run_end  = datetime.now()
    duration = (run_end-run_start).total_seconds()
    label    = "COMPLETE" if lr.success else "FINISHED WITH ISSUES"
    log.info("="*60)
    log.info(f"PIPELINE {label}  {duration:.1f}s")
    log.info("="*60)
    try:
        rp = build_report(er, tr, lr, run_start, run_end)
        log.info(f"Report: {rp}")
    except Exception as e:
        log.warning(f"Reporter failed (non-fatal): {e}")

def start_scheduler(skip_extract=False, force=False):
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        log.error("APScheduler not installed: pip install apscheduler"); sys.exit(1)
    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(run_pipeline, CronTrigger(hour=SCHEDULE_HOUR, minute=SCHEDULE_MINUTE),
        kwargs={"skip_extract":skip_extract,"force":force},
        id="ipl_daily", misfire_grace_time=3600, coalesce=True)
    log.info(f"Scheduler started. Daily at {SCHEDULE_HOUR:02d}:{SCHEDULE_MINUTE:02d} IST. Ctrl+C to stop.")
    run_pipeline(skip_extract=skip_extract, force=force)
    try: scheduler.start()
    except (KeyboardInterrupt, SystemExit): log.info("Scheduler stopped.")

def main():
    p = argparse.ArgumentParser(description="IPL ETL Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pipeline.py --run-now                     # download + process
  python pipeline.py --run-now --skip-extract      # use existing raw files
  python pipeline.py --run-now --force             # process even if no new data
  python pipeline.py --schedule                    # start daily scheduler
        """)
    p.add_argument("--run-now",      action="store_true", help="Single run and exit")
    p.add_argument("--schedule",     action="store_true", help="Start daily scheduler")
    p.add_argument("--skip-extract", action="store_true", help="Skip Kaggle download")
    p.add_argument("--force",        action="store_true", help="Process even if no new data")
    args = p.parse_args()
    if args.run_now:
        ok = run_pipeline(skip_extract=args.skip_extract, force=args.force)
        sys.exit(0 if ok else 1)
    elif args.schedule:
        start_scheduler(skip_extract=args.skip_extract, force=args.force)
    else:
        p.print_help()

if __name__ == "__main__":
    main()
