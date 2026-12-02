"""game.db — the app's campaign store (docs/features/agent-crew.md Part 1).

One SQLite file per campaign: games/<slug>/game.db. The `.md` folder is only an edge format:
  import_folder  .md folder -> game.db   (a skill save the app opens, once; or re-import after outside edits)
  export         game.db   -> .md folder (on quit, for the skill, world packs, the story book)
Every save file's bytes are kept verbatim in `doc`, so import -> export is lossless by construction. The typed tables
(field, stat, item, skill) are a view the app derives from the docs with its existing parsers (`derive`); the docs stay
the truth, the view is refreshed in the same transaction as any write.

VPath is a pathlib-like handle over `doc`, so the existing parsers (`game_dir / "STATE.md"`, read_text, iterdir, glob)
read from the db unchanged. str(VPath) is "save:<slug>/<rel>" on purpose: code that hands it to open()/os fails loudly
instead of silently reading a stale exported copy.
"""
from __future__ import annotations

import fnmatch
import hashlib
import io
import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

DB_NAME = "game.db"
SCHEMA_VERSION = "1"
SKIP_DIRS = {".cache", ".backup", ".trash"}
SKIP_FILES = {DB_NAME, DB_NAME + "-wal", DB_NAME + "-shm", DB_NAME + "-journal", DB_NAME + ".tmp"}
BACKUP_KEEP = 5
BACKUP_EVERY = 10   # turns (Records calls maybe_backup after each turn)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS doc (path TEXT PRIMARY KEY, body BLOB NOT NULL, mtime REAL NOT NULL);
-- what the .md folder held at the last import/export (path -> sha256): outside-edit detection + export deletes
CREATE TABLE IF NOT EXISTS synced (path TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
-- typed view, derived from the docs (derive): field/value rows of STATE, CAMPAIGN, CHARACTER
CREATE TABLE IF NOT EXISTS field (file TEXT, ord INTEGER, key TEXT, value TEXT, PRIMARY KEY (file, ord));
CREATE TABLE IF NOT EXISTS stat (actor TEXT, key TEXT, value REAL, max REAL, raw TEXT, kind TEXT,
                                 PRIMARY KEY (actor, kind, key));
CREATE TABLE IF NOT EXISTS item (owner TEXT, ord INTEGER, name TEXT, qty TEXT, slot TEXT, props TEXT,
                                 PRIMARY KEY (owner, ord));
CREATE TABLE IF NOT EXISTS skill (actor TEXT, node TEXT, name TEXT, branch TEXT, kind TEXT, tier INTEGER,
                                  status TEXT, cost INTEGER, requires TEXT, PRIMARY KEY (actor, node));
-- crew tables (filled from stage 3 on: Records / World / Heart / Director)
CREATE TABLE IF NOT EXISTS agenda (npc TEXT PRIMARY KEY, goal TEXT, plan TEXT, mood TEXT, updated_turn INTEGER);
CREATE TABLE IF NOT EXISTS routine (npc TEXT, from_time TEXT, to_time TEXT, place TEXT);
CREATE TABLE IF NOT EXISTS event (id TEXT PRIMARY KEY, at INTEGER, place TEXT, who TEXT, what TEXT, state TEXT);  -- at = turn number
CREATE TABLE IF NOT EXISTS clock (id TEXT PRIMARY KEY, label TEXT, filled INTEGER, size INTEGER);
CREATE TABLE IF NOT EXISTS turn_log (n INTEGER PRIMARY KEY, player_text TEXT, scene TEXT, changes TEXT, rolls TEXT);
CREATE TABLE IF NOT EXISTS prep (for_turn INTEGER, dept TEXT, payload TEXT, PRIMARY KEY (for_turn, dept));
-- the turn journal (phase6-robustness.md): each doc's body before this play turn first wrote it (NULL = absent)
CREATE TABLE IF NOT EXISTS undo (path TEXT PRIMARY KEY, body BLOB, new BLOB);
-- Heart (crew idle wave): turns two characters spent in the same scene
CREATE TABLE IF NOT EXISTS together (a TEXT, b TEXT, turns INTEGER, last_turn INTEGER, PRIMARY KEY (a, b));
-- practice ledger (practice.py): derived from PRACTICE.md, so the skill-only save carries it
CREATE TABLE IF NOT EXISTS practice (actor TEXT, skill TEXT, name TEXT, sessions INTEGER, minutes INTEGER,
                                     last_turn INTEGER, PRIMARY KEY (actor, skill));
-- world tree (world.py): derived from WORLDTREE.md, so the .md save and world packs carry it
CREATE TABLE IF NOT EXISTS place (id TEXT PRIMARY KEY, ord INTEGER, level TEXT, kind TEXT, parent TEXT, name TEXT,
                                  size TEXT, ruler_npc TEXT, gov TEXT, house TEXT, relations TEXT, state TEXT, since TEXT);
CREATE TABLE IF NOT EXISTS office (place TEXT, ord INTEGER, title TEXT, npc TEXT, PRIMARY KEY (place, title, npc));
CREATE TABLE IF NOT EXISTS service (place TEXT, ord INTEGER, service TEXT, tier TEXT, price INTEGER,
                                    PRIMARY KEY (place, service, tier));
"""
# ponytail: `practice` is not in DUMP_TABLES (its source PRACTICE.md is, via doc); add it with a store_vectors regen
VIEW_TABLES = ("field", "stat", "item", "skill", "practice")
# tables whose truth has an .md copy (QUESTS.md / PARTY.md / TRADE.md; wave 2: EXPLORE.md / ALMANAC.md / CODEX.md /
# HOUSING.md): an import drops them so they rebuild from it
MIRRORED = ("quest", "party", "standing", "merchant", "ware", "haggle", "dungeon", "room", "route", "almanac", "codex",
            "holding", "upgrade", "staff", "stash", "animal", "animal_limit",
            "cf_species", "cf_food", "cf_buff", "cf_spot", "arena_foe", "arena_bout", "race", "race_runner", "race_bet",   # + wave 3
            "ghost", "ghost_beat",   # + Phase 4 (GHOST.md)
            "ripple_dep", "ripple_log", "ripple_news",   # + Phase 5 (RIPPLE.md)
            "fact_run", "fact_beat", "fact_death", "fact_deed", "fact_change", "fact_whatif",   # + lineage (LINEAGE.md)
            "dim_hero", "dim_place", "dim_faction", "dim_era", "summary")   # + summaries (SUMMARIES.md)
DUMP_TABLES = ("doc", "field", "stat", "item", "skill", "agenda", "routine", "event", "clock", "turn_log")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _norm(rel: str) -> str:
    parts = [p for p in str(rel).replace("\\", "/").split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError(f"path escapes the save: {rel}")
    return "/".join(parts)


# ---------------------------------------------------------------- Save (one open campaign db)

class Save:
    """One campaign's game.db. Shared per db path (open()), one connection, a lock: the UI thread and the turn worker
    both use it. ponytail: one lock per save, a reader pool only if a profile ever shows contention."""

    _open: dict[str, "Save"] = {}
    _open_lock = threading.Lock()

    def __init__(self, game_dir: Path):
        self.dir = Path(game_dir)
        self.db = self.dir / DB_NAME
        self.lock = threading.RLock()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.db, check_same_thread=False, isolation_level=None)
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=NORMAL")
        self.con.executescript(SCHEMA)
        try:   # an undo table from before the `new` column (2026-11-29 dev builds)
            self.con.execute("ALTER TABLE undo ADD COLUMN new BLOB")
        except sqlite3.OperationalError:
            pass
        if self.meta("schema_version") is None:
            self.set_meta("schema_version", SCHEMA_VERSION)
        self._tx = 0
        self._stager: int | None = None   # the thread whose doc writes the turn journal records (stage)

    @classmethod
    def open(cls, game_dir) -> "Save":
        key = str(Path(game_dir).resolve()).lower()
        with cls._open_lock:
            s = cls._open.get(key)
            if s is None:
                s = cls._open[key] = cls(Path(game_dir))
            return s

    def close(self) -> None:
        with Save._open_lock:
            Save._open.pop(str(self.dir.resolve()).lower(), None)
        with self.lock:
            self.con.close()

    @property
    def root(self) -> "VPath":
        return VPath(self, "")

    @property
    def slug(self) -> str:
        return self.dir.name

    # -- transactions: writes inside `with save.tx():` commit together (one turn = one transaction)
    @contextmanager
    def tx(self):
        with self.lock:
            if self._tx == 0:
                self.con.execute("BEGIN IMMEDIATE")
            self._tx += 1
            try:
                yield self
            except BaseException:
                self._tx -= 1
                if self._tx == 0:
                    self.con.execute("ROLLBACK")
                raise
            self._tx -= 1
            if self._tx == 0:
                self.con.execute("COMMIT")

    def meta(self, k: str) -> str | None:
        with self.lock:
            r = self.con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def set_meta(self, k: str, v) -> None:
        with self.lock:
            self.con.execute("INSERT INTO meta(k,v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                             (k, None if v is None else str(v)))

    # -- docs
    def get(self, rel: str) -> bytes | None:
        with self.lock:
            r = self.con.execute("SELECT body FROM doc WHERE path=?", (_norm(rel),)).fetchone()
        return bytes(r[0]) if r else None

    def mtime(self, rel: str) -> float | None:
        with self.lock:
            r = self.con.execute("SELECT mtime FROM doc WHERE path=?", (_norm(rel),)).fetchone()
        return r[0] if r else None

    def put(self, rel: str, data: bytes | str, mtime: float | None = None) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        rel = _norm(rel)
        if not rel:
            raise ValueError("empty path")
        if self.is_dir(rel):
            raise IsADirectoryError(f"is a directory: {rel}")
        parts = rel.split("/")
        for i in range(1, len(parts)):
            if self.mtime("/".join(parts[:i])) is not None:
                raise NotADirectoryError(f"not a directory: {'/'.join(parts[:i])}")
        with self.tx():
            self._journal(rel, data)
            self.con.execute("INSERT INTO doc(path, body, mtime) VALUES (?,?,?) ON CONFLICT(path) DO UPDATE SET "
                             "body=excluded.body, mtime=excluded.mtime", (rel, data, mtime or time.time()))
            self.set_meta("dirty", "1")

    def delete(self, rel: str) -> bool:
        with self.tx():
            self._journal(_norm(rel), None)
            n = self.con.execute("DELETE FROM doc WHERE path=?", (_norm(rel),)).rowcount
            if n:
                self.set_meta("dirty", "1")
        return bool(n)

    # -- the turn journal (phase6-robustness.md): a play turn's doc writes before its commit (the GM's @@SAVE / tool /
    # BOOKKEEP files, the crew's pre-commit writes) are undone unless the commit lands. stage() at the turn start,
    # unstage() inside the commit transaction, restore() at the turn end (no commit: cancelled, provider error, a
    # failed commit) and at load (a crash mid-turn). Only the staging thread's writes are journalled (a previous
    # turn's idle wave keeps its own). Each row: the doc before the turn's first write (body) and the turn's last
    # write (new); restore puts a doc back only while it still holds the turn's own `new` — a later write by another
    # thread (the idle wave) is kept. ponytail: an idle write BETWEEN two turn writes of one doc is undone with them.
    def _journal(self, rel: str, new: bytes | None) -> None:
        if self._stager == threading.get_ident():
            self.con.execute("INSERT OR IGNORE INTO undo(path, body) VALUES (?, (SELECT body FROM doc WHERE path=?))",
                             (rel, rel))
            self.con.execute("UPDATE undo SET new=? WHERE path=?", (new, rel))

    def stage(self) -> None:
        with self.tx():
            self.con.execute("DELETE FROM undo")
            self.set_meta("staging", "1")
        self._stager = threading.get_ident()

    def unstage(self) -> None:
        """Inside the commit transaction: the turn's writes are now the turn (a rollback keeps the journal)."""
        self._stager = None
        if self.meta("staging") == "1":
            with self.tx():
                self.con.execute("DELETE FROM undo")
                self.set_meta("staging", "0")

    def restore(self) -> int:
        """Undo an uncommitted turn's doc writes (the journal) -> how many docs went back."""
        self._stager = None
        if self.meta("staging") != "1":
            return 0
        with self.tx():
            rows = self.con.execute("SELECT path, body, new FROM undo").fetchall()
            back = 0
            for rel, body, new in rows:
                cur = self.con.execute("SELECT body FROM doc WHERE path=?", (rel,)).fetchone()
                if (bytes(cur[0]) if cur else None) != (bytes(new) if new is not None else None):
                    continue   # another thread wrote it after this turn: its content stays
                back += 1
                if body is None:
                    self.con.execute("DELETE FROM doc WHERE path=?", (rel,))
                else:
                    self.con.execute("INSERT INTO doc(path, body, mtime) VALUES (?,?,?) ON CONFLICT(path) DO UPDATE SET "
                                     "body=excluded.body, mtime=excluded.mtime", (rel, body, time.time()))
            self.con.execute("DELETE FROM undo")
            self.set_meta("staging", "0")
            self.set_meta("dirty", "1")
        return back

    def paths(self, prefix: str = "") -> list[str]:
        """Every doc path under `prefix` (a directory rel, '' = all), sorted."""
        prefix = _norm(prefix)
        with self.lock:
            if not prefix:
                rows = self.con.execute("SELECT path FROM doc ORDER BY path").fetchall()
            else:
                lo = prefix + "/"
                rows = self.con.execute("SELECT path FROM doc WHERE path >= ? AND path < ? ORDER BY path",
                                        (lo, prefix + "0")).fetchall()   # '0' sorts right after '/'
        return [r[0] for r in rows]

    def is_dir(self, rel: str) -> bool:
        rel = _norm(rel)
        if not rel:
            return True
        with self.lock:
            return self.con.execute("SELECT 1 FROM doc WHERE path >= ? AND path < ? LIMIT 1",
                                    (rel + "/", rel + "0")).fetchone() is not None


# ---------------------------------------------------------------- VPath (pathlib-like view of the docs)

class _Stat:
    def __init__(self, size: int, mtime: float):
        self.st_size, self.st_mtime, self.st_mode = size, mtime, 0o100644
        self.st_mtime_ns = int(mtime * 1e9)


class VPath:
    __slots__ = ("save", "rel")

    def __init__(self, save: Save, rel: str = ""):
        self.save, self.rel = save, _norm(rel)

    # -- pure path ops
    def __truediv__(self, other) -> "VPath":
        o = other.rel if isinstance(other, VPath) else str(other)
        return VPath(self.save, f"{self.rel}/{o}" if self.rel else o)

    def joinpath(self, *parts) -> "VPath":
        p = self
        for x in parts:
            p = p / x
        return p

    @property
    def name(self) -> str:
        return self.rel.rsplit("/", 1)[-1] if self.rel else self.save.slug

    @property
    def stem(self) -> str:
        return PurePosixPath(self.name).stem

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.name).suffix

    @property
    def parent(self):
        """The campaign root's parent is the real games folder on disk (packs/, .trash/ live there)."""
        if not self.rel:
            return self.save.dir.parent
        return VPath(self.save, self.rel.rsplit("/", 1)[0] if "/" in self.rel else "")

    @property
    def parts(self) -> tuple[str, ...]:
        return tuple(self.rel.split("/")) if self.rel else ()

    def with_suffix(self, s: str) -> "VPath":
        return self.parent / (self.stem + s)

    def with_name(self, n: str) -> "VPath":
        return self.parent / n

    def relative_to(self, other) -> PurePosixPath:
        base = other.rel if isinstance(other, VPath) else ""
        if base and not (self.rel == base or self.rel.startswith(base + "/")):
            raise ValueError(f"{self.rel} is not under {base}")
        return PurePosixPath(self.rel[len(base):].lstrip("/") or ".")

    def as_posix(self) -> str:
        return self.rel

    def resolve(self) -> "VPath":
        return self

    def __str__(self) -> str:
        return f"save:{self.save.slug}/{self.rel}"

    __repr__ = __str__

    def __eq__(self, o) -> bool:
        return isinstance(o, VPath) and o.save is self.save and o.rel == self.rel

    def __hash__(self) -> int:
        return hash((id(self.save), self.rel))

    def __lt__(self, o) -> bool:
        return self.rel < o.rel

    # -- reads
    def read_bytes(self) -> bytes:
        b = self.save.get(self.rel)
        if b is None:
            raise FileNotFoundError(str(self))
        return b

    def read_text(self, encoding: str = "utf-8", errors: str = "strict") -> str:
        # like pathlib's text mode: universal newlines
        return self.read_bytes().decode(encoding or "utf-8", errors).replace("\r\n", "\n").replace("\r", "\n")

    def open(self, mode: str = "r", encoding: str | None = None, errors: str | None = None, newline=None):
        if "r" in mode:
            b = self.read_bytes()
            return io.BytesIO(b) if "b" in mode else io.StringIO(
                b.decode(encoding or "utf-8", errors or "strict"), newline=newline)
        return _Writer(self, mode, encoding or "utf-8")

    def exists(self) -> bool:
        return self.is_file() or self.is_dir()

    def is_file(self) -> bool:
        return bool(self.rel) and self.save.mtime(self.rel) is not None

    def is_dir(self) -> bool:
        return self.save.is_dir(self.rel)

    def stat(self) -> _Stat:
        b, m = self.save.get(self.rel), self.save.mtime(self.rel)
        if b is None:
            if self.is_dir():
                return _Stat(0, 0.0)
            raise FileNotFoundError(str(self))
        return _Stat(len(b), m)

    def iterdir(self):
        seen: set[str] = set()
        cut = len(self.rel) + 1 if self.rel else 0
        if self.rel and not self.is_dir():
            raise NotADirectoryError(str(self))
        for p in self.save.paths(self.rel):
            head = p[cut:].split("/", 1)[0]
            if head not in seen:
                seen.add(head)
                yield self / head

    def glob(self, pattern: str):
        if pattern.startswith("**/"):
            yield from self.rglob(pattern[3:])
            return
        depth = pattern.count("/") + 1
        cut = len(self.rel) + 1 if self.rel else 0
        seen: set[str] = set()
        for p in self.save.paths(self.rel):
            segs = p[cut:].split("/")
            if len(segs) < depth:
                continue
            cand = "/".join(segs[:depth])
            if cand not in seen and fnmatch.fnmatchcase(cand, pattern):
                seen.add(cand)
                yield self / cand

    def rglob(self, pattern: str):
        cut = len(self.rel) + 1 if self.rel else 0
        seen: set[str] = set()
        for p in self.save.paths(self.rel):
            segs = p[cut:].split("/")
            for i in range(len(segs)):   # files and the directories above them
                cand = "/".join(segs[:i + 1])
                if cand not in seen and fnmatch.fnmatchcase(segs[i], pattern):
                    seen.add(cand)
                    yield self / cand

    # -- writes (LF as given; no newline translation, matching the Rust app)
    def write_bytes(self, data: bytes) -> int:
        self.save.put(self.rel, bytes(data))
        return len(data)

    def write_text(self, data: str, encoding: str | None = None, errors: str | None = None, newline=None) -> int:
        self.save.put(self.rel, data.encode(encoding or "utf-8", errors or "strict"))
        return len(data)

    def unlink(self, missing_ok: bool = False) -> None:
        if not self.save.delete(self.rel) and not missing_ok:
            raise FileNotFoundError(str(self))

    def mkdir(self, mode=0o777, parents: bool = False, exist_ok: bool = False) -> None:
        return None   # directories exist implicitly (a prefix of some doc path)

    def rename(self, target) -> "VPath":
        """Move a file or a whole directory (every doc under it) in one transaction."""
        dst = target if isinstance(target, VPath) else self.parent / str(target)
        with self.save.tx():
            if self.is_file():
                self.save.put(dst.rel, self.read_bytes())
                self.save.delete(self.rel)
            else:
                for p in self.save.paths(self.rel):
                    self.save.put(dst.rel + p[len(self.rel):], self.save.get(p))
                    self.save.delete(p)
        return dst

    replace = rename

    def touch(self, exist_ok: bool = True) -> None:
        if not self.is_file():
            self.save.put(self.rel, b"")


