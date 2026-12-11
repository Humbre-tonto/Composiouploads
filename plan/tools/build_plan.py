"""Builds the Jan 19 - Apr 3, 2027 Shorts plan from plan_content.py.
Outputs (next to this folder's parent): calendar.json, calendar.csv, pipeline/month12..16_content.py
Run: python3 tools/build_plan.py
"""
import csv, json, os, sys, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import plan_content as C

START = dt.date(2027, 1, 19)
# slot hour (UTC) -> kind. 3 quizzes (1 geography), 2 fact-or-fake, 1 would-you-rather a day
LAYOUT = [(1, "geo"), (5, "fof"), (9, "quiz"), (13, "wyr"), (16, "quiz"), (20, "fof")]
QUIZ_HOOKS = ["No googling!", "3 seconds:", "Quick one:", "Gut answer only:", "Lock it in:"]
GEO_HOOKS = ["Geography check:", "Map lovers only:", "No googling!", "3 seconds:"]
CAP_HOOK = "State capital challenge:"
FOF_HOOKS = ["Fact or fake?", "True or false?", "Real or made up?"]
WYR_HOOK = "You have to pick one:"
PROMPT = {"quiz": "Comment A, B or C before the timer ends",
          "fof": "Comment FACT or FAKE before the reveal",
          "wyr": "Comment A or B, and tell us why"}
US_STATES = {"Hawaii","Texas","California","New York State","Florida","Illinois","Pennsylvania","Nevada",
 "Washington State","Kentucky","Michigan","Arizona","Georgia (US state)","Ohio","Alaska","Vermont","Oregon",
 "Louisiana","Missouri","Tennessee","Colorado","Massachusetts","Wisconsin","South Carolina","Montana",
 "North Dakota","Idaho","Maryland","New Jersey","Delaware","Minnesota","Utah"}

def clip(s, n=100):
    if len(s) <= n: return s
    tag = " #Shorts" if s.endswith("#Shorts") else ""
    body = s[: len(s) - len(tag)]
    return body[: n - len(tag) - 1].rstrip() + "…" + tag

def text(kind, it):
    return it[0] if kind != "wyr" else it[0] + " | " + it[1]

def pinned(kind, it):
    t = text(kind, it)
    for k, d in C.PIN.items():
        if t.startswith(k): return dt.date.fromisoformat(d)
    return None

def assign(days, kind, items, per_day):
    """Spread items over days (per_day each). Pinned items land on their date; others keep order."""
    slots = {d: [] for d in days}
    rest = []
    for it in items:
        p = pinned(kind, it)
        if p is not None:
            if p not in slots: raise SystemExit(f"pin outside batch: {text(kind,it)} {p}")
            slots[p].append(it)
        else: rest.append(it)
    for d in days:
        if len(slots[d]) > per_day: raise SystemExit(f"too many pins on {d} for {kind}: {slots[d]}")
        while len(slots[d]) < per_day: slots[d].append(rest.pop(0))
    assert not rest
    return slots

