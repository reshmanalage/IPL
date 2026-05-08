# IPL Pipeline — All Source Files
# Root: C:\Users\Admin\Downloads\New folder\IPL Pipeline
# ─────────────────────────────────────────────────────────────────────────────
# Copy each file's content into a new file at the path shown above the block.
# ─────────────────────────────────────────────────────────────────────────────


# ===========================================================================
# FILE 1 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\__init__.py
# ===========================================================================

# src package


# ===========================================================================
# FILE 2 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\config.py
# ===========================================================================

"""config.py — all pipeline settings. Edit this file to change any behaviour."""
import os
from pathlib import Path

BASE_DIR       = Path(__file__).resolve().parent.parent
DATA_RAW       = BASE_DIR / "data" / "raw"
DATA_PROCESSED = BASE_DIR / "data" / "processed"
DATA_ARCHIVE   = BASE_DIR / "data" / "archive"
LOGS_DIR       = BASE_DIR / "logs"
REPORTS_DIR    = BASE_DIR / "reports"
DB_PATH        = DATA_PROCESSED / "ipl.db"

KAGGLE_DATASET  = "patrickb1912/ipl-complete-dataset-20082020"
KAGGLE_ZIP_NAME = "ipl-complete-dataset-20082020.zip"
EXPECTED_FILES  = ["matches.csv", "deliveries.csv"]

SCHEDULE_HOUR   = 6      # 06:00 IST daily
SCHEDULE_MINUTE = 0

RARE_VENUE_THRESHOLD = 5  # venues with fewer matches grouped as "Other"

TEAM_MAP = {
    "Delhi Daredevils":        "Delhi Capitals",
    "Deccan Chargers":         "Sunrisers Hyderabad",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
    "Kings XI Punjab":         "Punjab Kings",
    "Gujarat Lions":           "Gujarat Titans",
}

LOG_LEVEL        = "INFO"
LOG_MAX_BYTES    = 5 * 1024 * 1024   # 5 MB per file
LOG_BACKUP_COUNT = 3                  # keep 3 rotated log files

# Optional email alerts — set these as environment variables or fill in here
NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "")
SMTP_HOST    = os.getenv("SMTP_HOST",    "smtp.gmail.com")
SMTP_PORT    = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER    = os.getenv("SMTP_USER",    "")
SMTP_PASS    = os.getenv("SMTP_PASS",    "")


# ===========================================================================
# FILE 3 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\logger.py
# ===========================================================================

"""logger.py — rotating file + console logger used by every module."""
import logging
import sys
from logging.handlers import RotatingFileHandler
from datetime import date