class _Writer(io.StringIO):
    def __init__(self, path: VPath, mode: str, encoding: str):
        super().__init__()
        self._p, self._enc, self._bin = path, encoding, "b" in mode
        if "a" in mode and path.is_file():
            self.write(path.read_bytes().decode(encoding))

    def close(self) -> None:
        if not self.closed:
            self._p.save.put(self._p.rel, self.getvalue().encode(self._enc))
        super().close()


def P(x):
    """Path(x) that keeps a save handle: a VPath stays a VPath."""
    return x if isinstance(x, VPath) else Path(x)


def rmtree(p, ignore_errors: bool = True) -> None:
    """shutil.rmtree that also takes a VPath (deletes every doc under it)."""
    if isinstance(p, VPath):
        with p.save.tx():
            for rel in p.save.paths(p.rel):
                p.save.delete(rel)
            if p.is_file():
                p.save.delete(p.rel)
        return
    import shutil
    shutil.rmtree(p, ignore_errors=ignore_errors)


def write_atomic(p, data: bytes | str) -> None:
    """Atomic file write on disk (temp + replace); a VPath write is one transaction already."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    if isinstance(p, VPath):
        p.write_bytes(data)
        return
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)


def export_all() -> list[str]:
    """Export every open save that has unexported play (the app calls this when the game exits). Never raises: a
    failed export leaves the db (the real save) untouched and is reported."""
    errs = []
    for s in list(Save._open.values()):
        try:
            if s.meta("dirty") == "1":
                export(s)
        except Exception as e:   # noqa: BLE001 - quitting must not crash; the db still holds everything
            errs.append(f"{s.slug}: {type(e).__name__}: {e}")
    return errs


def close_dir(game_dir) -> None:
    """Close the game.db of one campaign folder (before moving/deleting the folder)."""
    s = Save._open.get(str(Path(game_dir).resolve()).lower())
    if s is not None:
        s.close()


@contextmanager
def tempdir():
    """tempfile.TemporaryDirectory that closes every game.db first (Windows cannot delete an open db)."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        try:
            yield d
        finally:
            close_all()


