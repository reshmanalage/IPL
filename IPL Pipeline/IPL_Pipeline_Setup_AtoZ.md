# 🏏 IPL Pipeline — Complete A-to-Z Setup Guide
## Root Directory: `C:\Users\Admin\Downloads\New folder\IPL Pipeline`

Run every block **in order** in PowerShell. Copy-paste each block as a whole.

---

## PHASE 1 — Create Folder Structure

```powershell
# Set your root directory
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

# Create all folders
New-Item -ItemType Directory -Force -Path "$ROOT\src"
New-Item -ItemType Directory -Force -Path "$ROOT\data\raw"
New-Item -ItemType Directory -Force -Path "$ROOT\data\processed"
New-Item -ItemType Directory -Force -Path "$ROOT\data\archive"
New-Item -ItemType Directory -Force -Path "$ROOT\logs"
New-Item -ItemType Directory -Force -Path "$ROOT\reports"

# Confirm
tree "$ROOT"
```

---

## PHASE 2 — Install Dependencies

```powershell
pip install pandas numpy kaggle apscheduler
```

---

## PHASE 3 — Create All Source Files
### Run each block one at a time in PowerShell

---

### FILE 1 of 8 — `src\__init__.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
# src package
'@ | Set-Content -Path "$ROOT\src\__init__.py" -Encoding UTF8

Write-Host "Created: src\__init__.py" -ForegroundColor Green
```

---

### FILE 2 of 8 — `src\config.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""config.py — all pipeline settings."""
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

SCHEDULE_HOUR   = 6
SCHEDULE_MINUTE = 0

RARE_VENUE_THRESHOLD = 5

TEAM_MAP = {
    "Delhi Daredevils":        "Delhi Capitals",
    "Deccan Chargers":         "Sunrisers Hyderabad",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
    "Kings XI Punjab":         "Punjab Kings",
    "Gujarat Lions":           "Gujarat Titans",
}

LOG_LEVEL        = "INFO"
LOG_MAX_BYTES    = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 3

NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "")
SMTP_HOST    = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT    = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER    = os.getenv("SMTP_USER", "")
SMTP_PASS    = os.getenv("SMTP_PASS", "")
'@ | Set-Content -Path "$ROOT\src\config.py" -Encoding UTF8

Write-Host "Created: src\config.py" -ForegroundColor Green
```

---

### FILE 3 of 8 — `src\logger.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""logger.py — rotating console + file logger."""
import logging, sys
from logging.handlers import RotatingFileHandler
from datetime import date
from pathlib import Path

def get_logger(name: str = "ipl_pipeline") -> logging.Logger:
    from src.config import LOGS_DIR, LOG_LEVEL, LOG_MAX_BYTES, LOG_BACKUP_COUNT
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"pipeline_{date.today()}.log"
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S")
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt); ch.setLevel(logging.INFO)
    fh = RotatingFileHandler(log_file, maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT, encoding="utf-8")
    fh.setFormatter(fmt); fh.setLevel(logging.DEBUG)
    logger.addHandler(ch); logger.addHandler(fh)
    logger.propagate = False
    return logger
'@ | Set-Content -Path "$ROOT\src\logger.py" -Encoding UTF8

