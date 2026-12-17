"""Parity harness core: render the same jobs in Python and Rust, assert byte-equal RGBA.
Each module's parity_<mod>.py builds a job list + a Python renderer and calls run()."""
from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RUST = Path(__file__).resolve().parents[1]
SG = RUST.parent
sys.path.insert(0, str(SG))
sys.path.insert(0, str(SG.parent / "python"))
EXE = RUST / "target-gnu" / "release" / "spritegen.exe"


def flat(px) -> bytes:
    """Python frame (rows of rgba tuples) -> raw RGBA bytes."""
    return bytes(c for row in px for p in row for c in p)


def rust(jobs: list) -> tuple[list, float]:
    with tempfile.TemporaryDirectory() as d:
        jf, of = Path(d) / "jobs.json", Path(d) / "out.bin"
        jf.write_text(json.dumps(jobs), encoding="utf-8")
        t = time.perf_counter()
        subprocess.run([str(EXE), "jobs", str(jf), str(of)], check=True)
        dt = time.perf_counter() - t
        data, out, i = of.read_bytes(), [], 0
        while i < len(data):
            w, h = struct.unpack_from("<II", data, i)
            i += 8
            out.append((w, h, data[i:i + w * h * 4]))
            i += w * h * 4
    return out, dt


def run(name: str, jobs: list, py_render) -> bool:
    """py_render(job) -> (w, h, bytes). Prints pass/fail and the first differing pixel of each failure."""
    t = time.perf_counter()
    want = [py_render(j) for j in jobs]
    pdt = time.perf_counter() - t
    got, rdt = rust(jobs)
    ok = 0
    for j, (pw, ph, pb), (rw, rh, rb) in zip(jobs, want, got):
        if (pw, ph, pb) == (rw, rh, rb):
            ok += 1
            continue
        diff = [k // 4 for k in range(0, min(len(pb), len(rb)), 4) if pb[k:k + 4] != rb[k:k + 4]]
        first = diff[0] if diff else None
        where = (first % pw, first // pw) if first is not None else None
        print(f"  FAIL {json.dumps({k: v for k, v in j.items() if k != 'body'})[:160]}: size {pw}x{ph} vs {rw}x{rh}, "
              f"{len(diff)} px differ, first at {where}: py {pb[first * 4:first * 4 + 4] if diff else ''} "
              f"rs {rb[first * 4:first * 4 + 4] if diff else ''}")
    print(f"{name}: {ok}/{len(jobs)} byte-identical  (python {pdt:.2f} s, rust {rdt:.2f} s incl. startup)")
    return ok == len(jobs)