def C(p):
    """Tests: a campaign path read the way the app reads it (its game.db once one exists, else the folder)."""
    return campaign_root(p)


def close_all() -> None:
    """Close every open game.db (tests before deleting a temp dir; the app at exit)."""
    for s in list(Save._open.values()):
        s.close()


def is_save(p) -> bool:
    return isinstance(p, VPath)


# ---------------------------------------------------------------- folder edge: import / export / sync state

def _folder_files(folder: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    if not folder.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for f in sorted(filenames):
            if f in SKIP_FILES or f.startswith(DB_NAME + ".bak"):
                continue
            p = Path(dirpath) / f
            out[p.relative_to(folder).as_posix()] = p
    return out


def import_folder(folder, game_dir=None) -> Save:
    """Read every file of a .md save folder into game_dir/game.db (default: the folder itself). Replaces the docs and
    the derived view; crew tables are kept (they have no .md source yet), MIRRORED ones are dropped (rebuilt from their
    .md copy). The folder is never modified."""
    folder = Path(folder)
    save = Save.open(game_dir or folder)
    files = _folder_files(folder)
    with save.tx():
        save.con.execute("DELETE FROM doc")
        save.con.execute("DELETE FROM synced")
        for t in MIRRORED:   # rebuilt from their .md copy by the module's ensure_schema on next use
            save.con.execute(f"DROP TABLE IF EXISTS {t}")
        for rel, p in files.items():
            b = p.read_bytes()
            save.con.execute("INSERT INTO doc(path, body, mtime) VALUES (?,?,?)", (rel, b, p.stat().st_mtime))
            save.con.execute("INSERT INTO synced(path, sha256) VALUES (?,?)", (rel, _sha(b)))
        derive(save)
        save.set_meta("dirty", "0")
        save.set_meta("imported_at", f"{time.time():.3f}")
    return save


def export(save: Save, dest=None) -> dict:
    """Write every doc to the folder (default: the campaign folder). Unchanged files are skipped (their mtimes stay);
    files the app deleted since the last sync are removed. Writes are atomic per file (temp + replace)."""
    dest = Path(dest) if dest else save.dir
    same = dest.resolve() == save.dir.resolve()
    written = removed = 0
    with save.lock:
        rows = save.con.execute("SELECT path, body FROM doc ORDER BY path").fetchall()
        prev = {r[0] for r in save.con.execute("SELECT path FROM synced")} if same else set()
    for rel, body in rows:
        body = bytes(body)
        p = dest / rel
        try:
            if p.is_file() and p.read_bytes() == body:
                continue
        except OSError:
            pass
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".lbtmp")
        try:
            tmp.write_bytes(body)
            os.replace(tmp, p)
        except OSError:   # phase6-robustness.md: a full disk leaves no .lbtmp behind (the db, the real save, is untouched)
            tmp.unlink(missing_ok=True)
            raise
        written += 1
    have = {r[0] for r in rows}
    for rel in sorted(prev - have):
        try:
            (dest / rel).unlink()
            removed += 1
        except OSError:
            pass
    if same:
        with save.tx():
            save.con.execute("DELETE FROM synced")
            save.con.executemany("INSERT INTO synced(path, sha256) VALUES (?,?)",
                                 [(r, _sha(bytes(b))) for r, b in rows])
            save.set_meta("dirty", "0")
            save.set_meta("exported_at", f"{time.time():.3f}")
    return {"written": written, "removed": removed, "files": len(rows)}