rows, cal_i = [], {"quiz": 0, "fof": 0, "wyr": 0}
os.makedirs(os.path.join(ROOT, "pipeline"), exist_ok=True)
for b, (month, B) in enumerate(C.BATCHES):
    days = [START + dt.timedelta(days=15 * b + i) for i in range(15)]
    geo = C.GEO[15 * b: 15 * b + 15]
    s_geo = assign(days, "quiz", geo, 1)
    s_quiz = assign(days, "quiz", B["quiz"], 2)
    s_fof = assign(days, "fof", B["fof"], 2)
    s_wyr = assign(days, "wyr", B["wyr"], 1)
    bank = {"quiz": [], "fof": [], "wyr": []}
    for di, d in enumerate(days):
        q_iter, f_iter = iter(s_quiz[d]), iter(s_fof[d])
        for hour, kind in LAYOUT:
            if kind == "geo": it, typ = s_geo[d][0], "quiz"
            elif kind == "quiz": it, typ = next(q_iter), "quiz"
            elif kind == "fof": it, typ = next(f_iter), "fof"
            else: it, typ = s_wyr[d][0], "wyr"
            if typ == "quiz":  # spread right answers across A/B/C (most source items list the answer first)
                q0, o0, c0, w0 = it; want = sum(map(ord, q0)) % 3; ans = o0[c0]
                others = [o for i, o in enumerate(o0) if i != c0]; others.insert(want, ans)
                it = (q0, others, want, w0)
            idx = len(bank[typ]); bank[typ].append(it)
            n = len(rows)
            key = f"m{month}_d{di+1:02d}_h{hour:02d}_{typ}"
            r = dict(key=key, file=key + ".mp4", date=d.isoformat(), slot_utc=f"{hour:02d}:00",
                     publish_at=f"{d.isoformat()}T{hour:02d}:00:00Z", batch=f"M{month}", theme=B["name"],
                     format={"geo": "Quiz (geography)", "quiz": "Quiz", "fof": "Fact or Fake", "wyr": "Would You Rather"}[kind],
                     content_type=typ, bank_index=idx, comment_prompt=PROMPT[typ])
            if typ == "quiz":
                q, opts, ci, why = it
                if kind == "geo":
                    place = q.replace("Capital of ", "").rstrip("?")
                    hook = CAP_HOOK if q.startswith("Capital of ") and place in US_STATES else GEO_HOOKS[n % len(GEO_HOOKS)]
                else: hook = QUIZ_HOOKS[n % len(QUIZ_HOOKS)]
                r.update(question=q, option_a=opts[0], option_b=opts[1], option_c=opts[2],
                         answer=f"{'ABC'[ci]}) {opts[ci]}", explanation=why, hook=hook,
                         title=clip(f"{q} 🧠 #Shorts"),
                         voiceover=f"{hook} {q} ... [3-second timer] ... It's {opts[ci]}. {why}")
            elif typ == "fof":
                s, f, e = it
                hook = FOF_HOOKS[n % len(FOF_HOOKS)]
                r.update(question=s, option_a="FACT", option_b="FAKE", option_c="",
                         answer="FACT" if f else "FAKE", explanation=e, hook=hook,
                         title=clip(f"Fact or Fake: {s} 🤔 #Shorts"),
                         voiceover=f"{hook} {s} ... [3-second timer] ... {'Fact!' if f else 'Fake!'} {e}")
            else:
                a, bb = it
                r.update(question=f"Would you rather {a.lower()[0] + a[1:]}, or {bb.lower()[0] + bb[1:]}?",
                         option_a=a, option_b=bb, option_c="", answer="", explanation="", hook=WYR_HOOK,
                         title=clip(f"Would You Rather: {a} or {bb}? #Shorts"),
                         voiceover=f"{WYR_HOOK} {a}, or {bb}? ... Comment A or B, and tell us why.")
            if typ == "quiz":  # like the current Shorts: options listed, answer left for the video and comments
                body = r["question"] + "\n" + "\n".join(f"{l}) {r['option_' + l.lower()]}" for l in "ABC")
                body += f"\n\n{PROMPT[typ]} 👇"
            elif typ == "fof":
                body = f"Fact or Fake? {r['question']}\n\n{PROMPT[typ]} 👇\n\nAnswer: {r['answer']}. {r['explanation']}"
            else:
                body = f"{r['question']}\n\n{PROMPT[typ]} 👇"
            r["description"] = body + "\n\n🔔 Subscribe for a new brain challenge every day!"
            r["tags"] = ["shorts", "trivia", "quiz", "brain teaser", "thedailybrainy", "general knowledge"] + \
                        (["geography", "capitals", "world quiz"] if kind == "geo" else B["tag"])
            rows.append(r)
    # content bank in his format (Quiz entries keep the 'why' as a 4th field; month_batch only reads the first 3)
    with open(os.path.join(ROOT, "pipeline", f"month{month}_content.py"), "w") as fh:
        fh.write(f'"""Month {month}: {B["name"]} ({days[0]} to {days[-1]}). Generated by tools/build_plan.py.\n'
                 'Order = calendar order. QUIZZES items are (question, [A,B,C], correct_index, why);\n'
                 'month_batch.gen_quiz reads only the first three fields."""\n')
        fh.write("FACT_OR_FAKE = " + json.dumps([list(x) for x in bank["fof"]], indent=1, ensure_ascii=False)
                 .replace("true", "True").replace("false", "False") + "\n")
        fh.write("QUIZZES = [tuple(x) for x in " + json.dumps([list(x) for x in bank["quiz"]], indent=1, ensure_ascii=False) + "]\n")
        fh.write("QUIZZES = [(q, o, c) for q, o, c, *_ in QUIZZES]\nQUIZ_WHY = None  # see calendar.json 'explanation'\n")
        fh.write("WYR = " + json.dumps([list(x) for x in bank["wyr"]], indent=1, ensure_ascii=False) + "\n")
        fh.write("FACT_OR_FAKE = [tuple(x) for x in FACT_OR_FAKE]\nWYR = [tuple(x) for x in WYR]\n")

json.dump(rows, open(os.path.join(ROOT, "calendar.json"), "w"), indent=1, ensure_ascii=False)
cols = ["date", "slot_utc", "batch", "theme", "format", "hook", "question", "option_a", "option_b", "option_c",
        "answer", "explanation", "title", "comment_prompt", "voiceover", "key", "content_type", "bank_index", "publish_at"]
with open(os.path.join(ROOT, "calendar.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
print(len(rows), "rows,", rows[0]["date"], "to", rows[-1]["date"])