def get_logger(name: str = "ipl_pipeline") -> logging.Logger:
    """Return a named logger wired to stdout and a rotating daily log file."""
    from src.config import LOGS_DIR, LOG_LEVEL, LOG_MAX_BYTES, LOG_BACKUP_COUNT

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"pipeline_{date.today()}.log"

    logger = logging.getLogger(name)
    if logger.handlers:
        return logger   # already configured

    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler — INFO and above
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    ch.setLevel(logging.INFO)

    # Rotating file handler — DEBUG and above
    fh = RotatingFileHandler(
        log_file,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    fh.setFormatter(fmt)
    fh.setLevel(logging.DEBUG)

    logger.addHandler(ch)
    logger.addHandler(fh)
    logger.propagate = False
    return logger


# ===========================================================================
# FILE 4 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\extractor.py
# ===========================================================================

"""
extractor.py — Step 1: Extract

Downloads the IPL dataset from Kaggle, detects whether new data exists
(via SHA-256 hash + row count comparison), archives the previous raw files,
and unzips the new CSVs into data/raw/.
"""
import hashlib
import json
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from src.config import (
    DATA_ARCHIVE, DATA_RAW, EXPECTED_FILES,
    KAGGLE_DATASET, KAGGLE_ZIP_NAME,
)
from src.logger import get_logger

log = get_logger("extractor")


@dataclass
class ExtractResult:
    success:       bool               = False
    new_data:      bool               = False
    row_deltas:    Dict[str, int]     = field(default_factory=dict)
    file_paths:    Dict[str, Path]    = field(default_factory=dict)
    error:         Optional[str]      = None
    downloaded_at: Optional[datetime] = None


def _file_hash(path: Path) -> str:
    """SHA-256 of a file — used to detect genuine dataset updates."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _row_count(path: Path) -> int:
    """Fast line count without loading the entire CSV into memory."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f) - 1   # subtract header row


def _load_state(state_file: Path) -> dict:
    return json.load(open(state_file)) if state_file.exists() else {}


def _save_state(state_file: Path, state: dict) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    json.dump(state, open(state_file, "w"), indent=2)


def run_extract() -> ExtractResult:
    """
    Download latest IPL data from Kaggle.
    Returns ExtractResult — check .success and .new_data before proceeding.
    """
    result = ExtractResult()
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    DATA_ARCHIVE.mkdir(parents=True, exist_ok=True)

    state_file = DATA_RAW / ".pipeline_state.json"
    prev_state = _load_state(state_file)
    zip_path   = DATA_RAW / KAGGLE_ZIP_NAME

    log.info(f"Downloading: {KAGGLE_DATASET}")
    try:
        proc = subprocess.run(
            [
                "kaggle", "datasets", "download",
                "-d", KAGGLE_DATASET,
                "-p", str(DATA_RAW),
                "--force",
            ],
            capture_output=True, text=True, timeout=300,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
        log.info("Download complete.")

    except FileNotFoundError:
        result.error = (
            "kaggle CLI not found.\n"
            "Fix: pip install kaggle  then place kaggle.json at %USERPROFILE%\\.kaggle\\kaggle.json"
        )
        log.error(result.error)
        return result

    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        result.error = str(exc)
        log.warning(f"Download failed: {exc}  —  falling back to existing files.")
        if not all((DATA_RAW / f).exists() for f in EXPECTED_FILES):
            return result   # no fallback available

    if not zip_path.exists():
        # Kaggle may have extracted directly without a ZIP
        if all((DATA_RAW / f).exists() for f in EXPECTED_FILES):
            for f in EXPECTED_FILES:
                result.file_paths[f] = DATA_RAW / f
            result.success = True
            result.new_data = True
            log.info("Raw files present (no ZIP) — treating as new data.")
        else:
            result.error = f"ZIP not found at {zip_path}"
            log.error(result.error)
        return result

    # ── Compare ZIP hash to detect real changes ───────────────────────────────
    new_hash  = _file_hash(zip_path)
    prev_hash = prev_state.get("zip_hash", "")

    if new_hash == prev_hash:
        log.info("ZIP hash unchanged — dataset has not been updated on Kaggle.")
        for f in EXPECTED_FILES:
            fp = DATA_RAW / f
            if fp.exists():
                result.file_paths[f] = fp
        result.success  = True
        result.new_data = False
        return result

    log.info(f"New ZIP detected (hash: {new_hash[:12]}…)")

    # ── Archive old raw files before overwriting ──────────────────────────────
    ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
    arc = DATA_ARCHIVE / ts
    for f in EXPECTED_FILES:
        src = DATA_RAW / f
        if src.exists():
            arc.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, arc / f)
    if arc.exists():
        log.info(f"Previous files archived to data\\archive\\{ts}\\")

    # ── Unzip ─────────────────────────────────────────────────────────────────
    with zipfile.ZipFile(zip_path, "r") as z:
        for member in z.namelist():
            fname = Path(member).name
            if fname in EXPECTED_FILES:
                target = DATA_RAW / fname
                with z.open(member) as src_f, open(target, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)
                log.info(f"  Extracted: {fname}")

    # ── Row-count delta ───────────────────────────────────────────────────────
    new_state: dict = {"zip_hash": new_hash, "files": {}}
    any_new = False

    for fname in EXPECTED_FILES:
        fp = DATA_RAW / fname
        if not fp.exists():
            log.warning(f"  Expected file missing after unzip: {fname}")
            continue

        result.file_paths[fname] = fp
        current_rows = _row_count(fp)
        prev_rows    = prev_state.get("files", {}).get(fname, {}).get("rows", 0)
        delta        = current_rows - prev_rows

        new_state["files"][fname] = {"rows": current_rows}
        result.row_deltas[fname]  = delta

        sign = "+" if delta >= 0 else ""
        log.info(f"  {fname}: {current_rows:,} rows  (delta: {sign}{delta:,})")
        if delta > 0:
            any_new = True

    _save_state(state_file, new_state)
    result.success       = True
    result.new_data      = any_new
    result.downloaded_at = datetime.now()

    if any_new:
        log.info("New rows detected — downstream steps will run.")
    else:
        log.info("No new rows — downstream steps will be skipped.")

    return result


# ===========================================================================
# FILE 5 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\transformer.py
# ===========================================================================

"""
transformer.py — Step 2: Transform

Normalises column names (handles all known Kaggle dataset variants),
standardises franchise names, validates data quality, derives feature columns,
and builds six aggregate DataFrames ready for loading.
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from src.config import DATA_RAW, TEAM_MAP
from src.logger import get_logger

log = get_logger("transformer")


@dataclass
class TransformResult:
    success:        bool                   = False
    matches:        Optional[pd.DataFrame] = None
    deliveries:     Optional[pd.DataFrame] = None
    season_bat:     Optional[pd.DataFrame] = None
    season_bowl:    Optional[pd.DataFrame] = None
    career_bat:     Optional[pd.DataFrame] = None
    career_bowl:    Optional[pd.DataFrame] = None
    quality_issues: List[str]              = field(default_factory=list)
    row_counts:     Dict[str, int]         = field(default_factory=dict)
    error:          Optional[str]          = None


# ── Column rename maps (covers all known Kaggle dataset versions) ─────────────
MCOLS = {
    "id": "match_id", "Team1": "team1", "Team2": "team2", "Winner": "winner",
    "Venue": "venue", "Date": "date", "Season": "season", "Method": "method",
    "TossWinner": "toss_winner", "TossDecision": "toss_decision",
    "Result": "result", "WinByRuns": "win_by_runs", "WinByWickets": "win_by_wickets",
}

DCOLS = {
    "batsman": "batter", "batsman_runs": "batter_runs",
    "innings": "inning", "Inning": "inning", "Innings": "inning",
    "overs": "over", "Over": "over",
    "BattingTeam": "batting_team", "BowlingTeam": "bowling_team",
    "PlayerDismissed": "player_dismissed", "DismissalKind": "dismissal_kind",
    "TotalRuns": "total_runs", "ExtrasType": "extras_type", "Bowler": "bowler",
}


def _norm(df: pd.DataFrame, cmap: dict, label: str) -> pd.DataFrame:
    renamed = {k: v for k, v in cmap.items() if k in df.columns}
    log.debug(f"  {label}: renamed {len(renamed)} columns")
    return df.rename(columns=renamed)


def _find_match_id(df: pd.DataFrame, label: str) -> pd.DataFrame:
    if "match_id" in df.columns:
        return df
    for candidate in ["id", "ID", "Match_id", "matchid", "MatchID"]:
        if candidate in df.columns:
            log.info(f"  {label}: using '{candidate}' as match_id")
            return df.rename(columns={candidate: "match_id"})
    raise KeyError(
        f"{label}: cannot find a match ID column.\n"
        f"Available columns: {list(df.columns)}"
    )


# ── Aggregate builders ────────────────────────────────────────────────────────

def _career_bat(d: pd.DataFrame) -> pd.DataFrame:
    df = (
        d[~d["is_extra"]]
        .groupby("batter")
        .agg(
            runs    = ("batter_runs", "sum"),
            balls   = ("batter_runs", "count"),
            fours   = ("batter_runs", lambda x: (x == 4).sum()),
            sixes   = ("batter_runs", lambda x: (x == 6).sum()),
            innings = ("match_id", "nunique"),
            seasons = ("season", "nunique"),
        )
        .reset_index()
    )
    df["SR"]  = (df["runs"] / df["balls"] * 100).round(2)
    df["avg"] = (df["runs"] / df["innings"]).round(2)
    return df


def _career_bowl(d: pd.DataFrame) -> pd.DataFrame:
    df = (
        d.groupby("bowler")
        .agg(
            balls_bowled  = ("total_runs", "count"),
            runs_conceded = ("total_runs", "sum"),
            wickets       = ("is_wicket", "sum"),
            matches       = ("match_id", "nunique"),
            seasons       = ("season", "nunique"),
        )
        .reset_index()
    )
    df["overs"]   = (df["balls_bowled"] / 6).round(1)
    df["economy"] = (df["runs_conceded"] / df["overs"].replace(0, np.nan)).round(2)
    df["avg"]     = (df["runs_conceded"] / df["wickets"].replace(0, np.nan)).round(2)
    df["SR"]      = (df["balls_bowled"] / df["wickets"].replace(0, np.nan)).round(2)
    return df


def _season_bat(d: pd.DataFrame) -> pd.DataFrame:
    df = (
        d[~d["is_extra"]]
        .groupby(["season", "batter"])
        .agg(
            runs    = ("batter_runs", "sum"),
            balls   = ("batter_runs", "count"),
            fours   = ("batter_runs", lambda x: (x == 4).sum()),
            sixes   = ("batter_runs", lambda x: (x == 6).sum()),
            innings = ("match_id", "nunique"),
        )
        .reset_index()
    )
    df["SR"]  = (df["runs"] / df["balls"] * 100).round(2)
    df["avg"] = (df["runs"] / df["innings"]).round(2)
    return df


def _season_bowl(d: pd.DataFrame) -> pd.DataFrame:
    df = (
        d.groupby(["season", "bowler"])
        .agg(
            balls_bowled  = ("total_runs", "count"),
            runs_conceded = ("total_runs", "sum"),
            wickets       = ("is_wicket", "sum"),
            matches       = ("match_id", "nunique"),
        )
        .reset_index()
    )
    df["overs"]   = (df["balls_bowled"] / 6).round(1)
    df["economy"] = (df["runs_conceded"] / df["overs"].replace(0, np.nan)).round(2)
    return df


# ── Main transform ────────────────────────────────────────────────────────────

def run_transform(
    matches_path: Optional[Path] = None,
    deliveries_path: Optional[Path] = None,
) -> TransformResult:
    """Clean, validate, and feature-engineer the raw CSVs."""
    result = TransformResult()
    mp = matches_path    or (DATA_RAW / "matches.csv")
    dp = deliveries_path or (DATA_RAW / "deliveries.csv")

    # ── Load ──────────────────────────────────────────────────────────────────
    try:
        log.info(f"Loading {mp.name} ...")
        matches = pd.read_csv(mp, low_memory=False)
        log.info(f"Loading {dp.name} ...")
        deliveries = pd.read_csv(dp, low_memory=False)
    except Exception as exc:
        result.error = str(exc)
        log.error(result.error)
        return result

    log.info(f"  matches: {len(matches):,}  deliveries: {len(deliveries):,}")

    # ── Normalise ─────────────────────────────────────────────────────────────
    matches    = _find_match_id(_norm(matches,    MCOLS, "matches"),    "matches")
    deliveries = _find_match_id(_norm(deliveries, DCOLS, "deliveries"), "deliveries")

    # Franchise names
    for col in ["team1", "team2", "winner", "toss_winner"]:
        if col in matches.columns:
            matches[col] = matches[col].replace(TEAM_MAP)

    # Date and season
    matches["date"] = pd.to_datetime(matches["date"], dayfirst=True, errors="coerce")
    if "season" not in matches.columns or matches["season"].isna().all():
        matches["season"] = matches["date"].dt.year
    else:
        matches["season"] = (
            matches["season"].astype(str)
            .str.extract(r"(\d{4})")[0]
            .astype(float)
            .astype("Int64")
        )

    # Filter valid matches
    if "result" in matches.columns:
        matches = matches[
            matches["result"].isin(["runs", "wickets", "tie", "Normal"])
        ].copy()
    else:
        matches = matches[
            matches["winner"].notna() & (matches["winner"].str.strip() != "")
        ].copy()

    log.info(f"  Valid matches after filter: {len(matches):,}")

    # Join season onto deliveries
    deliveries = deliveries.merge(
        matches[["match_id", "season"]].drop_duplicates(),
        on="match_id", how="left",
    )

    # Derived flags
    deliveries["is_extra"]  = deliveries["extras_type"].notna()
    deliveries["is_wicket"] = deliveries["player_dismissed"].notna()

    # Derive batter_runs if missing
    if "batter_runs" not in deliveries.columns:
        extra_cols = [
            c for c in ["extras", "wides", "noballs", "legbyes", "byes"]
            if c in deliveries.columns
        ]
        deliveries["batter_runs"] = (
            deliveries["total_runs"] - deliveries[extra_cols].sum(axis=1).fillna(0)
        ).clip(lower=0).astype(int)
        log.info("  batter_runs derived from total_runs - extras")

    # ── Quality checks ────────────────────────────────────────────────────────
    issues: List[str] = []
    null_winners = matches["winner"].isna().sum()
    if null_winners:
        issues.append(f"{null_winners} matches have null winner (likely no-result games)")

    orphans = deliveries[~deliveries["match_id"].isin(matches["match_id"])]
    if len(orphans):
        issues.append(f"{len(orphans)} delivery rows reference unknown match_id — dropped")
        deliveries = deliveries[deliveries["match_id"].isin(matches["match_id"])]

    result.quality_issues = issues
    for issue in issues:
        log.warning(f"  DQ: {issue}")

    # ── Aggregates ────────────────────────────────────────────────────────────
    log.info("Building aggregate tables ...")
    result.career_bat  = _career_bat(deliveries)
    result.career_bowl = _career_bowl(deliveries)
    result.season_bat  = _season_bat(deliveries)
    result.season_bowl = _season_bowl(deliveries)

    result.matches    = matches
    result.deliveries = deliveries
    result.row_counts = {
        "matches":    len(matches),
        "deliveries": len(deliveries),
        "career_bat": len(result.career_bat),
        "career_bowl":len(result.career_bowl),
        "season_bat": len(result.season_bat),
        "season_bowl":len(result.season_bowl),
    }
    result.success = True

    log.info("Transform complete.")
    for k, v in result.row_counts.items():
        log.info(f"  {k:<16}: {v:>9,}")

    return result


# ===========================================================================
# FILE 6 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\loader.py
# ===========================================================================

"""
loader.py — Step 3: Load

Writes all cleaned DataFrames to SQLite (data/processed/ipl.db),
creates useful SQL views, backs up the DB before every write (rolling 3),
and exports summary CSVs for quick inspection.
"""
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from src.config import DATA_PROCESSED, DB_PATH
from src.logger import get_logger
from src.transformer import TransformResult

log = get_logger("loader")


@dataclass
class LoadResult:
    success:        bool           = False
    tables_written: List[str]      = field(default_factory=list)
    row_counts:     Dict[str, int] = field(default_factory=dict)
    db_path:        Optional[Path] = None
    duration_s:     float          = 0.0
    error:          Optional[str]  = None


# ── SQL views created after every load ───────────────────────────────────────
VIEWS = {
    "v_orange_cap": """
        CREATE VIEW IF NOT EXISTS v_orange_cap AS
        SELECT season, batter, runs, SR, avg, innings,
               RANK() OVER (PARTITION BY season ORDER BY runs DESC) AS rank
        FROM   season_batting
    """,
    "v_purple_cap": """
        CREATE VIEW IF NOT EXISTS v_purple_cap AS
        SELECT season, bowler, wickets, economy, overs,
               RANK() OVER (PARTITION BY season ORDER BY wickets DESC) AS rank
        FROM   season_bowling
    """,
    "v_match_batting": """
        CREATE VIEW IF NOT EXISTS v_match_batting AS
        SELECT  match_id, inning, batter,
                SUM(batter_runs)                                   AS runs,
                COUNT(*)                                           AS balls_faced,
                SUM(CASE WHEN batter_runs=4 THEN 1 ELSE 0 END)    AS fours,
                SUM(CASE WHEN batter_runs=6 THEN 1 ELSE 0 END)    AS sixes,
                ROUND(SUM(batter_runs)*100.0/COUNT(*), 2)          AS strike_rate
        FROM    deliveries
        WHERE   is_extra = 0
        GROUP   BY match_id, inning, batter
    """,
    "v_match_bowling": """
        CREATE VIEW IF NOT EXISTS v_match_bowling AS
        SELECT  match_id, inning, bowler,
                COUNT(DISTINCT over)                               AS overs_bowled,
                SUM(total_runs)                                    AS runs_conceded,
                SUM(CAST(is_wicket AS INTEGER))                    AS wickets,
                ROUND(SUM(total_runs)*6.0/COUNT(*), 2)             AS economy
        FROM    deliveries
        GROUP   BY match_id, inning, bowler
    """,
    "v_head_to_head": """
        CREATE VIEW IF NOT EXISTS v_head_to_head AS
        SELECT  batter, bowler,
                COUNT(*)                                           AS balls,
                SUM(batter_runs)                                   AS runs,
                SUM(CAST(is_wicket AS INTEGER))                    AS dismissals,
                ROUND(SUM(batter_runs)*100.0/COUNT(*), 1)          AS strike_rate
        FROM    deliveries
        WHERE   is_extra = 0
        GROUP   BY batter, bowler
        HAVING  COUNT(*) >= 6
    """,
}


def _backup_db(db_path: Path) -> None:
    """Copy DB to a timestamped backup; prune to keep only the latest 3."""
    if not db_path.exists():
        return
    ts     = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = db_path.with_name(f"ipl_backup_{ts}.db")
    shutil.copy2(db_path, backup)
    log.info(f"  DB backed up -> {backup.name}")

    old_backups = sorted(db_path.parent.glob("ipl_backup_*.db"))
    while len(old_backups) > 3:
        old_backups.pop(0).unlink()


def run_load(transform_result: TransformResult) -> LoadResult:
    """Write all DataFrames to SQLite and export summary CSVs."""
    result = LoadResult()
    t0     = time.time()

    if not transform_result.success:
        result.error = "Transform step did not succeed — skipping load."
        log.error(result.error)
        return result

    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    _backup_db(DB_PATH)

    log.info(f"Writing to {DB_PATH.name} ...")
    try:
        conn = sqlite3.connect(DB_PATH)

        tables = {
            "matches":        transform_result.matches,
            "deliveries":     transform_result.deliveries,
            "career_batting": transform_result.career_bat,
            "career_bowling": transform_result.career_bowl,
            "season_batting": transform_result.season_bat,
            "season_bowling": transform_result.season_bowl,
        }

        for name, df in tables.items():
            if df is None or len(df) == 0:
                log.warning(f"  Skipping empty table: {name}")
                continue
            # SQLite has no boolean type — convert to int
            for col in df.select_dtypes(include="bool").columns:
                df[col] = df[col].astype(int)
            df.to_sql(name, conn, if_exists="replace", index=False)
            result.tables_written.append(name)
            result.row_counts[name] = len(df)
            log.info(f"  {name:<22} {len(df):>9,}")

        # Indexes for fast notebook queries
        for idx_sql in [
            "CREATE INDEX IF NOT EXISTS idx_del_match  ON deliveries(match_id)",
            "CREATE INDEX IF NOT EXISTS idx_del_batter ON deliveries(batter)",
            "CREATE INDEX IF NOT EXISTS idx_del_bowler ON deliveries(bowler)",
            "CREATE INDEX IF NOT EXISTS idx_del_season ON deliveries(season)",
            "CREATE INDEX IF NOT EXISTS idx_mat_season ON matches(season)",
        ]:
            conn.execute(idx_sql)
        log.info("  Indexes verified.")

        # Recreate views
        for name in VIEWS:
            conn.execute(f"DROP VIEW IF EXISTS {name}")
        for name, sql in VIEWS.items():
            conn.execute(sql)
            log.info(f"  View: {name}")

        conn.commit()
        conn.close()
        log.info("  SQLite write complete.")

    except Exception as exc:
        result.error = str(exc)
        log.error(result.error)
        return result

    # Export summary CSVs
    csv_exports = {
        "career_batting.csv": transform_result.career_bat,
        "career_bowling.csv": transform_result.career_bowl,
        "season_batting.csv": transform_result.season_bat,
        "season_bowling.csv": transform_result.season_bowl,
    }
    for fname, df in csv_exports.items():
        if df is not None:
            df.to_csv(DATA_PROCESSED / fname, index=False)
            log.info(f"  CSV: {fname}")

    result.success    = True
    result.db_path    = DB_PATH
    result.duration_s = round(time.time() - t0, 2)
    log.info(f"Load complete in {result.duration_s}s.")
    return result


# ===========================================================================
# FILE 7 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\src\reporter.py
# ===========================================================================

"""
reporter.py — Step 4: Report

Generates a Markdown + HTML run summary after every pipeline execution.
Optionally sends the report via email (configure SMTP_* in config.py).
"""
import sqlite3
from datetime import datetime
from src.config import (
    DB_PATH, REPORTS_DIR,
    NOTIFY_EMAIL, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS,
)
from src.logger import get_logger

log = get_logger("reporter")


def _query(sql: str) -> list:
    """Run a read-only query against ipl.db and return rows."""
    if not DB_PATH.exists():
        return []
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(sql).fetchall()
        conn.close()
        return rows
    except Exception:
        return []


def build_report(extract, transform, load, run_start: datetime, run_end: datetime):
    """
    Write reports/run_YYYYMMDD_HHMMSS.md  and  reports/latest.html.
    Returns the Path to the Markdown file.
    """
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    ts       = run_start.strftime("%Y%m%d_%H%M%S")
    duration = (run_end - run_start).total_seconds()
    status   = (
        "SUCCESS" if load.success
        else ("PARTIAL" if transform.success else "FAILED")
    )

    # Live DB queries
    orange_caps   = _query("SELECT season,batter,runs   FROM v_orange_cap WHERE rank=1 ORDER BY season DESC LIMIT 5")
    purple_caps   = _query("SELECT season,bowler,wickets FROM v_purple_cap WHERE rank=1 ORDER BY season DESC LIMIT 5")
    season_counts = _query("SELECT season,COUNT(DISTINCT match_id) FROM matches GROUP BY season ORDER BY season DESC LIMIT 5")

    # ── Build Markdown ────────────────────────────────────────────────────────
    lines = [
        "# IPL Pipeline Run Report",
        f"**Status:** {status}  |  "
        f"**Started:** {run_start.strftime('%Y-%m-%d %H:%M:%S')}  |  "
        f"**Duration:** {duration:.1f}s  |  "
        f"**New data:** {'Yes' if extract.new_data else 'No'}",
        "",
        "## Extract",
    ]

    if extract.row_deltas:
        for fname, delta in extract.row_deltas.items():
            sign = "+" if delta >= 0 else ""
            lines.append(f"- `{fname}`: {sign}{delta:,} rows")
    elif extract.error:
        lines.append(f"- Error: {extract.error}")

    lines += ["", "## Transform"]
    if transform.row_counts:
        for k, v in transform.row_counts.items():
            lines.append(f"- `{k}`: {v:,} rows")
        for issue in transform.quality_issues:
            lines.append(f"- WARNING: {issue}")
    elif transform.error:
        lines.append(f"- Error: {transform.error}")

    lines += ["", "## Load"]
    if load.success:
        lines += [
            f"- DB path: `{load.db_path}`",
            f"- Tables written: {', '.join(load.tables_written)}",
            f"- Load duration: {load.duration_s}s",
        ]
    elif load.error:
        lines.append(f"- Error: {load.error}")

    if season_counts:
        lines += ["", "## Seasons in DB", "| Season | Matches |", "|----|---|"]
        for row in season_counts:
            lines.append(f"| {row[0]} | {row[1]} |")

    if orange_caps:
        lines += ["", "## Orange Cap — Last 5 Seasons", "| Season | Player | Runs |", "|----|----|----|"]
        for row in orange_caps:
            lines.append(f"| {row[0]} | {row[1]} | {row[2]:,} |")

    if purple_caps:
        lines += ["", "## Purple Cap — Last 5 Seasons", "| Season | Player | Wickets |", "|----|----|----|"]
        for row in purple_caps:
            lines.append(f"| {row[0]} | {row[1]} | {row[2]} |")

    md_content = "\n".join(lines)

    # Write Markdown
    md_path = REPORTS_DIR / f"run_{ts}.md"
    md_path.write_text(md_content, encoding="utf-8")

    # Write minimal HTML
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>IPL Pipeline Report {ts}</title>
  <style>
    body  {{ font-family: -apple-system, sans-serif; max-width: 820px; margin: 2rem auto; color: #222; }}
    h1    {{ color: #E85D24; }}
    h2    {{ color: #185FA5; border-bottom: 1px solid #ddd; padding-bottom: 4px; }}
    table {{ border-collapse: collapse; width: 100%; margin: 0.8rem 0; }}
    td    {{ border: 1px solid #ddd; padding: 6px 12px; font-size: 13px; }}
    tr:nth-child(even) {{ background: #f9f9f9; }}
    code  {{ background: #f3f3f3; padding: 1px 4px; border-radius: 3px; font-size: 12px; }}
    pre   {{ background: #f5f5f5; padding: 1rem; border-radius: 6px; font-size: 12px; white-space: pre-wrap; }}
  </style>
</head>
<body>
  <h1>IPL Pipeline Report</h1>
  <p>
    <strong>Status:</strong> {status} &nbsp;|&nbsp;
    <strong>Started:</strong> {run_start.strftime('%Y-%m-%d %H:%M:%S')} &nbsp;|&nbsp;
    <strong>Duration:</strong> {duration:.1f}s &nbsp;|&nbsp;
    <strong>New data:</strong> {'Yes' if extract.new_data else 'No'}
  </p>
  <pre>{md_content}</pre>
  <p style="color:#999;font-size:11px;margin-top:2rem">
    Generated by ipl_pipeline &middot; {run_end.strftime('%Y-%m-%d %H:%M:%S')}
  </p>
</body>
</html>"""

    (REPORTS_DIR / "latest.html").write_text(html, encoding="utf-8")
    log.info(f"Report -> {md_path.name}  +  reports\\latest.html")

    # Optional email notification
    if NOTIFY_EMAIL and SMTP_USER and SMTP_PASS:
        try:
            import smtplib
            from email.mime.multipart import MIMEMultipart
            from email.mime.text import MIMEText

            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"IPL Pipeline {status} — {run_start.strftime('%Y-%m-%d')}"
            msg["From"]    = SMTP_USER
            msg["To"]      = NOTIFY_EMAIL
            msg.attach(MIMEText(html, "html"))

            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
                server.sendmail(SMTP_USER, NOTIFY_EMAIL, msg.as_string())

            log.info(f"Report emailed to {NOTIFY_EMAIL}")
        except Exception as exc:
            log.warning(f"Email notification failed: {exc}")

    return md_path


# ===========================================================================
# FILE 8 OF 8
# PATH: C:\Users\Admin\Downloads\New folder\IPL Pipeline\pipeline.py
# ===========================================================================

"""
pipeline.py — IPL ETL Orchestrator
===================================
Entry point for all pipeline operations.

Usage
-----
  # Run once — downloads from Kaggle and processes
  python pipeline.py --run-now

  # Run once — skip download, use existing data\raw\ files
  python pipeline.py --run-now --skip-extract

  # Force re-process even if no new data detected
  python pipeline.py --run-now --force

  # Start daily scheduler (runs now + every day at 06:00 IST)
  # Keep this terminal open. Ctrl+C to stop.
  python pipeline.py --schedule
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

# Ensure src/ is importable when run from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config import SCHEDULE_HOUR, SCHEDULE_MINUTE
from src.extractor import ExtractResult, run_extract
from src.loader import LoadResult, run_load
from src.logger import get_logger
from src.reporter import build_report
from src.transformer import TransformResult, run_transform

log = get_logger("pipeline")


# ── Core pipeline ─────────────────────────────────────────────────────────────

def run_pipeline(skip_extract: bool = False, force: bool = False) -> bool:
    """
    Execute one full ETL run.

    Args:
        skip_extract: Skip Kaggle download and use existing raw files.
        force:        Process even if no new data is detected.

    Returns True on full success, False if any step fails.
    """
    run_start = datetime.now()
    log.info("=" * 60)
    log.info(f"PIPELINE RUN STARTED  {run_start.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 60)

    er = ExtractResult()
    tr = TransformResult()
    lr = LoadResult()

    # ── Step 1: Extract ───────────────────────────────────────────────────────
    if skip_extract:
        log.info("STEP 1/3  Extract — SKIPPED (--skip-extract flag used)")
        er.success  = True
        er.new_data = True
    else:
        log.info("STEP 1/3  Extract")
        er = run_extract()
        if not er.success:
            log.error(f"Extract failed: {er.error}")
            _finish(er, tr, lr, run_start)
            return False
        if not er.new_data and not force:
            log.info("No new data detected. Nothing to process.")
            _finish(er, tr, lr, run_start)
            return True

    # ── Step 2: Transform ─────────────────────────────────────────────────────
    log.info("STEP 2/3  Transform")
    tr = run_transform()
    if not tr.success:
        log.error(f"Transform failed: {tr.error}")
        _finish(er, tr, lr, run_start)
        return False

    # ── Step 3: Load ──────────────────────────────────────────────────────────
    log.info("STEP 3/3  Load")
    lr = run_load(tr)

    _finish(er, tr, lr, run_start)
    return lr.success


def _finish(er, tr, lr, run_start: datetime) -> None:
    run_end  = datetime.now()
    duration = (run_end - run_start).total_seconds()
    label    = "COMPLETE" if lr.success else "FINISHED WITH ISSUES"
    log.info("=" * 60)
    log.info(f"PIPELINE {label}  {duration:.1f}s")
    log.info("=" * 60)
    try:
        rp = build_report(er, tr, lr, run_start, run_end)
        log.info(f"Report: {rp}")
    except Exception as exc:
        log.warning(f"Reporter failed (non-fatal): {exc}")


# ── Scheduler ─────────────────────────────────────────────────────────────────

def start_scheduler(skip_extract: bool = False, force: bool = False) -> None:
    """Start APScheduler — runs pipeline daily at SCHEDULE_HOUR:SCHEDULE_MINUTE IST."""
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        log.error("APScheduler not installed. Run:  pip install apscheduler")
        sys.exit(1)

    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(
        run_pipeline,
        CronTrigger(hour=SCHEDULE_HOUR, minute=SCHEDULE_MINUTE),
        kwargs={"skip_extract": skip_extract, "force": force},
        id="ipl_daily",
        name="IPL Daily ETL",
        misfire_grace_time=3600,  # allow up to 1 hour late start
        coalesce=True,            # if missed multiple times, run only once
    )

    log.info(
        f"Scheduler started — daily at "
        f"{SCHEDULE_HOUR:02d}:{SCHEDULE_MINUTE:02d} IST.  Ctrl+C to stop."
    )

    # Run immediately on startup so you don't wait overnight
    log.info("Running pipeline immediately on startup ...")
    run_pipeline(skip_extract=skip_extract, force=force)

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped by user.")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="IPL ETL Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pipeline.py --run-now
  python pipeline.py --run-now --skip-extract
  python pipeline.py --run-now --force
  python pipeline.py --schedule
  python pipeline.py --schedule --skip-extract
        """,
    )
    parser.add_argument("--run-now",      action="store_true", help="Execute a single pipeline run and exit")
    parser.add_argument("--schedule",     action="store_true", help="Start the daily scheduler (blocks)")
    parser.add_argument("--skip-extract", action="store_true", help="Skip Kaggle download; use existing raw files")
    parser.add_argument("--force",        action="store_true", help="Process even if no new data detected")

    args = parser.parse_args()

    if args.run_now:
        ok = run_pipeline(skip_extract=args.skip_extract, force=args.force)
        sys.exit(0 if ok else 1)
    elif args.schedule:
        start_scheduler(skip_extract=args.skip_extract, force=args.force)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