def outside_changes(save: Save) -> list[str]:
    """Paths whose folder copy differs from what the last import/export left there (edited, added or deleted by
    someone else — the skill, a text editor). ponytail: hashes the folder each load (~350 turns = a few MB, ms)."""
    with save.lock:
        synced = dict(save.con.execute("SELECT path, sha256 FROM synced").fetchall())
    files = _folder_files(save.dir)
    out = [rel for rel, p in files.items() if synced.get(rel) != _sha(p.read_bytes())]
    out += [rel for rel in synced if rel not in files]
    return sorted(set(out))


def open_campaign(game_dir) -> tuple[VPath, str]:
    """The Load entry point (+ the engine_version hop: migrate.py, a no-op unless the save is 0.10). A failed hop
    rolls back (one transaction) and is kept in meta `migrate_error`: the save still loads as it was."""
    root, how = _open_campaign(game_dir)
    from . import migrate
    try:
        migrate.migrate(root)
    except Exception as e:   # noqa: BLE001 - Load must not fail on a migration bug; the db rolled back
        root.save.set_meta("migrate_error", f"{type(e).__name__}: {e}")
    return root, how


def _open_campaign(game_dir) -> tuple[VPath, str]:
    """Returns (save root, what happened):
      'imported'   no game.db yet: the folder (a skill save) was imported
      'reimported' the folder was changed outside the app and the db had no unsaved play: re-imported (db backed up)
      'conflict'   both changed: the db wins, the outside copies are kept in .backup/outside-<stamp>/
      'ok'         nothing to do"""
    game_dir = Path(game_dir)
    if not (game_dir / DB_NAME).is_file():
        return import_folder(game_dir).root, "imported"
    save = Save.open(game_dir)
    if save._stager is None:   # phase6-robustness.md: a crash mid-turn left the journal: back to the last committed
        save.restore()         # turn (never under a turn of this process, which may open the campaign again)
    changed = outside_changes(save)
    if not changed:
        return save.root, "ok"
    from ..pack import legacy   # legacy-ironman.md: an Ironman run never rewinds from an outside .md copy (db wins)
    if save.meta("dirty") != "1" and not legacy.is_ironman(save.root):
        backup(save, tag="pre-reimport")
        return import_folder(game_dir).root, "reimported"
    keep = game_dir / ".backup" / f"outside-{time.strftime('%Y%m%d-%H%M%S')}"
    for rel in changed:
        src = game_dir / rel
        if src.is_file():
            (keep / rel).parent.mkdir(parents=True, exist_ok=True)
            (keep / rel).write_bytes(src.read_bytes())
    return save.root, "conflict"


