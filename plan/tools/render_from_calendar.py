"""Render the planned Shorts with the existing renderer (pipeline/month_batch.py), one batch at a time.

Usage (from the repo root, after copying plan/pipeline/month1X_content.py into pipeline/):
    MONTH=12 python3 plan/tools/render_from_calendar.py              # whole batch
    MONTH=12 python3 plan/tools/render_from_calendar.py 2027-01-19   # one day
    MONTH=12 python3 plan/tools/render_from_calendar.py --dry-run    # list what would render
Output names are the calendar 'file' values, written to month_batch.OUTDIR. Existing files are skipped.
Note: month_batch reads MONTH at import time, so run one process per batch.
Set SHORTS_V2=1 for the hook / why / comment-prompt version (Jan 2027 plan). Without it, output is unchanged.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PLAN = os.path.dirname(HERE)
REPO = os.getcwd()
month = int(os.environ["MONTH"])
args = [a for a in sys.argv[1:] if not a.startswith("--")]
dry = "--dry-run" in sys.argv
rows = [r for r in json.load(open(os.path.join(PLAN, "calendar.json"))) if r["batch"] == f"M{month}"]
if args: rows = [r for r in rows if r["date"] in args]
if dry:
    for r in rows: print(r["date"], r["slot_utc"], r["file"], "|", r["title"])
    sys.exit(0)
sys.path.insert(0, os.path.join(REPO, "pipeline"))
os.chdir(os.path.join(REPO, "pipeline"))
import month_batch as mb   # needs pipeline/month{MONTH}_content.py in place
gen = {"quiz": mb.gen_quiz, "fof": mb.gen_factorfake, "wyr": mb.gen_wyr}
for r in rows:
    out = os.path.join(mb.OUTDIR, r["file"])
    if os.path.exists(out): print(r["file"], "exists"); continue
    # SHORTS_V2=1 adds the spoken hook, the spoken quiz "why" line and the on-screen comment prompt.
    extra = None
    if os.environ.get("SHORTS_V2") == "1":
        extra = dict(hook=r["hook"], prompt=r["comment_prompt"],
                     why=r["explanation"] if r["content_type"] == "quiz" else None)
    tot = gen[r["content_type"]](r["bank_index"], out, extra)
    print(r["date"], r["slot_utc"], r["file"], round(tot, 1))