Write-Host "Created: src\logger.py" -ForegroundColor Green
```

---

### FILE 4 of 8 — `src\extractor.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""extractor.py — Step 1: Download from Kaggle, detect new rows, archive old files."""
import hashlib, json, shutil, subprocess, zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional
import pandas as pd
from src.config import DATA_ARCHIVE, DATA_RAW, EXPECTED_FILES, KAGGLE_DATASET, KAGGLE_ZIP_NAME
from src.logger import get_logger
log = get_logger("extractor")

@dataclass
class ExtractResult:
    success:       bool               = False
    new_data:      bool               = False
    row_deltas:    Dict[str, int]     = field(default_factory=dict)
    file_paths:    Dict[str, Path]    = field(default_factory=dict)
    error:         str | None         = None
    downloaded_at: datetime | None    = None

def _file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""): h.update(chunk)
    return h.hexdigest()

def _row_count(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f) - 1

def _load_state(sf):
    return json.load(open(sf)) if sf.exists() else {}

def _save_state(sf, state):
    sf.parent.mkdir(parents=True, exist_ok=True)
    json.dump(state, open(sf, "w"), indent=2)

def run_extract():
    result = ExtractResult()
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    DATA_ARCHIVE.mkdir(parents=True, exist_ok=True)
    state_file = DATA_RAW / ".pipeline_state.json"
    prev_state = _load_state(state_file)
    zip_path   = DATA_RAW / KAGGLE_ZIP_NAME

    log.info(f"Downloading: {KAGGLE_DATASET}")
    try:
        proc = subprocess.run(
            ["kaggle","datasets","download","-d",KAGGLE_DATASET,"-p",str(DATA_RAW),"--force"],
            capture_output=True, text=True, timeout=300
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
        log.info("Download complete.")
    except FileNotFoundError:
        result.error = "kaggle CLI not found. Install: pip install kaggle"
        log.error(result.error)
        return result
    except (subprocess.TimeoutExpired, RuntimeError) as e:
        result.error = str(e)
        log.warning(f"Download failed: {e}. Falling back to existing files.")
        if not all((DATA_RAW/f).exists() for f in EXPECTED_FILES):
            return result

    if zip_path.exists():
        new_hash  = _file_hash(zip_path)
        prev_hash = prev_state.get("zip_hash", "")
        if new_hash == prev_hash:
            log.info("ZIP unchanged — no new data on Kaggle.")
            for f in EXPECTED_FILES:
                fp = DATA_RAW / f
                if fp.exists(): result.file_paths[f] = fp
            result.success = True; result.new_data = False
            return result

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        arc = DATA_ARCHIVE / ts
        for f in EXPECTED_FILES:
            src = DATA_RAW / f
            if src.exists():
                arc.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, arc / f)
        log.info(f"Archived previous files to data/archive/{ts}/")

        with zipfile.ZipFile(zip_path) as z:
            for member in z.namelist():
                fname = Path(member).name
                if fname in EXPECTED_FILES:
                    target = DATA_RAW / fname
                    with z.open(member) as s, open(target,"wb") as d:
                        shutil.copyfileobj(s, d)
                    log.info(f"  Extracted: {fname}")

        new_state = {"zip_hash": new_hash, "files": {}}
        any_new = False
        for fname in EXPECTED_FILES:
            fp = DATA_RAW / fname
            if not fp.exists(): continue
            result.file_paths[fname] = fp
            cur  = _row_count(fp)
            prev = prev_state.get("files",{}).get(fname,{}).get("rows",0)
            delta = cur - prev
            new_state["files"][fname] = {"rows": cur}
            result.row_deltas[fname]  = delta
            log.info(f"  {fname}: {cur:,} rows (delta: {'+' if delta>=0 else ''}{delta:,})")
            if delta > 0: any_new = True

        _save_state(state_file, new_state)
        result.success = True; result.new_data = any_new
        result.downloaded_at = datetime.now()
    else:
        if all((DATA_RAW/f).exists() for f in EXPECTED_FILES):
            for f in EXPECTED_FILES: result.file_paths[f] = DATA_RAW / f
            result.success = True; result.new_data = True
            log.info("Using manually placed raw files.")
        else:
            result.error = f"ZIP not found at {zip_path}"
            log.error(result.error)
    return result
'@ | Set-Content -Path "$ROOT\src\extractor.py" -Encoding UTF8

Write-Host "Created: src\extractor.py" -ForegroundColor Green
```

---

### FILE 5 of 8 — `src\transformer.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""transformer.py — Step 2: Clean, validate, feature-engineer."""
import numpy as np, pandas as pd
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

MCOLS = {"id":"match_id","Team1":"team1","Team2":"team2","Winner":"winner",
          "Venue":"venue","Date":"date","Season":"season","Method":"method",
          "TossWinner":"toss_winner","TossDecision":"toss_decision",
          "Result":"result","WinByRuns":"win_by_runs","WinByWickets":"win_by_wickets"}