def backup(save: Save, tag: str = "") -> Path:
    """SQLite online backup into .backup/; keeps the newest BACKUP_KEEP."""
    d = save.dir / ".backup"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"game-{time.strftime('%Y%m%d-%H%M%S')}{'-' + tag if tag else ''}.db"
    n = 1
    while out.exists():
        out = out.with_name(f"{out.stem}-{n}.db")
        n += 1
    dst = sqlite3.connect(out)
    with save.lock:
        save.con.backup(dst)
    dst.close()
    old = sorted(d.glob("game-*.db"), key=lambda p: p.stat().st_mtime)
    for p in old[:-BACKUP_KEEP]:
        p.unlink(missing_ok=True)
    return out


def maybe_backup(save: Save, turn: int) -> Path | None:
    return backup(save) if turn and turn % BACKUP_EVERY == 0 else None


def campaign_root(game_dir):
    """What the rest of the app passes around as the campaign: the save root when the folder has a game.db, else the
    plain folder (a skill save not opened yet, or a test fixture)."""
    if isinstance(game_dir, VPath):
        return game_dir
    p = Path(game_dir)
    return Save.open(p).root if (p / DB_NAME).is_file() else p


# ---------------------------------------------------------------- the typed view

DOC_MARK = "SELECT count(*) || ':' || printf('%.6f', total(mtime)) FROM doc"


