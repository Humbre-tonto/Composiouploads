"""Build queue entries for the planned Shorts in the same shape as the repo's queue.json.

Usage (repo root):  python3 plan/tools/build_queue_next.py [--batches M12,M13]
Writes plan/queue_next.json. It does NOT touch queue.json; appending is a separate, deliberate step.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.dirname(HERE)
rows = json.load(open(os.path.join(PLAN, "calendar.json")))
if "--batches" in sys.argv:
    keep = set(sys.argv[sys.argv.index("--batches") + 1].split(","))
    rows = [r for r in rows if r["batch"] in keep]
promo = []
try:  # reuse the long-form cross-promo rotation from the repo, if it's there
    sys.path.insert(0, os.path.join(os.getcwd(), "pipeline")); import build_queue as bq; promo = bq.LONG_FORM
except Exception: pass
q = []
for k, r in enumerate(rows):
    desc = r["description"]
    if promo:
        name, url = promo[k % len(promo)]
        desc = desc.replace("\n\n🔔", f"\n\n🎬 Full trivia episode: {name} → {url}\n🔔")
    desc += "\n\n#shorts #trivia #quiz #" + r["tags"][6].replace(" ", "")
    assert len(r["title"]) <= 100 and r["title"].endswith("#Shorts"), r["key"]
    q.append(dict(key=r["key"], file=r["file"], title=r["title"], description=desc, tags=r["tags"],
                  categoryId="27", planned_publish=r["publish_at"], status="pending", video_id=None))
json.dump(q, open(os.path.join(PLAN, "queue_next.json"), "w"), indent=1, ensure_ascii=False)
print(len(q), "entries ->", os.path.join(PLAN, "queue_next.json"), q[0]["planned_publish"], "to", q[-1]["planned_publish"])