DCOLS = {"batsman":"batter","batsman_runs":"batter_runs",
          "innings":"inning","Inning":"inning","Innings":"inning",
          "overs":"over","Over":"over","BattingTeam":"batting_team",
          "BowlingTeam":"bowling_team","PlayerDismissed":"player_dismissed",
          "DismissalKind":"dismissal_kind","TotalRuns":"total_runs",
          "ExtrasType":"extras_type","Bowler":"bowler"}

def _norm(df, cmap, label):
    r = {k:v for k,v in cmap.items() if k in df.columns}
    log.debug(f"  {label}: renamed {len(r)} cols"); return df.rename(columns=r)

def _find_id(df, label):
    if "match_id" in df.columns: return df
    for c in ["id","ID","Match_id","matchid"]:
        if c in df.columns:
            log.info(f"  {label}: '{c}' -> match_id")
            return df.rename(columns={c:"match_id"})
    raise KeyError(f"{label}: no match_id. Cols: {list(df.columns)}")

def _career_bat(d):
    df = (d[~d["is_extra"]].groupby("batter").agg(
        runs=("batter_runs","sum"), balls=("batter_runs","count"),
        fours=("batter_runs",lambda x:(x==4).sum()),
        sixes=("batter_runs",lambda x:(x==6).sum()),
        innings=("match_id","nunique"), seasons=("season","nunique"),
    ).reset_index())
    df["SR"]  = (df["runs"]/df["balls"]*100).round(2)
    df["avg"] = (df["runs"]/df["innings"]).round(2)
    return df

def _career_bowl(d):
    df = (d.groupby("bowler").agg(
        balls_bowled=("total_runs","count"), runs_conceded=("total_runs","sum"),
        wickets=("is_wicket","sum"), matches=("match_id","nunique"),
        seasons=("season","nunique"),
    ).reset_index())
    df["overs"]   = (df["balls_bowled"]/6).round(1)
    df["economy"] = (df["runs_conceded"]/df["overs"].replace(0,np.nan)).round(2)
    df["avg"]     = (df["runs_conceded"]/df["wickets"].replace(0,np.nan)).round(2)
    df["SR"]      = (df["balls_bowled"]/df["wickets"].replace(0,np.nan)).round(2)
    return df

def _season_bat(d):
    df = (d[~d["is_extra"]].groupby(["season","batter"]).agg(
        runs=("batter_runs","sum"), balls=("batter_runs","count"),
        fours=("batter_runs",lambda x:(x==4).sum()),
        sixes=("batter_runs",lambda x:(x==6).sum()),
        innings=("match_id","nunique"),
    ).reset_index())
    df["SR"]  = (df["runs"]/df["balls"]*100).round(2)
    df["avg"] = (df["runs"]/df["innings"]).round(2)
    return df

def _season_bowl(d):
    df = (d.groupby(["season","bowler"]).agg(
        balls_bowled=("total_runs","count"), runs_conceded=("total_runs","sum"),
        wickets=("is_wicket","sum"), matches=("match_id","nunique"),
    ).reset_index())
    df["overs"]   = (df["balls_bowled"]/6).round(1)
    df["economy"] = (df["runs_conceded"]/df["overs"].replace(0,np.nan)).round(2)
    return df

