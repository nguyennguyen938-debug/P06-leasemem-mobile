#!/usr/bin/env python3
"""G24 (F10, 28/11): does a MediaStore bracket ever certify FRESH wrongly on the query path of the B4 race?

Per trial the client (Revision.bracketOp) takes one anchor of the Pictures/lm/ rows in three steps: (1) getVersion and
getGeneration, (2) one query with generation_modified, (3) getVersion and getGeneration again. The mutator app writes
MediaStore once (update, insert or delete, as in B4) at one of five positions: before step 1, between 1 and 2, during
2, between 2 and 3, after 3. "During 2" uses the mutator's mutate_at: it sleeps on the device until wall time AT and
writes, while the client starts its query at AT + delta (delta seeded, from -10 to 80 ms), both on the device clock;
the record keeps both intervals so the analysis classifies where the write actually fell. bracket_validate then
returns the verdict of the bracket certificate (V1, G1) and of StampCheck as in B4 (V2, G2, read after the values)
under one rule (Revision.java), and the truth: a fresh query at the end. A wrong certification is FRESH while a cached
media fact differs from the truth. Writes and deletes P06's own Pictures/lm/ fixture images only.
Usage: g24_bracket.py SERIAL OUT.jsonl [N=20]   (N rounds; each round runs every kind x position once, shuffled)
"""
import json, os, random, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "revision"))
from run import setup, lmdrv

POS = ("before1", "b1_b2", "during2", "b2_b3", "after3")
KINDS = ("update", "insert", "delete")
LEAD_MS = 3500          # mutate_at: time for the broadcast to reach the mutator (one adb call is about 1.3 s on Device Farm)
SEED = 20261128

serial, out = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 20
c, w = setup(serial, Path(out).parent); d = c.d
if "media" in d.excluded:
    raise SystemExit("G24 needs MediaStore (media is excluded on this device)")
rng = random.Random(SEED)


def mutate(kind, at=None):
    if at is None:
        return w.mutate("media", kind)
    w.n += 1
    tag = "%d%03d" % (int(time.time()) % 100000, w.n % 1000)
    r = d.mut("mutate_at", "media", kind, extra="--es tag %s --el at %d" % (tag, at), timeout=20 + LEAD_MS / 1000)
    if not r.get("ok"):
        raise RuntimeError("mutate_at failed: media %s %s" % (kind, r))
    return {"src": "media", "kind": kind, "tag": tag, "t_pre": r["t_pre"], "t_dev": r["t_post"], "did": r.get("did"),
            "at": at, "mut_start": r.get("mut_start"), "mut_end": r.get("mut_end")}


def wall(b, k):
    """A client ns() stamp of step b in device wall ms."""
    return b[k] / 1e6 + b["wall_offset_ms"]


def summary(r):
    """Derived fields for reading the file; the analysis recomputes them from the raw fields."""
    v = r["v"]; cached, truth = v["cached"], v["truth"]["values"]
    stale = sorted(f for f in cached if cached[f] != truth.get(f))
    s = {"stale_facts": stale}
    for k in ("bracket", "stamp"):
        s[k] = v[k]["verdict"]; s[k + "_wrong"] = s[k] == "FRESH" and bool(stale)
    m, b2 = r.get("mutation") or {}, r["b2"]
    if m.get("mut_start") is not None:   # during2: where the write fell against the query, on the device clock
        q0, q1 = wall(b2, "start_ns"), wall(b2, "end_ns")
        s["actual"] = "b1_b2" if m["mut_end"] < q0 else "b2_b3" if m["mut_start"] > q1 else "overlap"
        s["write_ms"], s["query_ms"] = [m["mut_start"], m["mut_end"]], [round(q0, 3), round(q1, 3)]
    s["row_ahead"] = b2["max_gen_modified"] > r["b3"]["generation"]   # a row the query saw, above the generation read after it
    return s


def trial(r, kind, pos):
    """Fills r in place, so a failing trial keeps the steps it reached."""
    w.ensure_base()
    if pos == "before1":
        r["mutation"] = mutate(kind)
    r["b1"] = c.call("bracket_begin")
    if pos == "b1_b2":
        r["mutation"] = mutate(kind)
    if pos == "during2":
        at = int(r["b1"]["wall_ms"]) + LEAD_MS; r["delta_planned_ms"] = delta = rng.randint(-10, 80); box = {}

        def go():
            try:
                box["m"] = mutate(kind, at)
            except Exception as e:
                box["e"] = e
        th = threading.Thread(target=go); th.start()
        r["b2"] = c.call("bracket_query", at_wall_ms=at + delta)
        th.join(60)
        if "e" in box or "m" not in box:
            raise RuntimeError("during2 write: %r" % box.get("e", "no answer"))
        r["mutation"] = box["m"]
    else:
        r["b2"] = c.call("bracket_query")
    if pos == "b2_b3":
        r["mutation"] = mutate(kind)
    r["b3"] = c.call("bracket_end")
    if pos == "after3":
        r["mutation"] = mutate(kind)
    r["v"] = c.call("bracket_validate")
    r["summary"] = summary(r)


DEADLINE = float(os.environ.get("P06_DEADLINE") or 0)   # campaign.py --budget-min: stop between rounds, never mid-round
with lmdrv.open_new(out) as f:
    t_round = 0.0
    for i in range(n):
        if DEADLINE and time.time() + 1.3 * t_round + 60 > DEADLINE:
            f.write(json.dumps({**d.meta(), "serial": serial, "exp": "g24_stop", "rounds_done": i, "rounds_planned": n,
                                "reason": "deadline", "round_s": round(t_round, 1)}) + "\n"); f.flush()
            print("stopped before round %d of %d: deadline" % (i, n), flush=True)
            break
        t0 = time.time()
        cells = [(k, p) for k in KINDS for p in POS]; rng.shuffle(cells)
        for kind, pos in cells:
            r = {**d.meta(), "serial": serial, "exp": "g24_bracket", "round": i, "kind": kind, "pos": pos, "seed": SEED, "lead_ms": LEAD_MS}
            try:
                trial(r, kind, pos)
            except Exception as e:
                r["error"] = repr(e)
                if not d.pid():
                    d.launch(); d.sh(d.u("am start-foreground-service -n %s/.FgService" % lmdrv.CPKG))
            f.write(json.dumps(r) + "\n"); f.flush()
            s = r.get("summary") or {}
            print(i, kind, pos, r.get("error", "ok")[:80], s.get("bracket"), s.get("stamp"), s.get("stale_facts"), s.get("actual", ""), flush=True)
        t_round = time.time() - t0
