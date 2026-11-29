#!/usr/bin/env python3
"""G25 (F12, 29/11): a cached-fact task on a photo album, "send the trip photos to Dana", at two sizes.

The fact is the set of images in the album Pictures/Trip/. At each step the four client policies of Revision.g25Decide
(refresh, bracket = the G24 rule, bracket_fast = G24 rule plus "version and generation unchanged -> FRESH", stamp =
StampCheck as in B4) each decide the list to send, in a seeded order; right after each decision the client reads the
album again (truth at the effect) and records whether the list differs. Nothing is sent anywhere.
Between steps the mutator app changes the volume on a seeded schedule: nothing, an image added to the album, an album
image deleted, an image added elsewhere (Pictures/Other/). In "during" steps one album write is timed with the
mutator's `album` op (device wall time AT) while the target policy starts deciding at AT + delta, on the device clock;
half of them follow an album insert, so the caches are invalid and the target policy is refreshing when the write lands.
Levels: small (album 10, elsewhere 40) then large (album 200, elsewhere 9800; grown with bulk_images as in G15).
Writes P06's own images under Pictures/Trip/ and Pictures/Other/ only.
Usage: g25_task.py SERIAL OUT.jsonl [STEPS=60]   (STEPS per level; P06_DEADLINE stops it between steps)
"""
import json, os, random, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "revision"))
from run import setup, lmdrv

ALBUM, OTHER = "Pictures/Trip/", "Pictures/Other/"
POLICIES = ("refresh", "bracket", "bracket_fast", "stamp")
LEVELS = (("small", 10, 40), ("large", 200, 9800))
KINDS = (("none", .25), ("album_insert", .22), ("album_delete", .18), ("other_insert", .2), ("during", .15))
LEAD_MS, SEED = 3500, 20261129
MS_PER_IMAGE = 0.06          # bulk_images on the Pixel 8a: 10k images in 557 s (G15)

serial, out = sys.argv[1], sys.argv[2]
steps = int(sys.argv[3]) if len(sys.argv) > 3 else 60
DEADLINE = float(os.environ.get("P06_DEADLINE") or 0)
c, w = setup(serial, Path(out).parent); d = c.d
if "media" in d.excluded:
    raise SystemExit("G25 needs MediaStore (media is excluded on this device)")
rng = random.Random(SEED)
clock = {}                    # device wall ms minus host ms, from the last client answer


def call(op, **kw):
    t = time.time(); r = c.call(op, **kw)
    if "wall_ms" in r:
        clock["off"] = r["wall_ms"] - (t + time.time()) / 2 * 1000
    return r


def album(action, path, at=None):
    w.n += 1; tag = "%d%03d" % (int(time.time()) % 100000, w.n % 1000)
    extra = "--es tag %s --ei idx %d" % (tag, rng.randrange(100000)) + (" --el at %d" % at if at else "")
    r = d.mut("album", action, path, extra=extra, timeout=30)
    if not r.get("ok"):
        raise RuntimeError("album %s %s: %s" % (action, path, r))
    return {"action": action, "path": path, "tag": tag, "did": r.get("did"), "t_pre": r.get("t_pre"), "t_post": r.get("t_post"),
            "mut_start": r.get("mut_start"), "mut_end": r.get("mut_end"), "at": at}


def grow(path, prefix, have, target):
    t0 = time.time()
    while have < target:
        k = min(200, target - have)
        d.mut("bulk_images", str(k), "%s%d" % (prefix, have), extra="--es path %s" % path, timeout=400)
        have += k
    return round(time.time() - t0, 1)


def late(extra_s=0):
    return DEADLINE and time.time() + extra_s + 60 > DEADLINE


with lmdrv.open_new(out) as f:
    put = lambda r: (f.write(json.dumps(r) + "\n"), f.flush())
    have = {ALBUM: 0, OTHER: 0}
    for level, n_album, n_other in LEVELS:
        need = (n_album - have[ALBUM]) + (n_other - have[OTHER])
        if late(need * MS_PER_IMAGE + 180):
            put({**d.meta(), "serial": serial, "exp": "g25_stop", "level": level, "reason": "deadline before growing"}); break
        grow_s = grow(ALBUM, "trip", have[ALBUM], n_album) + grow(OTHER, "other", have[OTHER], n_other)
        have = {ALBUM: n_album, OTHER: n_other}; time.sleep(10)
        lev = {**d.meta(), "serial": serial, "exp": "g25_level", "level": level, "album_target": n_album, "other_target": n_other,
               "grow_s": grow_s, "count": call("g25_count", album=ALBUM)}
        call("g25_reset"); lev["warmup"] = [call("g25_decide", policy=p, album=ALBUM) for p in POLICIES]
        put(lev); print("level", level, lev["count"].get("n"), lev["count"].get("volume_images"), "grow", grow_s, flush=True)
        for i in range(steps):
            if late(15):
                put({**d.meta(), "serial": serial, "exp": "g25_stop", "level": level, "step": i, "reason": "deadline"}); break
            kind = rng.choices([k for k, _ in KINDS], [p for _, p in KINDS])[0]
            order = list(POLICIES); rng.shuffle(order)
            r = {**d.meta(), "serial": serial, "exp": "g25_step", "level": level, "step": i, "kind": kind, "order": order, "seed": SEED,
                 "mutations": [], "decisions": {}}
            try:
                if kind in ("album_insert", "other_insert"):
                    r["mutations"].append(album("insert", ALBUM if kind == "album_insert" else OTHER))
                elif kind == "album_delete":
                    r["mutations"].append(album("delete", ALBUM))
                elif kind == "during":
                    r["target"] = target = rng.choice(POLICIES); r["pre_insert"] = rng.random() < .5
                    r["mid_action"] = mid = rng.choice(("insert", "delete")); r["delta_planned_ms"] = delta = rng.randint(-100, 80)
                    if r["pre_insert"]:
                        r["mutations"].append(album("insert", ALBUM))
                for p in order:
                    if kind == "during" and p == target:
                        at = int(time.time() * 1000 + clock.get("off", 0)) + LEAD_MS; box = {}

                        def go():
                            try:
                                box["m"] = album(mid, ALBUM, at)
                            except Exception as e:
                                box["e"] = e
                        th = threading.Thread(target=go); th.start()
                        r["decisions"][p] = call("g25_decide", policy=p, album=ALBUM, at_wall_ms=at + delta)
                        th.join(60)
                        if "m" not in box:
                            raise RuntimeError("during write: %r" % box.get("e", "no answer"))
                        r["mutations"].append(dict(box["m"], during=True))
                    else:
                        r["decisions"][p] = call("g25_decide", policy=p, album=ALBUM)
            except Exception as e:
                r["error"] = repr(e)
                if not d.pid():
                    d.launch(); d.sh(d.u("am start-foreground-service -n %s/.FgService" % lmdrv.CPKG))
            put(r)
            print(level, i, kind, r.get("error", "ok")[:80], " ".join("%s:%s%s" % (p, x["verdict"][0], "!" if x.get("wrong") else "")
                                                                     for p, x in r["decisions"].items()), flush=True)