def run_transform(matches_path=None, deliveries_path=None):
    result = TransformResult()
    mp = matches_path    or (DATA_RAW/"matches.csv")
    dp = deliveries_path or (DATA_RAW/"deliveries.csv")
    try:
        log.info(f"Loading {mp.name} ...")
        matches = pd.read_csv(mp, low_memory=False)
        log.info(f"Loading {dp.name} ...")
        deliveries = pd.read_csv(dp, low_memory=False)
    except Exception as e:
        result.error = str(e); log.error(result.error); return result

    matches    = _find_id(_norm(matches,    MCOLS, "matches"),    "matches")
    deliveries = _find_id(_norm(deliveries, DCOLS, "deliveries"), "deliveries")

    for col in ["team1","team2","winner","toss_winner"]:
        if col in matches.columns: matches[col] = matches[col].replace(TEAM_MAP)

    matches["date"] = pd.to_datetime(matches["date"], dayfirst=True, errors="coerce")
    if "season" not in matches.columns or matches["season"].isna().all():
        matches["season"] = matches["date"].dt.year
    else:
        matches["season"] = (matches["season"].astype(str)
            .str.extract(r"(\d{4})")[0].astype(float).astype("Int64"))

    if "result" in matches.columns:
        matches = matches[matches["result"].isin(["runs","wickets","tie","Normal"])].copy()
    else:
        matches = matches[matches["winner"].notna() & (matches["winner"].str.strip()!="")].copy()

    deliveries = deliveries.merge(
        matches[["match_id","season"]].drop_duplicates(), on="match_id", how="left")

    deliveries["is_extra"]  = deliveries["extras_type"].notna()
    deliveries["is_wicket"] = deliveries["player_dismissed"].notna()

    if "batter_runs" not in deliveries.columns:
        extras = [c for c in ["extras","wides","noballs","legbyes","byes"] if c in deliveries.columns]
        deliveries["batter_runs"] = (
            deliveries["total_runs"] - deliveries[extras].sum(axis=1).fillna(0)
        ).clip(lower=0).astype(int)

    issues = []
    no_winner = matches["winner"].isna().sum()
    if no_winner: issues.append(f"{no_winner} matches with null winner")
    orphans = deliveries[~deliveries["match_id"].isin(matches["match_id"])]
    if len(orphans):
        issues.append(f"{len(orphans)} delivery rows reference unknown match_id - dropped")
        deliveries = deliveries[deliveries["match_id"].isin(matches["match_id"])]
    result.quality_issues = issues
    for i in issues: log.warning(f"  DQ: {i}")

    log.info("Building aggregates ...")
    result.career_bat  = _career_bat(deliveries)
    result.career_bowl = _career_bowl(deliveries)
    result.season_bat  = _season_bat(deliveries)
    result.season_bowl = _season_bowl(deliveries)
    result.matches = matches; result.deliveries = deliveries
    result.row_counts = {
        "matches":len(matches),"deliveries":len(deliveries),
        "career_bat":len(result.career_bat),"career_bowl":len(result.career_bowl),
        "season_bat":len(result.season_bat),"season_bowl":len(result.season_bowl),
    }
    result.success = True
    log.info("Transform complete.")
    for k,v in result.row_counts.items(): log.info(f"  {k:<16}: {v:>8,}")
    return result
'@ | Set-Content -Path "$ROOT\src\transformer.py" -Encoding UTF8

