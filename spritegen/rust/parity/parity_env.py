"""env.py vs Rust: every place (image + depth + layout meta), tiles, transitions, walls, raw renders, terrain chunks,
place() y-sorting and the dais."""
import struct

from common import flat, run
import env as E


def meta(sc):
    s = ";".join(",".join(r) for r in sc["tiles"]) + "|" + "".join("1" if b else "0" for r in sc["walkable"] for b in r) + "|"
    s += ";".join(f"{q['name']},{q['x']},{q['y']},{q['w']},{q['h']},{q['foot'][0]},{q['foot'][1]},{q['z']},{int(bool(q['block']))},{q['on']}"
                  for q in sc["slots"]) + "|"
    s += ";".join(f"{l_[0]},{l_[1]},{l_[2]}" for l_ in sc["lights"])
    s += f"|{sc['place']}|{','.join(sc['report']['used'])}/{','.join(sc['report']['ignored'])}|"
    s += ";".join(f"{x},{y}" for x, y in sorted(sc["_ctx"]["path"])) + "|" + ";".join(f"{x},{y}" for x, y in sc["_ctx"]["exits"])
    b = s.encode()
    b += b"\0" * (-len(b) % 4)
    return len(b) // 4, 1, b


def text(s):
    b = s.encode()
    b += b"\0" * (-len(b) % 4)
    return len(b) // 4, 1, b


def dress_meta(d):
    c3 = lambda c: "-" if not c else ".".join(str(int(v)) for v in tuple(c)[:3])  # noqa: E731
    s = ";".join(f"{e['prop']}/{' '.join(e['tags'])}/{e['tile'][0]},{e['tile'][1]}/{e['footprint'][0]},{e['footprint'][1]}/{e['on']}/"
                 f"{e['anchor'][0]},{e['anchor'][1]}/{e['z']}/{' '.join(e['traits'])}/{e['facing']}/{int(e['block'])}/{e['slot'] or '-'}/"
                 + " ".join(f"{x},{y},{r},{c3(c)}" for x, y, r, c, _ in e["light"]) + "/"
                 + (f"{e['data']['interior']['seed']},{e['data']['interior']['place']}" if e["prop"].startswith("building:") else "")
                 for e in d["placed"])
    s += "|" + "".join("1" if b else "0" for r in d["walkable"] for b in r) + "|"
    s += ";".join(f"{x},{y},{r},{c3(c)}" for x, y, r, c in d["lights"])
    s += f"|{','.join(d['report']['used'])}/{','.join(d['report']['ignored'])}"
    return s


def sc_of(j):
    return E.scene(j["tags"], j.get("w", 16), j.get("h", 12), j.get("seed", 0), j.get("t", 0), tuple(j.get("origin", (0, 0))))


def py(j):
    f = j["fn"]
    if f == "scene":
        sc = sc_of(j)
        if j.get("out") == "meta":
            return meta(sc)
        if j.get("out") == "depth":
            d = [v for r in sc["depth"] for v in r]
            return len(sc["depth"][0]), len(sc["depth"]), struct.pack(f"<{len(d)}i", *d)
        im = sc["image"]
        return len(im[0]), len(im), flat(im)
    if f == "terrain_map":
        im = E.terrain_map(j["tags"], j["x0"], j["y0"], j["w"], j["h"], j["seed"], j["t"])
    elif f == "tile":
        im = E.tile(j["terrain"], j["variant"], j["t"], j.get("color"))
    elif f == "transition":
        im = E.transition(j["lower"], j["upper"], j["mask"], j["t"], j["seed"])
    elif f == "wall_demo":
        im = E._wall_demo(j["m"], j["seed"])
    elif f == "render":
        V = j["V"]
        h, w = len(V) - 1, len(V[0]) - 1
        im = E._rows(E._render({"w": w, "h": h, "V": V, "pal": E.PAL, "seed": j["seed"]}, j["t"])[0], w * E.TS, h * E.TS)
    elif f == "place":
        sc = sc_of(j)
        im, dep = [list(r) for r in sc["image"]], [list(r) for r in sc["depth"]]
        for x, y, sw, sh, *c in j["sprites"]:
            E.place(im, [[tuple(c)] * sw for _ in range(sh)], x, y, dep)
    elif f in ("dress", "interior"):
        d = E.dress(sc_of(j), j.get("props"), j.get("density"), j.get("dseed"), j.get("frames", 1), j.get("auto"))
        if f == "interior":
            e = [e for e in d["placed"] if e["prop"].startswith("building:")][j.get("pick", 0)]
            r = E.interior(d, e, j.get("iw", 12), j.get("ih", 10))
            if j.get("out") != "meta":
                im = r["image"]
                return len(im[0]), len(im), flat(im)
            m = meta(r)[2].rstrip(b"\0").decode() + f"|{r['link']['door'][0]},{r['link']['door'][1]}|" +                 f"{r['link']['out']['place']},{r['link']['out']['seed']},{r['link']['out']['tile'][0]},{r['link']['out']['tile'][1]}"
            return text(m)
        out = j.get("out", "image")
        if out == "meta":
            return text(dress_meta(d))
        if out == "depth":
            dd = [v for r in d["depth"] for v in r]
            return len(d["depth"][0]), len(d["depth"]), struct.pack(f"<{len(dd)}i", *dd)
        im = d["frames"][j["frame"]] if out == "frame" else d["image"]
    elif f == "dais":
        sc = sc_of(j)
        im = [list(r) for r in sc["image"]]
        E._dais(im, *j["dais"])
    return len(im[0]), len(im), flat(im)


