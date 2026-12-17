"""Checks correctness after a run: every SAVE/SUBMIT the client saw ACKed must be
in the database exactly once with the same content (lost = 0, duplicates = 0)."""
import json
import sqlite3
import sys


def verify(db_path, loadgen_json):
    out = json.load(open(loadgen_json))
    db = sqlite3.connect(db_path)
    saves = {(s, q): a for s, q, a in db.execute("SELECT student, seq, answer FROM saves")}
    subs = {r[0] for r in db.execute("SELECT student FROM submissions")}
    dup_rows = db.execute("SELECT COUNT(*) FROM (SELECT student, seq, COUNT(*) c FROM saves "
                          "GROUP BY student, seq HAVING c > 1)").fetchone()[0]
    lost = wrong = acked = lost_sub = 0
    latest_ok = True
    answers = {(s, q): (seq, a) for s, q, seq, a in db.execute("SELECT student, qid, seq, answer FROM answers")}
    for c in out["clients"]:
        last = {}
        for seq, qid, ans in c["acked"]:
            acked += 1
            got = saves.get((c["id"], seq))
            if got is None:
                lost += 1
            elif got != ans:
                wrong += 1
            last[qid] = (seq, ans)
        for qid, v in last.items():
            if answers.get((c["id"], qid)) != v:
                latest_ok = False
        if c["submit_ok"] and c["id"] not in subs:
            lost_sub += 1
    return {"acked_saves": acked, "lost_acked": lost, "wrong_content": wrong, "duplicate_rows": dup_rows,
            "latest_answer_correct": latest_ok, "lost_submissions": lost_sub,
            "resume_lists_ok": all(c["resume_held_ok"] for c in out["clients"])}


if __name__ == "__main__":
    print(json.dumps(verify(sys.argv[1], sys.argv[2]), indent=1))