Write-Host "Created: src\transformer.py" -ForegroundColor Green
```

---

### FILE 6 of 8 — `src\loader.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""loader.py — Step 3: Write to SQLite, create views, export CSVs."""
import shutil, sqlite3, time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import pandas as pd
from src.config import DATA_PROCESSED, DB_PATH
from src.logger import get_logger
log = get_logger("loader")

@dataclass
class LoadResult:
    success:        bool           = False
    tables_written: List[str]      = field(default_factory=list)
    row_counts:     Dict[str,int]  = field(default_factory=dict)
    db_path:        Optional[Path] = None
    duration_s:     float          = 0.0
    error:          Optional[str]  = None

VIEWS = {
"v_orange_cap": """CREATE VIEW IF NOT EXISTS v_orange_cap AS
  SELECT season,batter,runs,SR,avg,innings,
         RANK() OVER (PARTITION BY season ORDER BY runs DESC) AS rank
  FROM season_batting""",
"v_purple_cap": """CREATE VIEW IF NOT EXISTS v_purple_cap AS
  SELECT season,bowler,wickets,economy,overs,
         RANK() OVER (PARTITION BY season ORDER BY wickets DESC) AS rank
  FROM season_bowling""",
"v_match_batting": """CREATE VIEW IF NOT EXISTS v_match_batting AS
  SELECT match_id,inning,batter,
    SUM(batter_runs) AS runs, COUNT(*) AS balls_faced,
    SUM(CASE WHEN batter_runs=4 THEN 1 ELSE 0 END) AS fours,
    SUM(CASE WHEN batter_runs=6 THEN 1 ELSE 0 END) AS sixes,
    ROUND(SUM(batter_runs)*100.0/COUNT(*),2) AS strike_rate
  FROM deliveries WHERE is_extra=0 GROUP BY match_id,inning,batter""",
"v_match_bowling": """CREATE VIEW IF NOT EXISTS v_match_bowling AS
  SELECT match_id,inning,bowler,
    COUNT(DISTINCT over) AS overs_bowled,
    SUM(total_runs) AS runs_conceded,
    SUM(CAST(is_wicket AS INTEGER)) AS wickets,
    ROUND(SUM(total_runs)*6.0/COUNT(*),2) AS economy
  FROM deliveries GROUP BY match_id,inning,bowler""",
"v_head_to_head": """CREATE VIEW IF NOT EXISTS v_head_to_head AS
  SELECT batter,bowler,COUNT(*) AS balls,SUM(batter_runs) AS runs,
    SUM(CAST(is_wicket AS INTEGER)) AS dismissals,
    ROUND(SUM(batter_runs)*100.0/COUNT(*),1) AS strike_rate
  FROM deliveries WHERE is_extra=0 GROUP BY batter,bowler HAVING COUNT(*)>=6""",
}

def _backup(db_path):
    if not db_path.exists(): return
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bk = db_path.with_name(f"ipl_backup_{ts}.db")
    shutil.copy2(db_path, bk)
    log.info(f"  DB backed up -> {bk.name}")
    old = sorted(db_path.parent.glob("ipl_backup_*.db"))
    while len(old) > 3:
        old.pop(0).unlink()

def run_load(transform_result):
    result = LoadResult(); t0 = time.time()
    if not transform_result.success:
        result.error = "Transform did not succeed."; log.error(result.error); return result
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    _backup(DB_PATH)
    log.info(f"Writing to {DB_PATH.name} ...")
    try:
        conn = sqlite3.connect(DB_PATH)
        tables = {"matches":transform_result.matches,"deliveries":transform_result.deliveries,
                  "career_batting":transform_result.career_bat,"career_bowling":transform_result.career_bowl,
                  "season_batting":transform_result.season_bat,"season_bowling":transform_result.season_bowl}
        for name, df in tables.items():
            if df is None or len(df)==0: continue
            for col in df.select_dtypes(include="bool").columns:
                df[col] = df[col].astype(int)
            df.to_sql(name, conn, if_exists="replace", index=False)
            result.tables_written.append(name); result.row_counts[name]=len(df)
            log.info(f"  {name:<22} {len(df):>9,}")
        for sql in [
            "CREATE INDEX IF NOT EXISTS idx_del_match  ON deliveries(match_id)",
            "CREATE INDEX IF NOT EXISTS idx_del_batter ON deliveries(batter)",
            "CREATE INDEX IF NOT EXISTS idx_del_bowler ON deliveries(bowler)",
            "CREATE INDEX IF NOT EXISTS idx_del_season ON deliveries(season)",
            "CREATE INDEX IF NOT EXISTS idx_mat_season ON matches(season)",
        ]: conn.execute(sql)
        for n in VIEWS: conn.execute(f"DROP VIEW IF EXISTS {n}")
        for n, sql in VIEWS.items():
            conn.execute(sql); log.info(f"  View: {n}")
        conn.commit(); conn.close()
        log.info("  SQLite write complete.")
    except Exception as e:
        result.error=str(e); log.error(result.error); return result
    for fname, df in [("career_batting.csv",transform_result.career_bat),
                      ("career_bowling.csv",transform_result.career_bowl),
                      ("season_batting.csv",transform_result.season_bat),
                      ("season_bowling.csv",transform_result.season_bowl)]:
        if df is not None:
            df.to_csv(DATA_PROCESSED/fname, index=False)
            log.info(f"  CSV: {fname}")
    result.success=True; result.db_path=DB_PATH
    result.duration_s=round(time.time()-t0,2)
    log.info(f"Load complete in {result.duration_s}s.")
    return result
'@ | Set-Content -Path "$ROOT\src\loader.py" -Encoding UTF8

Write-Host "Created: src\loader.py" -ForegroundColor Green
```

---

### FILE 7 of 8 — `src\reporter.py`

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""reporter.py — Step 4: Generate Markdown + HTML run report."""
import sqlite3
from datetime import datetime
from src.config import DB_PATH, REPORTS_DIR, NOTIFY_EMAIL, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS
from src.logger import get_logger
log = get_logger("reporter")