jobs = []
for i, name in enumerate(E.PLACES):
    for seed in (1, 2):
        base = {"mod": "env", "fn": "scene", "tags": ["place:" + name], "w": 12 + 4 * (seed - 1), "h": 10 + 2 * (seed - 1), "seed": seed}
        for out in ("image", "depth", "meta"):
            jobs.append(dict(base, out=out))
EXTRA = [["place:tavern_room", "time:night"], ["place:cave", "weather:fog"], ["place:road", "weather:rain"],
         ["place:beach", "time:dawn"], ["place:town_square", "time:night", "light:torch"], ["place:library", "mood:warm"],
         ["place:graveyard", "time:night", "weather:fog", "light:torch"], ["place:swamp", "mood:eerie"], ["place:volcano"],
         ["place:snowfield", "weather:snow"], ["place:tavern_room", "floor:planks:#2a6a4a", "wall:brick:red"],
         ["place:cave", "floor:planks:#6a4a2a", "wall:brick", "time:night", "weather:rain", "mood:eerie", "light:torch", "zork",
          "place:moon", "floor:lava:notacolour", "time:noon", "dusk", "fog"],
         ["dungeon", "night", "mood:#40c8d8"], ["place:jungle", "mood:crimson", "terrain:grass:#806020"], ["floor:#aa5533", "place:inn"],
         ["place:market", "seed:77", "light:torch"], ["place:mountains", "time:dusk"], ["place:ship"], ["place:harbor", "weather:fog"],
         ["place:sewer", "wall:hedge"], ["place:arena", "wall:plaster"], ["place:ruins", "wall:wood"], ["place:oasis", "time:night", "light:torch"]]
for k, tags in enumerate(EXTRA):
    for out in ("image", "depth", "meta"):
        jobs.append({"mod": "env", "fn": "scene", "tags": tags, "w": 14 + k % 5, "h": 9 + k % 4, "seed": k + 3, "t": k % 4, "out": out})
for name, seed, o in (("mountain_pass", 3, (5, -2)), ("forest_clearing", 2, (-3, 7)), ("volcano", 4, (1, 1)), ("swamp", 9, (0, 0)),
                      ("oasis", 3, (0, 0)), ("oasis", 4, (0, 0)), ("mountain_pass", 1, (0, 0)), ("mountain_pass", 2, (0, 0))):
    for out in ("image", "meta"):
        jobs.append({"mod": "env", "fn": "scene", "tags": ["place:" + name], "w": 16, "h": 12, "seed": seed, "origin": list(o), "out": out})
jobs.append({"mod": "env", "fn": "scene", "tags": ["place:forest_clearing"], "w": 24, "h": 16, "seed": 2})
for n in E.ORDER:
    for v in range(E.NV):
        jobs.append({"mod": "env", "fn": "tile", "terrain": n, "variant": v, "t": 0})
    for f in range(E.FRAMES.get(n, 1)):
        jobs.append({"mod": "env", "fn": "tile", "terrain": n, "variant": 1, "t": f})
    jobs.append({"mod": "env", "fn": "tile", "terrain": n, "variant": 0, "t": 0, "color": "#6a4a2a"})
    jobs.append({"mod": "env", "fn": "tile", "terrain": n, "variant": 2, "t": 1, "color": "golden"})
for a in E.ORDER:
    for b in E.ORDER:
        if E.PRIO[a] < E.PRIO[b]:
            for m in (1, 6, 9, 14) if (E.PRIO[a] + E.PRIO[b]) % 3 else range(16):
                jobs.append({"mod": "env", "fn": "transition", "lower": a, "upper": b, "mask": m, "t": m % 4, "seed": m % 3})
for m in E.WPAL:
    for seed in (3, 11):
        jobs.append({"mod": "env", "fn": "wall_demo", "m": m, "seed": seed})