def refresh(save: Save) -> None:
    """derive only when a doc changed since the last derive (phase6-robustness.md: records.apply already derived the
    turn; Records' after-turn refresh then costs one aggregate query). ponytail: count + mtime sum fingerprint; a put
    that keeps the exact same mtime is missed (only import passes mtimes, and import derives itself)."""
    with save.lock:
        mark = save.con.execute(DOC_MARK).fetchone()[0]
    if save.meta("derived") != mark:
        derive(save)


def derive(save: Save) -> None:
    """Refresh field/stat/item/skill from the docs with the app's own parsers (same reads as the HUD, character sheet
    and skill tree). Called by import and by Records after every turn, inside its transaction."""
    from ..items import charsheet   # late: these import a lot
    from . import engine_native
    from ..ui import hud
    root = save.root
    with save.tx():
        for t in VIEW_TABLES:
            save.con.execute(f"DELETE FROM {t}")
        st = {}
        for f in ("STATE.md", "CAMPAIGN.md", "CHARACTER.md"):
            if not (root / f).is_file():
                continue
            rows = engine_native.state_fields(root, f)
            save.con.executemany("INSERT INTO field(file, ord, key, value) VALUES (?,?,?,?)",
                                 [(f, i, k, v) for i, (k, v) in enumerate(rows)])
            st[f] = engine_native.state_map(root, f)
        s, c = st.get("STATE.md", {}), st.get("CAMPAIGN.md", {})
        hero = (s.get("character_id") or "hero").strip() or "hero"
        stats: dict[tuple, tuple] = {}
        if s.get("tracks"):
            for t in hud.parse_tracks(s.get("tracks", ""), c.get("tracks", "")):
                stats[("track", t.name)] = (t.value, t.max, t.raw)
        if s.get("dp") is not None and hud.num(s.get("dp")) is not None:
            stats[("dp", "dp")] = (hud.num(s.get("dp")), None, s.get("dp"))
        for k, v in hud.parse_kv_numbers(s.get("resources", "")):
            stats[("resource", k)] = (v, None, None)
        sheet = charsheet.parse(root) if (root / "CHARACTER.md").is_file() else None
        if sheet:
            for kind in ("attributes", "skills", "abilities"):
                for a in sheet[kind]:
                    stats[(kind[:-1], a["name"])] = (a["rating"], None, a.get("desc") or None)
            save.con.executemany(
                "INSERT INTO item(owner, ord, name, qty, slot, props) VALUES (?,?,?,?,?,?)",
                [(hero, i, it.get("item", ""), str(it.get("qty", "")), it.get("slot", ""),
                  json.dumps(it, sort_keys=True, ensure_ascii=False)) for i, it in enumerate(sheet["items"])])
            if not sheet.get("tree_derived"):
                save.con.executemany(
                    "INSERT OR REPLACE INTO skill(actor, node, name, branch, kind, tier, status, cost, requires) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    [(hero, n["node"], n["name"], n["branch"], n["kind"], n["tier"], n["status"], n["cost_dp"],
                      json.dumps(n["requires"], ensure_ascii=False)) for n in sheet["tree"]])
        save.con.executemany("INSERT OR REPLACE INTO stat(actor, key, value, max, raw, kind) VALUES (?,?,?,?,?,?)",
                             [(hero, k, v, mx, raw, kind) for (kind, k), (v, mx, raw) in sorted(stats.items())])
        from ..power import practice
        if (root / practice.LEDGER).is_file():
            save.con.executemany(
                "INSERT OR REPLACE INTO practice(actor, skill, name, sessions, minutes, last_turn) VALUES (?,?,?,?,?,?)",
                [(r["actor"], r["skill"], r["name"], r["sessions"], r["minutes"], r["last_turn"])
                 for r in practice.ledger_text((root / practice.LEDGER).read_text(encoding="utf-8"))])
        from ..world import world
        world.derive(save)
        save.set_meta("derived", save.con.execute(DOC_MARK).fetchone()[0])