def _q(sql):
    if not DB_PATH.exists(): return []
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(sql).fetchall(); conn.close(); return rows
    except: return []

def build_report(extract, transform, load, run_start, run_end):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts       = run_start.strftime("%Y%m%d_%H%M%S")
    duration = (run_end - run_start).total_seconds()
    status   = "SUCCESS" if load.success else ("PARTIAL" if transform.success else "FAILED")

    oc = _q("SELECT season,batter,runs FROM v_orange_cap WHERE rank=1 ORDER BY season DESC LIMIT 5")
    pc = _q("SELECT season,bowler,wickets FROM v_purple_cap WHERE rank=1 ORDER BY season DESC LIMIT 5")
    sc = _q("SELECT season,COUNT(DISTINCT match_id) FROM matches GROUP BY season ORDER BY season DESC LIMIT 5")

    lines = [
        "# IPL Pipeline Run Report",
        f"**Status:** {status}  |  **Started:** {run_start.strftime('%Y-%m-%d %H:%M:%S')}  |  **Duration:** {duration:.1f}s  |  **New data:** {'Yes' if extract.new_data else 'No'}",
        "",
        "## Extract",
    ]
    if extract.row_deltas:
        for f,d in extract.row_deltas.items():
            lines.append(f"- `{f}`: {'+' if d>=0 else ''}{d:,} rows")
    elif extract.error:
        lines.append(f"- Error: {extract.error}")

    lines += ["", "## Transform"]
    if transform.row_counts:
        for k,v in transform.row_counts.items(): lines.append(f"- `{k}`: {v:,} rows")
        for i in transform.quality_issues: lines.append(f"- WARNING: {i}")
    elif transform.error:
        lines.append(f"- Error: {transform.error}")

    lines += ["", "## Load"]
    if load.success:
        lines += [f"- DB: `{load.db_path}`", f"- Duration: {load.duration_s}s",
                  f"- Tables: {', '.join(load.tables_written)}"]
    elif load.error:
        lines.append(f"- Error: {load.error}")

    if sc:
        lines += ["","## Seasons in DB","| Season | Matches |","|----|---|"]
        for r in sc: lines.append(f"| {r[0]} | {r[1]} |")
    if oc:
        lines += ["","## Orange Cap (last 5)","| Season | Player | Runs |","|----|----|----|"]
        for r in oc: lines.append(f"| {r[0]} | {r[1]} | {r[2]:,} |")
    if pc:
        lines += ["","## Purple Cap (last 5)","| Season | Player | Wickets |","|----|----|----|"]
        for r in pc: lines.append(f"| {r[0]} | {r[1]} | {r[2]} |")

    md = "\n".join(lines)
    md_path = REPORTS_DIR / f"run_{ts}.md"
    md_path.write_text(md, encoding="utf-8")

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>IPL Pipeline {ts}</title>
<style>body{{font-family:sans-serif;max-width:800px;margin:2rem auto;color:#222}}
h1{{color:#E85D24}}h2{{color:#185FA5;border-bottom:1px solid #ddd;padding-bottom:4px}}
table{{border-collapse:collapse;width:100%}}td{{border:1px solid #ddd;padding:6px 10px;font-size:13px}}
tr:nth-child(even){{background:#f9f9f9}}code{{background:#f3f3f3;padding:1px 4px;border-radius:3px}}</style>
</head><body>
<h1>IPL Pipeline Report</h1>
<p><strong>Status:</strong> {status} | <strong>Started:</strong> {run_start.strftime('%Y-%m-%d %H:%M:%S')} | <strong>Duration:</strong> {duration:.1f}s | <strong>New data:</strong> {'Yes' if extract.new_data else 'No'}</p>
<pre style="background:#f5f5f5;padding:1rem;border-radius:6px;font-size:13px">{md}</pre>
<p style="color:#999;font-size:12px;margin-top:2rem">Generated {run_end.strftime('%Y-%m-%d %H:%M:%S')}</p>
</body></html>"""
    (REPORTS_DIR/"latest.html").write_text(html, encoding="utf-8")
    log.info(f"Report -> {md_path.name} + reports/latest.html")

    if NOTIFY_EMAIL and SMTP_USER and SMTP_PASS:
        try:
            import smtplib
            from email.mime.multipart import MIMEMultipart
            from email.mime.text import MIMEText
            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"IPL Pipeline {status} - {run_start.strftime('%Y-%m-%d')}"
            msg["From"] = SMTP_USER; msg["To"] = NOTIFY_EMAIL
            msg.attach(MIMEText(html, "html"))
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
                s.starttls(); s.login(SMTP_USER, SMTP_PASS)
                s.sendmail(SMTP_USER, NOTIFY_EMAIL, msg.as_string())
            log.info(f"Report emailed to {NOTIFY_EMAIL}")
        except Exception as e:
            log.warning(f"Email failed: {e}")
    return md_path
'@ | Set-Content -Path "$ROOT\src\reporter.py" -Encoding UTF8

Write-Host "Created: src\reporter.py" -ForegroundColor Green
```

---

### FILE 8 of 8 — `pipeline.py` (root level)

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

@'
"""pipeline.py - IPL ETL Orchestrator

Usage:
  python pipeline.py --run-now                  # download + process
  python pipeline.py --run-now --skip-extract   # use existing raw files
  python pipeline.py --run-now --force          # process even if no new data
  python pipeline.py --schedule                 # start daily scheduler (06:00 IST)
"""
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
    log.info("=" * 60)
    log.info(f"PIPELINE RUN STARTED  {run_start.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 60)
    er = ExtractResult(); tr = TransformResult(); lr = LoadResult()

    if skip_extract:
        log.info("STEP 1/3  Extract - SKIPPED")
        er.success = True; er.new_data = True
    else:
        log.info("STEP 1/3  Extract")
        er = run_extract()
        if not er.success:
            log.error(f"Extract failed: {er.error}")
            _finish(er,tr,lr,run_start); return False
        if not er.new_data and not force:
            log.info("No new data - skipping processing.")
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
    duration = (run_end - run_start).total_seconds()
    label    = "COMPLETE" if lr.success else "FINISHED WITH ISSUES"
    log.info("=" * 60)
    log.info(f"PIPELINE {label}  {duration:.1f}s")
    log.info("=" * 60)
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
    scheduler.add_job(
        run_pipeline,
        CronTrigger(hour=SCHEDULE_HOUR, minute=SCHEDULE_MINUTE),
        kwargs={"skip_extract": skip_extract, "force": force},
        id="ipl_daily", misfire_grace_time=3600, coalesce=True
    )
    log.info(f"Scheduler started. Daily at {SCHEDULE_HOUR:02d}:{SCHEDULE_MINUTE:02d} IST. Ctrl+C to stop.")
    run_pipeline(skip_extract=skip_extract, force=force)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped.")

def main():
    p = argparse.ArgumentParser(
        description="IPL ETL Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pipeline.py --run-now
  python pipeline.py --run-now --skip-extract
  python pipeline.py --run-now --force
  python pipeline.py --schedule
        """
    )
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
'@ | Set-Content -Path "$ROOT\pipeline.py" -Encoding UTF8

Write-Host "Created: pipeline.py" -ForegroundColor Green
```

---

## PHASE 4 — Verify All Files Were Created

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

Write-Host "`nFile check:" -ForegroundColor Cyan
$expected = @(
    "pipeline.py",
    "src\__init__.py",
    "src\config.py",
    "src\logger.py",
    "src\extractor.py",
    "src\transformer.py",
    "src\loader.py",
    "src\reporter.py"
)
foreach ($f in $expected) {
    $full = Join-Path $ROOT $f
    if (Test-Path $full) {
        Write-Host "  OK  $f" -ForegroundColor Green
    } else {
        Write-Host "  MISSING  $f" -ForegroundColor Red
    }
}
```

---

## PHASE 5 — Kaggle API Key Setup

```powershell
# 1. Go to https://www.kaggle.com/settings
# 2. Click "Create New Token" — downloads kaggle.json

# 3. Create the .kaggle folder and move the file
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.kaggle"
Move-Item "$env:USERPROFILE\Downloads\kaggle.json" "$env:USERPROFILE\.kaggle\kaggle.json" -Force

# 4. Verify
Get-Content "$env:USERPROFILE\.kaggle\kaggle.json"
# Expected: {"username":"yourname","key":"xxxxxxxxxxxx"}
```

---

## PHASE 6 — Run the Pipeline

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"
Set-Location $ROOT

# OPTION A: Full run — downloads from Kaggle + processes
python pipeline.py --run-now

# OPTION B: If you already have matches.csv and deliveries.csv in data\raw\
# (skip the Kaggle download step)
python pipeline.py --run-now --skip-extract

# OPTION C: Force re-process even if dataset hasn't changed
python pipeline.py --run-now --force
```

---

## PHASE 7 — Start Daily Scheduler

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"
Set-Location $ROOT

# Runs immediately + every day at 06:00 IST automatically
# Keep this PowerShell window open
# Press Ctrl+C to stop
python pipeline.py --schedule
```

---

## PHASE 8 — Check Outputs

```powershell
$ROOT = "C:\Users\Admin\Downloads\New folder\IPL Pipeline"

# View the latest run report in your browser
Start-Process "$ROOT\reports\latest.html"

# List all log files
Get-ChildItem "$ROOT\logs"

# List all run reports
Get-ChildItem "$ROOT\reports"

# Check what tables are in the SQLite database
python -c "
import sqlite3
conn = sqlite3.connect(r'$ROOT\data\processed\ipl.db')
tables = conn.execute(\"SELECT name,type FROM sqlite_master ORDER BY type,name\").fetchall()
for t in tables: print(f'  {t[1]:<6} {t[0]}')
conn.close()
"

# Check Orange Cap winners
python -c "
import sqlite3
conn = sqlite3.connect(r'$ROOT\data\processed\ipl.db')
rows = conn.execute('SELECT season,batter,runs FROM v_orange_cap WHERE rank=1 ORDER BY season DESC').fetchall()
print('Orange Cap winners:')
for r in rows: print(f'  {r[0]}  {r[1]}  {r[2]} runs')
conn.close()
"
```

---

## Final Folder Structure After Running

```
IPL Pipeline\
├── pipeline.py
├── src\
│   ├── __init__.py
│   ├── config.py
│   ├── extractor.py
│   ├── loader.py
│   ├── logger.py
│   ├── reporter.py
│   └── transformer.py
├── data\
│   ├── raw\
│   │   ├── matches.csv
│   │   ├── deliveries.csv
│   │   └── .pipeline_state.json
│   ├── processed\
│   │   ├── ipl.db
│   │   ├── career_batting.csv
│   │   ├── career_bowling.csv
│   │   ├── season_batting.csv
│   │   └── season_bowling.csv
│   └── archive\
│       └── YYYYMMDD_HHMMSS\   (old files backed up here)
├── logs\
│   └── pipeline_YYYY-MM-DD.log
└── reports\
    ├── latest.html             (open this in browser)
    └── run_YYYYMMDD_HHMMSS.md
```

---

## Troubleshooting

**`kaggle: command not found`**
```powershell
pip install kaggle
# If still not found, add Python Scripts to PATH:
$env:PATH += ";$env:USERPROFILE\AppData\Roaming\Python\Python313\Scripts"
```

**`403 Forbidden` on download**
Visit https://www.kaggle.com/datasets/patrickb1912/ipl-complete-dataset-20082020 in your browser and click Download once to accept terms. Then re-run.

**`ModuleNotFoundError: No module named 'src'`**
Make sure you run from inside the project root:
```powershell
Set-Location "C:\Users\Admin\Downloads\New folder\IPL Pipeline"
python pipeline.py --run-now
```

**Pipeline runs but shows "No new data"**
The dataset hasn't changed since last run. Use `--force` to re-process anyway:
```powershell
python pipeline.py --run-now --force
```