for lo, up in E.PAIRS:
    V = [[up if E.DEMO[r][c] == "#" else lo for c in range(10)] for r in range(6)]
    jobs.append({"mod": "env", "fn": "render", "V": V, "seed": 5, "t": 0})
pond = ("ssssssss", "sswwwwss", "swwwwwws", "swwwwwss", "sswwssss", "ssssssss")
for t in range(4):
    for w_, d_ in (("water", "sand"), ("lava", "ash")):
        jobs.append({"mod": "env", "fn": "render", "V": [[w_ if c == "w" else d_ for c in r] + [d_] for r in pond], "seed": 4, "t": t})
for tags in (["place:forest_clearing"], ["place:snowfield"], ["place:jungle", "terrain:mud:#663322"], ["place:volcano"]):
    for x0, y0, w, h in ((0, 0, 8, 4), (4, 0, 4, 4), (-5, -3, 6, 5)):
        jobs.append({"mod": "env", "fn": "terrain_map", "tags": tags, "x0": x0, "y0": y0, "w": w, "h": h, "seed": 5, "t": 1})
jobs.append({"mod": "env", "fn": "place", "tags": ["place:tavern_room"], "w": 12, "h": 10, "seed": 3,
             "sprites": [[160, 42, 8, 40, 255, 0, 255, 255], [160, 256, 8, 40, 255, 0, 255, 255], [100, 200, 20, 30, 20, 200, 40, 128],
                         [5, 318, 16, 16, 0, 0, 255, 255], [380, 100, 12, 12, 9, 9, 9, 60]]})
jobs.append({"mod": "env", "fn": "dais", "tags": ["place:throne_room"], "w": 12, "h": 10, "seed": 1, "dais": [5, 3, 3, 1]})
DRESS = [(["place:tavern_room", "time:night"], None), (["place:throne_room"], ["prop:banner:red wall:north x2"]),
         (["place:library", "time:dusk"], None), (["place:dungeon_cell"], ["prop:chest trait:trapped near:bed"]),
         (["place:camp", "time:dusk"], None), (["place:graveyard", "time:night", "weather:fog"], None),
         (["place:alchemist_shop", "time:night"], ["prop:crystals trait:enchanted at:center", "prop:statue trait:runed at:corner"]),
         (["place:town_square", "weather:rain"], None), (["place:farm"], None), (["place:harbour", "time:dusk"], None),
         (["place:market_street"], None), (["place:town_square", "weather:snow"], None),
         (["place:tavern_room"], ["prop:table at:5,5", "prop:barrel x3 at:edge", "prop:wizard_hat", "prop:cart at:east",
                                  "prop:torch wall:north", "prop:chest at:nowhere", "prop:rug count:2"])]
DRESS += [(["place:" + p], None) for p in E.PLACES if p not in ("tavern_room", "throne_room", "library", "dungeon_cell", "camp",
                                                                 "graveyard", "alchemist_shop", "town_square", "farm", "harbour", "market_street")]
for k, (tags, props) in enumerate(DRESS):
    base = {"mod": "env", "fn": "dress", "tags": tags, "w": 16, "h": 12, "seed": k + 1, "props": props}
    for out in ("image", "meta") + (("depth",) if k < 4 else ()):
        jobs.append(dict(base, out=out))
jobs.append({"mod": "env", "fn": "dress", "tags": ["place:forest_clearing"], "w": 16, "h": 12, "seed": 3, "density": "high", "out": "meta"})
jobs.append({"mod": "env", "fn": "dress", "tags": ["place:shop"], "w": 14, "h": 10, "seed": 5, "props": ["prop:chest"], "auto": True, "dseed": 9, "out": "meta"})
for f in range(3):
    jobs.append({"mod": "env", "fn": "dress", "tags": ["place:tavern_room", "time:night"], "w": 16, "h": 12, "seed": 2, "frames": 3,
                 "out": "frame", "frame": f})
for tags, seed in ((["place:town_square"], 8), (["place:farm", "time:night"], 9), (["place:market_street"], 12)):
    nb = sum(e["prop"].startswith("building:") for e in E.dress(E.scene(tags, 16, 12, seed))["placed"])
    for pick in range(min(2, nb)):
        for out in ("image", "meta"):
            jobs.append({"mod": "env", "fn": "interior", "tags": tags, "w": 16, "h": 12, "seed": seed, "pick": pick, "out": out})
ONLY = __import__("os").environ.get("PARITY_ONLY")
if ONLY:
    jobs = [j for j in jobs if j["fn"] in ONLY.split(",")]

if __name__ == "__main__":
    import sys
    sys.exit(0 if run("env", jobs, py) else 1)
