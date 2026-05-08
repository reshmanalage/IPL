"""reporter.py — Step 4: Generate Markdown + HTML run report."""
import sqlite3
from datetime import datetime
from pathlib import Path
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
        f"# IPL Pipeline Run Report",
        f"**Status:** {status}  |  **Started:** {run_start.strftime('%Y-%m-%d %H:%M:%S')}  |  **Duration:** {duration:.1f}s  |  **New data:** {'Yes' if extract.new_data else 'No'}",
        f"",
        f"## Extract",
    ]
    if extract.row_deltas:
        for f,d in extract.row_deltas.items():
            lines.append(f"- `{f}`: {'+' if d>=0 else ''}{d:,} rows")
    elif extract.error:
        lines.append(f"- Error: {extract.error}")

    lines += ["", "## Transform"]
    if transform.row_counts:
        for k,v in transform.row_counts.items(): lines.append(f"- `{k}`: {v:,} rows")
        for i in transform.quality_issues: lines.append(f"- ⚠ {i}")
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

    # Minimal HTML
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>IPL Pipeline {ts}</title>
<style>body{{font-family:sans-serif;max-width:800px;margin:2rem auto;color:#222}}
h1{{color:#E85D24}}h2{{color:#185FA5;border-bottom:1px solid #ddd;padding-bottom:4px}}
table{{border-collapse:collapse;width:100%}}td{{border:1px solid #ddd;padding:6px 10px;font-size:13px}}
tr:nth-child(even){{background:#f9f9f9}}code{{background:#f3f3f3;padding:1px 4px;border-radius:3px}}</style>
</head><body>
<h1>IPL Pipeline Report</h1>
<p><strong>Status:</strong> {status} &nbsp;|&nbsp; <strong>Started:</strong> {run_start.strftime('%Y-%m-%d %H:%M:%S')} &nbsp;|&nbsp; <strong>Duration:</strong> {duration:.1f}s &nbsp;|&nbsp; <strong>New data:</strong> {'Yes' if extract.new_data else 'No'}</p>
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
            msg["Subject"] = f"IPL Pipeline {status} — {run_start.strftime('%Y-%m-%d')}"
            msg["From"] = SMTP_USER; msg["To"] = NOTIFY_EMAIL
            msg.attach(MIMEText(html, "html"))
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
                s.starttls(); s.login(SMTP_USER, SMTP_PASS)
                s.sendmail(SMTP_USER, NOTIFY_EMAIL, msg.as_string())
            log.info(f"Report emailed to {NOTIFY_EMAIL}")
        except Exception as e:
            log.warning(f"Email failed: {e}")
    return md_path
