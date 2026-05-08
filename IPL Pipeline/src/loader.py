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
    from src.transformer import TransformResult
    result = LoadResult(); t0 = time.time()
    if not transform_result.success:
        result.error = "Transform did not succeed."; log.error(result.error); return result
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    _backup(DB_PATH)
    log.info(f"Writing to {DB_PATH.name} …")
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
