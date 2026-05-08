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
        log.info(f"Loading {mp.name} …")
        matches = pd.read_csv(mp, low_memory=False)
        log.info(f"Loading {dp.name} …")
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

    # Quality checks
    issues = []
    no_winner = matches["winner"].isna().sum()
    if no_winner: issues.append(f"{no_winner} matches with null winner")
    orphans = deliveries[~deliveries["match_id"].isin(matches["match_id"])]
    if len(orphans):
        issues.append(f"{len(orphans)} delivery rows reference unknown match_id — dropped")
        deliveries = deliveries[deliveries["match_id"].isin(matches["match_id"])]
    result.quality_issues = issues
    for i in issues: log.warning(f"  DQ: {i}")

    log.info("Building aggregates …")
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
