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
    error:         Optional[str]      = None
    downloaded_at: Optional[datetime] = None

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
        # No zip but files may exist (e.g. manual placement)
        if all((DATA_RAW/f).exists() for f in EXPECTED_FILES):
            for f in EXPECTED_FILES: result.file_paths[f] = DATA_RAW / f
            result.success = True; result.new_data = True
            log.info("Using manually placed raw files.")
        else:
            result.error = f"ZIP not found at {zip_path}"
            log.error(result.error)
    return result