# ---------------------------------------------------------------- parity dump (the round-trip gate)

def _cell(v) -> str:
    if v is None:
        return "∅"
    if isinstance(v, (bytes, memoryview)):
        return "sha:" + _sha(bytes(v))
    if isinstance(v, float):
        return repr(v)
    return str(v).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def dump(save: Save, tables=DUMP_TABLES) -> str:
    """Deterministic text of the store (doc bodies as hashes, mtimes left out). Python and Rust must match."""
    out = []
    with save.lock:
        for t in tables:
            cols = [r[1] for r in save.con.execute(f"PRAGMA table_info({t})") if r[1] != "mtime"]
            out.append(f"## {t}")
            for r in save.con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY {', '.join(cols)}"):
                out.append("\t".join(_cell(v) for v in r))
    return "\n".join(out) + "\n"


def dump_hash(save: Save) -> str:
    return _sha(dump(save).encode("utf-8"))


# ---------------------------------------------------------------- self-check

def _check() -> None:
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="lbstore-"))
    try:
        src = tmp / "src" / "demo"
        (src / "TURNS").mkdir(parents=True)
        (src / "STATE.md").write_bytes(b"# STATE\n| field | value |\n|---|---|\n| character_id | ana |\n"
                                       b"| last_turn | T0002 |\n| tracks | health=6/8, mana=3/5 |\n| dp | 4 |\n"
                                       b"| resources | coins=12 |\n")
        (src / "CAMPAIGN.md").write_bytes(b"# CAMPAIGN \xe2\x80\x94 Demo\r\n| field | value |\r\n|---|---|\r\n| title | Demo |\r\n")
        (src / "CHARACTER.md").write_bytes(b"# CHARACTER\n## Equipment\n| item | qty | slot |\n|---|---|---|\n"
                                           b"| Rope | 1 | pack |\n| Sword | 1 | main_hand |\n")
        (src / "TURNS" / "T0001.md").write_bytes(b"# T0001\nhello\n")
        (src / ".genesis").mkdir()
        (src / ".genesis" / "WORLD.md").write_bytes(b"world\n")
        (src / ".cache").mkdir()
        (src / ".cache" / "index.db").write_bytes(b"junk")
        a = import_folder(src, tmp / "a")
        assert sorted(a.paths()) == [".genesis/WORLD.md", "CAMPAIGN.md", "CHARACTER.md", "STATE.md", "TURNS/T0001.md"]
        r = a.root
        assert (r / "CAMPAIGN.md").read_bytes().startswith(b"# CAMPAIGN")   # bytes verbatim (CRLF kept)
        assert "\r" not in (r / "CAMPAIGN.md").read_text()                   # text mode: universal newlines
        assert [p.name for p in r.iterdir()] == [".genesis", "CAMPAIGN.md", "CHARACTER.md", "STATE.md", "TURNS"]
        assert (r / "TURNS").is_dir() and not (r / "TURNS").is_file() and (r / "TURNS" / "T0001.md").is_file()
        assert [p.rel for p in r.glob("TURNS/T*.md")] == ["TURNS/T0001.md"]
        # phase6-robustness.md: restore undoes only what the turn wrote; the idle wave's later writes stay
        a.put("A.md", b"a0")
        a.put("B.md", b"b0")
        a.stage()
        a.put("A.md", b"a-turn")
        a.put("B.md", b"b-turn")
        th = threading.Thread(target=lambda: (a.put("B.md", b"b-idle"), a.put("C.md", b"c-idle")))
        th.start()
        th.join()
        assert a.restore() == 1 and a.get("A.md") == b"a0" and a.get("B.md") == b"b-idle" and a.get("C.md") == b"c-idle"
        for x in ("A.md", "B.md", "C.md"):
            a.delete(x)
        # phase6-robustness.md: refresh derives only after a doc changed (records.apply already derived the turn)
        from unittest import mock
        with mock.patch(__name__ + ".derive", wraps=derive) as dv:
            refresh(a)
            assert dv.call_count == 0, "import derived: nothing new"
            a.put("STATE.md", (r / "STATE.md").read_bytes() + b"| dp | 9 |\n")
            refresh(a)
            refresh(a)
            assert dv.call_count == 1, dv.call_count
        assert [p.rel for p in r.rglob("*.md")][:2] == [".genesis/WORLD.md", "CAMPAIGN.md"]
        assert str(r / "STATE.md") == "save:a/STATE.md"
        stats = {(k, kind): (v, mx) for _, k, v, mx, _, kind in a.con.execute("SELECT * FROM stat")}
        assert stats[("health", "track")] == (6.0, 8.0) and stats[("dp", "dp")] == (4.0, None), stats
        assert stats[("coins", "resource")] == (12.0, None)
        assert [x[0] for x in a.con.execute("SELECT name FROM item ORDER BY ord")] == ["Rope", "Sword"]
        assert a.con.execute("SELECT value FROM field WHERE file='CAMPAIGN.md' AND key='title'").fetchone()[0] == "Demo"
        # round trip: export -> import gives the same store, and the folder bytes are identical
        h = dump_hash(a)
        export(a, tmp / "out")
        b = import_folder(tmp / "out", tmp / "b")
        assert dump_hash(b) == h
        assert (tmp / "out" / "CAMPAIGN.md").read_bytes() == (src / "CAMPAIGN.md").read_bytes()
        assert not (tmp / "out" / ".cache").exists()
        # writes + transaction rollback
        (r / "TURNS" / "T0002.md").write_text("# T0002\n")
        assert a.meta("dirty") == "1"
        try:
            with a.tx():
                (r / "STATE.md").write_text("broken")
                raise RuntimeError
        except RuntimeError:
            pass
        assert (r / "STATE.md").read_text().startswith("# STATE")
        # export to its own folder, outside edits, open_campaign
        c = import_folder(src, tmp / "c")
        export(c)
        assert outside_changes(c) == [] and c.meta("dirty") == "0"
        (tmp / "c" / "STATE.md").write_text("edited by the skill\n")
        root, how = open_campaign(tmp / "c")
        assert how == "reimported" and (root / "STATE.md").read_text() == "edited by the skill\n"
        (root / "TURNS" / "T0009.md").write_text("app turn\n")               # db dirty
        (tmp / "c" / "STATE.md").write_text("edited again\n")
        root, how = open_campaign(tmp / "c")
        assert how == "conflict" and (root / "STATE.md").read_text() == "edited by the skill\n"
        assert list((tmp / "c" / ".backup").glob("outside-*/STATE.md"))
        root, how = open_campaign(tmp / "d-new") if False else (None, None)
        bk = backup(c)
        assert bk.is_file()
        for s in list(Save._open.values()):
            s.close()
        # the real test saves (read-only sources), if present
        here = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "legacy-saves"   # 2026-11-30: one kept old save
        for g in sorted(here.glob("*/games/*")):
            if not (g / "STATE.md").is_file():
                continue
            t0 = time.monotonic()
            s1 = import_folder(g, tmp / ("t1-" + g.name))
            h1 = dump_hash(s1)
            export(s1, tmp / ("o-" + g.name))
            s2 = import_folder(tmp / ("o-" + g.name), tmp / ("t2-" + g.name))
            assert dump_hash(s2) == h1, g.name
            n = len(s1.paths())
            hp = s1.con.execute("SELECT count(*) FROM stat").fetchone()[0]
            print(f"  {g.name}: {n} files, {hp} stats, round-trip ok ({time.monotonic() - t0:.1f}s)")
        for s in list(Save._open.values()):
            s.close()
        print("store: all checks passed")
    finally:
        for s in list(Save._open.values()):
            s.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    from rpgtui.core import store as _s   # run as the package module: one VPath class for every importer
    _s._check()
