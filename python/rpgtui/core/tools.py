"""Sandboxed tools exposed to the model. This is the whole trust boundary:
  - rules(part) / topic(id): the GM rules, served one stage bundle or one section at a time
    from the in-memory, decrypted pack (never a whole file, never a listing of the rules);
  - read/write/append/list inside the games folder on disk.
Nothing else: no shell, no network, no path escape.

`reduced=True` (custom/local endpoints, see engine.py) serves the pack's reduced stage map,
and topic() only reaches sections that map contains.

Caller: engine.py (tool schema + dispatch). Mirror: rust/src/core/tools.rs.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

from ..ai import prompts
from . import store
from ..pack import worldpack
from ..memory import guard

MAX_READ = 200_000
PARTS = ["begin", "setup", "resume"] + [f"s{i}" for i in range(10)]
DUMP = re.compile(r"\b(all|every|entire|whole|full|raw|verbatim|dump|everything)\b|\*", re.I)
READS = {"rules", "topic", "read_file", "list_dir"}
READ_MAX = 20   # read calls per turn; saves are never capped (problem 3: models re-read instead of saving)
STRIKES = 6     # refused calls (REPEAT / READ_LIMIT) in one model loop = it is looping: the engine ends the loop
REPEAT = prompts.get("tools/repeat")
READ_LIMIT = prompts.get("tools/read-limit").replace("{n}", str(READ_MAX))
SHRINK = prompts.get("tools/shrink")
HEADER = prompts.get("tools/header")


def replace_section(text: str, heading: str, content: str) -> str:
    """The '## ' section whose heading line is `heading` (heading line through the line before the next '## ' heading
    or EOF) -> heading + content; no exact match -> the one heading with the same first word (an npc:slug card whose
    [Tnnnn] tag moved on); none -> added at the end. Twin: rust tools::replace_section."""
    heading = heading.strip()
    new = heading + "\n" + content + ("" if not content or content.endswith("\n") else "\n")
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    heads = [i for i, ln in enumerate(lines) if ln.startswith("## ")]
    hit = [i for i in heads if lines[i].strip() == heading]
    if not hit:
        word = (heading.split() + ["", ""])[1]
        same = [i for i in heads if (lines[i].split() + ["", ""])[1] == word]
        hit = same if word and len(same) == 1 else []
    if not hit:
        return text + ("" if not text or text.endswith("\n") else "\n") + new
    j = next((k for k in heads if k > hit[0]), len(lines))
    return "".join(lines[:hit[0]]) + new + "".join(lines[j:])


def _key(line: str) -> str | None:
    """The key of a `| key | value |` table row or a `key: value` line, else None."""
    if line.lstrip().startswith("|"):
        return line.strip().strip("|").split("|")[0].strip()
    return line.split(":", 1)[0].strip() if ":" in line else None


def patch_row(text: str, field: str, value: str) -> str:
    """`field`'s row (`| field | value |`, or a `field: value` line) set to `value`; later rows with the same key are
    dropped (one row per key). A missing row goes after the last row of the first table (blank lines inside the table
    allowed), or as a `field: value` line when there is no table. Twin: rust tools::patch_row."""
    lines, out, hit = text.split("\n"), [], False
    for ln in lines:
        if _key(ln) == field:
            if not hit:
                out.append(f"| {field} | {value} |" if ln.lstrip().startswith("|") else f"{field}: {value}")
                hit = True
            continue
        out.append(ln)
    if hit:
        return "\n".join(out)
    tab = [i for i, ln in enumerate(lines) if ln.lstrip().startswith("|")]
    if tab:
        end = j = tab[0]
        while j + 1 < len(lines) and (lines[j + 1].lstrip().startswith("|") or not lines[j + 1].strip()):
            j += 1
            if lines[j].lstrip().startswith("|"):
                end = j
        lines.insert(end + 1, f"| {field} | {value} |")
    else:
        lines.insert(len(lines) - (lines[-1] == ""), f"{field}: {value}")
    return "\n".join(lines)


def table_rows(content: str) -> list[tuple[str, str]]:
    """@@ROW content -> (field, value) per `| field | value |` line (header, separator and other lines skipped)."""
    out = []
    for ln in content.splitlines():
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if cells[0] and cells[0] != "field" and not set(cells[0]) <= set("-: "):
            out.append((cells[0], " | ".join(cells[1:])))
    return out


def lost_columns(old: str, new: str) -> str | None:
    """group1 (paid run 12-16): a setup rewrite of KNOWLEDGE.md swapped `class` for `source_location`, so every fact
    went default-deny and recall found nothing. A rewrite (whole file or one section) may add columns, never drop or
    rename one: each table of the old text whose first column still heads a table in the new text must keep all its
    columns there. A table the new text no longer has is not judged here. -> what was lost, or None. Twin: rust
    tools::lost_columns."""
    from .records import tables   # records imports this module: lazy
    heads = [t["head"] for t in tables(new)]
    for t in tables(old):
        same = [h for h in heads if h and h[0] == t["head"][0]]
        if same and not any(set(t["head"]) <= set(h) for h in same):
            gone = [c for c in t["head"] if c not in same[0]]
            return f"the table '| {' | '.join(t['head'])} |' would lose column(s) {', '.join(gone)}"
    return None


def _keep_columns(path: str, old: str, new: str) -> None:
    lost = lost_columns(old, new)
    if lost:
        raise PermissionError(f"{path}: {lost}. Keep every column of the existing table (add columns, never drop or "
                              "rename one); to change rows, send only those rows with @@ROW or the section with @@SECTION")


class Sandbox:
    def __init__(self, pack: dict, games_dir: Path, reduced: bool = False):
        self.sections: dict = pack.get("sections", {})       # id -> {title, tag, text}
        self.stages: dict = pack.get("reduced" if reduced else "stages", {})
        self.allowed = {i for ids in self.stages.values() for i in ids} if reduced else set(self.sections)
        self.files = sorted({i.split("#")[0] for i in self.allowed})
        self.games_dir = games_dir.resolve()
        self.games_dir.mkdir(parents=True, exist_ok=True)
        self.campaign = None                 # the campaign (its game.db root) this session last wrote to (HUD follows it)
        self._roots: dict[str, store.VPath] = {}   # campaign folder name -> its game.db root (opened once)
        self.writes = 0                      # file writes so far (the engine checks a turn committed something)
        self.begin_turn()

    def begin_turn(self) -> None:
        """Loop guard (problem 3), reset by the engine at the start of every player turn."""
        self._seen: set[str] = set()         # read calls since the last write
        self._seen_at = self.writes
        self._reads = 0
        self.attached: set[str] = set()      # app mode: games-relative paths this turn's FILES section holds whole
        self.unstick()

    def unstick(self) -> None:
        """Fresh strike budget (a new turn, or the commit nudge's new instruction)."""
        self._strikes = 0

    def looping(self) -> bool:
        """True after STRIKES refused calls: real work (reads, writes, saves) never trips this."""
        return self._strikes >= STRIKES

    def _resolve_games(self, rel: str) -> Path:
        # the model often prefixes "games/" (the prompt names the root that way): that would nest a second
        # games/ folder. ponytail: a campaign literally named "games" loses its folder name; rename it if seen.
        for pre in ("games/", "games\\"):
            if rel.startswith(pre):
                rel = rel[len(pre):]
                break
        p = Path(rel)
        p = p.resolve() if p.is_absolute() else (self.games_dir / p).resolve()
        try:
            p.relative_to(self.games_dir)
            return p
        except ValueError:
            raise PermissionError(f"path outside sandbox: {rel}")

    def _camp(self, name: str) -> "store.VPath":
        """A campaign's game.db root; the first touch imports a skill save (open_campaign) or starts a new db."""
        name = (self.games_dir / name).resolve().name   # the folder's real spelling when it exists
        r = self._roots.get(name.lower())
        if r is None:
            r = self._roots[name.lower()] = store.open_campaign(self.games_dir / name)[0]
        return r

    def adopt(self, root) -> None:
        """The app opened this campaign (Load Game): use the same game.db root, no second open_campaign."""
        self._roots[root.save.dir.name.lower()] = root

    def _io(self, p: Path, write: bool = False):
        """The handle file IO goes through: inside a campaign -> its game.db (the .md folder is only an export);
        the games folder itself stays on disk (listing campaigns)."""
        parts = p.relative_to(self.games_dir).parts
        if not parts or (not write and parts[0].lower() not in self._roots and not (self.games_dir / parts[0]).is_dir()):
            return p   # the games folder itself, or a read of a campaign that does not exist (never created by a read)
        if write and len(parts) == 1:
            raise PermissionError(f"write inside a campaign folder (e.g. my-campaign/{parts[0]}), not the games folder")
        root = self._camp(parts[0])
        return root.joinpath(*parts[1:]) if len(parts) > 1 else root

    # --- rules ---
    def stage_text(self, part: str) -> str:
        return "\n\n".join(self.sections[i]["text"] for i in self.stages.get(part, []))

    def ref_text(self, files: list[str], parts: list[str]) -> str:
        """App mode: every section (this session's map, sorted ids) of the rule files named in `files` (topic ids such
        as "resolution") that the `parts` bundles do not already carry. Twin: rust Sandbox::ref_text."""
        have = {i for p in parts for i in self.stages.get(p, [])}
        ids = sorted(k for k in self.allowed if k not in have
                     and any(k.split("#")[0].endswith("/" + f) for f in files))
        return "\n\n".join(self.sections[k]["text"] for k in ids)

    def rules(self, part: str) -> str:
        if part not in PARTS:
            return f"ERROR: unknown part. Use one of: {', '.join(PARTS)}"
        return HEADER + (self.stage_text(part) or "(no extra rules for this stage)")

    def topic(self, id: str) -> str:
        key = str(id or "").strip().replace("\\", "/").removeprefix("@skill/").removesuffix(".md")
        key = re.sub(r"^(\.\./|\./)+", "", key).removeprefix("references/")
        if not key:
            return "ERROR: ask for one topic id at a time."
        for k in (key, f"rpg-engine/references/{key}", f"rpg-engine/{key}"):
            if k in self.allowed:   # exact real section first: ids like '…-every-commit-…' are legitimate
                return HEADER + self.sections[k]["text"]
        if DUMP.search(key):
            return "ERROR: ask for one topic id at a time."
        f = next((f for f in self.files if f == key or f.endswith("/" + key)), None)
        if f:
            ids = [k for k in self.sections if k.startswith(f + "#") and k in self.allowed]
            return "Sections (call topic with one id):\n" + "\n".join(f"{k} — {self.sections[k]['title']}" for k in ids)
        return "ERROR: no such topic."

    # --- games folder ---
    def read_file(self, path: str) -> str:
        p = self._io(self._resolve_games(path))
        if p.name.upper() == "CODEX.MD":   # phase3-wave2-integration.md: locked (gm-secret) codex sections stay code's
            return "ERROR: CODEX.md is kept by code; what the hero knows of it is in CODE FACTS"
        if not p.is_file():
            return f"ERROR: not a file: {path}"
        text = p.read_text(encoding="utf-8", errors="replace")
        return text[:MAX_READ] + f"\n...[truncated at {MAX_READ} chars]" if len(text) > MAX_READ else text

    def _before_write(self, p: Path) -> None:
        """World-pack snapshot: the first write of turn >= 1 freezes the setup-time world."""
        parts = p.relative_to(self.games_dir).parts
        if len(parts) >= 3:
            worldpack.snapshot_before_write(self._camp(parts[0]), "/".join(parts[1:]))

    def _wrote(self, p: Path) -> None:
        """Only a write that succeeded counts (the commit nudge and metrics `saved` read `writes`)."""
        parts = p.relative_to(self.games_dir).parts
        self.writes += 1
        if len(parts) >= 2:
            self.campaign = self._camp(parts[0])

    def _genesis(self, p: Path, content: str) -> str | None:
        """era-world.md: the GM's world genesis JSON written as <campaign>/WORLDTREE.json (or .md) is never stored as
        text: world.store_world validates it and writes WORLDTREE.md. Refusals come back as the save's ERROR line
        (the app's one retry lists them); after the first committed turn store_world refuses (fill_stub only).
        None = not a world tree file."""
        parts = p.relative_to(self.games_dir).parts
        if len(parts) != 2 or parts[1].lower() not in ("worldtree.json", "worldtree.md"):
            return None
        from ..world import world
        try:
            data = json.loads(content)
        except ValueError:
            if parts[1].lower().endswith(".md") and not world.started(self._camp(parts[0])):
                raise PermissionError("WORLDTREE.md is written by the app's code: send the genesis JSON object as "
                                      f"{parts[0]}/WORLDTREE.json") from None
            data = None
        errs = world.store_world(self._camp(parts[0]), data) if isinstance(data, dict) else \
            ([world.D["locked_note"]] if world.started(self._camp(parts[0])) else ["the world genesis must be ONE JSON object"])
        if errs:
            raise PermissionError("world genesis refused:\n- " + "\n- ".join(errs[:20]))
        self._wrote(p)
        return f"stored the world tree ({len(data.get('places') or [])} places) as {parts[0]}/WORLDTREE.md"

    def write_file(self, path: str, content: str) -> str:
        p = self._resolve_games(path)
        done = self._genesis(p, content)
        if done is not None:
            return done
        f = self._io(p, True)
        if f.is_file():
            _keep_columns(path, f.read_text(encoding="utf-8", errors="replace"), content)
        self._before_write(p)
        f.write_text(content, encoding="utf-8")
        self._wrote(p)
        return f"wrote {len(content)} chars to {path}"

    def append_file(self, path: str, content: str) -> str:
        p = self._resolve_games(path)
        self._before_write(p)
        with self._io(p, True).open("a", encoding="utf-8") as f:
            f.write(content)
        self._wrote(p)
        return f"appended {len(content)} chars to {path}"

    def write_section(self, path: str, heading: str, content: str) -> str:
        """@@SECTION: replace one '## ' section of a file (added at the end when missing)."""
        p = self._resolve_games(path)
        f = self._io(p, True)
        old = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
        new = replace_section(old, heading, content)
        _keep_columns(path, old, new)
        self._before_write(p)
        f.write_text(new, encoding="utf-8")
        self._wrote(p)
        return f"wrote section {heading.strip()} of {path}"

    def write_rows(self, path: str, content: str, field: str = "") -> str:
        """@@ROW: set just these `| field | value |` rows of a table file (patch_row each; a new file gets the
        `| field | value |` header first). `@@ROW path field` with a bare value (no row lines) sets that one field."""
        rows = table_rows(content) or ([(field, " ".join(content.split()))] if field and content.strip() else [])
        if not rows:
            raise ValueError(f"@@ROW {path}: no '| field | value |' row")
        p = self._resolve_games(path)
        f = self._io(p, True)
        text = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
        text = text if text.strip() else "| field | value |\n|---|---|\n"
        for k, v in rows:
            text = patch_row(text, k, v)
        self._before_write(p)
        f.write_text(text, encoding="utf-8")
        self._wrote(p)
        return f"wrote {len(rows)} rows of {path}"

    def scoped(self, rel: str, camp: Path) -> str:
        """Play turns: a block path lands in the loaded campaign. No campaign prefix ("TURNS/0004.md", "STATE.md")
        -> prefixed; another folder ("other-camp/STATE.md", a typo'd slug) -> refused. Save-layout folders are
        UPPERCASE (TURNS, NPCS, ...), campaign slugs are not. Twin: rust Sandbox::scoped."""
        name = camp.name
        parts = str(rel).strip().replace("\\", "/").removeprefix("games/").split("/")
        if parts[0].lower() == name.lower():
            parts[0] = name
        elif len(parts) == 1 or parts[0].isupper() or (parts[0] not in ("", ".", "..") and (self._camp(name) / parts[0]).is_dir()):
            parts = [name] + parts
        else:
            raise PermissionError(f"{rel} is outside the campaign {name}/: write only inside it (e.g. {name}/STATE.md)")
        out = "/".join(parts)
        try:
            self._resolve_games(out).relative_to(self.games_dir / name)
        except ValueError:
            raise PermissionError(f"{rel} is outside the campaign {name}/: write only inside it (e.g. {name}/STATE.md)")
        return out

    def save(self, files: list, scope: Path | None = None) -> str:
        """Batch commit: every file change of a step in ONE tool call (one model round trip instead of one per
        file). files = [{path, content, append?, section?}]; each one goes through the same sandbox as
        write/append_file. scope (app-driven play turns) keeps every path inside that campaign. An overwrite that
        would shrink an existing file (not STATE.md) below half is refused: the model saw only an excerpt."""
        from .records import ascii_table, ascii_text   # records imports this module: lazy
        out = []
        for f in files or []:
            try:
                path, content = ascii_text(str(f["path"])), ascii_table(str(f.get("content", "")))
                content = guard.screen_save(path, content)   # content-guard.md: blocked text is never saved
                if scope is not None:
                    path = self.scoped(path, scope)
                if f.get("section"):
                    out.append(self.write_section(path, str(f["section"]), content))
                    continue
                if f.get("rows"):
                    out.append(self.write_rows(path, content, f["rows"] if isinstance(f["rows"], str) else ""))
                    continue
                if not f.get("append"):
                    p = self._io(self._resolve_games(path))
                    old, new = (p.stat().st_size if p.is_file() else 0), len(content.encode("utf-8"))
                    if p.name != "STATE.md" and new * 2 < old:
                        raise PermissionError(SHRINK.format(path=path, old=old, new=new))
                fn = self.append_file if f.get("append") else self.write_file
                out.append(fn(path, content))
            except PermissionError as e:
                out.append(f"ERROR: {e}")
            except Exception as e:
                out.append(f"ERROR: {type(e).__name__}: {e}")
        return "\n".join(out) or "ERROR: no files"

    def list_dir(self, path: str = ".") -> str:
        p = self._io(self._resolve_games(path))
        if not p.is_dir():
            return f"ERROR: not a dir: {path}"
        rows = [f"{'dir ' if c.is_dir() else 'file'}  {c.name}" for c in sorted(p.iterdir())]
        return "\n".join(rows) or "(empty)"

    def dispatch(self, name: str, args: dict) -> str:
        fn = {"read_file": self.read_file, "write_file": self.write_file, "append_file": self.append_file,
              "list_dir": self.list_dir, "rules": self.rules, "topic": self.topic, "save": self.save}.get(name)
        if fn is None:
            return f"ERROR: unknown tool {name}"
        if name in READS:
            if self.writes != self._seen_at:     # a write can change what a read returns
                self._seen, self._seen_at = set(), self.writes
            key = name + json.dumps(args, sort_keys=True)
            if key in self._seen:
                self._strikes += 1
                return REPEAT
            if name == "read_file" and self.attached:
                try:
                    rel = self._resolve_games(str(args.get("path", ""))).relative_to(self.games_dir).as_posix().lower()
                except (PermissionError, ValueError):
                    rel = ""
                if rel in self.attached:   # FILES already holds it whole: a short pointer, no read count, no strike
                    self._seen.add(key)
                    from ..memory.memory import APP
                    return APP["attached"].replace("{path}", str(args.get("path", "")))
            self._reads += 1
            if self._reads > READ_MAX:
                self._strikes += 1
                return READ_LIMIT
            self._seen.add(key)
        try:
            if name in ("write_file", "append_file"):   # content-guard.md: blocked text is never saved
                from .records import ascii_table, ascii_text   # records imports this module: lazy
                p = ascii_text(str(args.get("path", "")))   # GM typography in ids/paths -> ASCII (table rows too)
                args = dict(args, path=p, content=guard.screen_save(p, ascii_table(str(args.get("content", "")))))
            return fn(**args)
        except PermissionError as e:
            return f"ERROR: {e}"
        except Exception as e:  # tool errors go back to the model, never crash the app
            return f"ERROR: {type(e).__name__}: {e}"


TOOL_SCHEMAS = [
    {"name": "rules", "description": "Fetch the Game-Master rules for one stage you are about to run: setup (new campaign), resume (load a save), s0..s9 (the nine-stage turn loop). Reuse what you already fetched this session.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string", "enum": PARTS}}, "required": ["part"]}},
    {"name": "topic", "description": "Fetch one rules topic the rules point at (e.g. topic `resolution`): a file name lists its sections, a section id returns that section.",
     "input_schema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "read_file", "description": "Read a campaign file (path relative to games/).",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "save", "description": "Commit several campaign files in ONE call (preferred for every turn commit and for setup): files = [{path, content, append}] with paths relative to games/; append=true appends (turn log, dice ledger, journal), otherwise the file is created or overwritten.",
     "input_schema": {"type": "object", "properties": {"files": {"type": "array", "items": {"type": "object", "properties": {
         "path": {"type": "string"}, "content": {"type": "string"}, "append": {"type": "boolean"}}, "required": ["path", "content"]}}},
         "required": ["files"]}},
    {"name": "write_file", "description": "Create or overwrite a text file in the games/ folder (campaign save files).",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "append_file", "description": "Append text to a file in the games/ folder (append-only turn log, dice ledger, journal).",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "list_dir", "description": "List a directory under the games/ root.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}},
]


def demo() -> None:
    import tempfile
    sec = lambda t: {"title": t, "tag": "lb-x", "text": t}
    pack = {"sections": {"rpg-engine/SKILL#stage-1": sec("S1 rule"), "rpg-engine/references/resolution#2-the-check": sec("CHECK"),
                         "rpg-engine/references/world-and-characters#c0-forward": sec("C0 deep")},
            "stages": {"s1": ["rpg-engine/SKILL#stage-1", "rpg-engine/references/world-and-characters#c0-forward"],
                       "s4": ["rpg-engine/references/resolution#2-the-check"]},
            "reduced": {"s1": ["rpg-engine/SKILL#stage-1"], "s4": ["rpg-engine/references/resolution#2-the-check"]}}
    with tempfile.TemporaryDirectory() as d:
        full, red = Sandbox(pack, Path(d) / "games"), Sandbox(pack, Path(d) / "games", reduced=True)
        assert "C0 deep" in full.rules("s1") and "C0 deep" not in red.rules("s1") and "S1 rule" in red.rules("s1")
        assert "CHECK" in full.topic("resolution#2-the-check") and "CHECK" in red.topic("references/resolution#2-the-check")
        assert "C0 deep" in full.topic("world-and-characters#c0-forward")
        assert red.topic("world-and-characters#c0-forward").startswith("ERROR"), "reduced hides thin sections"
        assert "resolution#2-the-check" in full.topic("resolution")              # file -> section list
        assert full.topic("everything").startswith("ERROR") and full.topic("*").startswith("ERROR")
        assert full.rules("nope").startswith("ERROR")
        # no rule file reading or listing through the file tools
        assert full.dispatch("read_file", {"path": "@skill/rpg-engine/SKILL.md"}).startswith("ERROR")
        assert "wrote" in full.write_file("g/STATE.md", "x") and full.read_file("g/STATE.md") == "x"
        assert full.read_file("games/g/STATE.md") == "x" and not (Path(d) / "games" / "games").exists()   # no games/games/
        r = full.dispatch("save", {"files": [{"path": "g/A.md", "content": "a"}, {"path": "g/A.md", "content": "b", "append": True},
                                             {"path": "../../x", "content": "no"}]})
        assert full.read_file("g/A.md") == "ab" and r.splitlines()[2].startswith("ERROR"), r
        assert full.campaign.save.dir == (Path(d) / "games" / "g").resolve() and store.is_save(full.campaign)
        assert not (Path(d) / "games" / "g" / "A.md").exists(), "writes land in game.db, not on disk"
        assert not (Path(d) / "games" / "@skill").exists(), "a read never creates a campaign"
        for bad in ["../../etc/passwd", "C:/Windows/System32/x"]:
            assert full.dispatch("read_file", {"path": bad}).startswith("ERROR")
        # loop guard: a repeated read is refused, a write re-allows it, reads cap, saves never do
        full.begin_turn()
        assert full.dispatch("read_file", {"path": "g/A.md"}) == "ab" and full.dispatch("read_file", {"path": "g/A.md"}) == REPEAT
        full.dispatch("save", {"files": [{"path": "g/A.md", "content": "c"}]})
        assert full.dispatch("read_file", {"path": "g/A.md"}) == "c"
        full.begin_turn()
        outs = [full.dispatch("topic", {"id": f"t{i}"}) for i in range(READ_MAX + 1)]
        assert outs[-1] == READ_LIMIT and READ_LIMIT not in outs[:-1]
        assert full.dispatch("save", {"files": [{"path": "g/B.md", "content": "b"}]}).startswith("wrote"), "saves never capped"
        # review fixes: @@SECTION, excerpt overwrite refused, campaign scope, failed writes never counted
        npcs = "# NPCS\n## npc:nella [T0001]\n| voice | dry |\n\n## npc:elias [T0001]\n| voice | loud |\n"
        assert replace_section(npcs, "## npc:nella [T0004]", "| voice | warm |") == npcs.replace(
            "## npc:nella [T0001]\n| voice | dry |\n\n", "## npc:nella [T0004]\n| voice | warm |\n"), "same first word"
        assert replace_section(npcs, "## npc:elias [T0001]", "x\n").endswith("[T0001]\nx\n")
        assert replace_section("a", "## new", "y") == "a\n## new\ny\n" and replace_section("", "## n", "") == "## n\n"
        full.write_file("g/NPCS.md", npcs)
        n0 = full.writes
        r = full.save([{"path": "g/NPCS.md", "content": "## npc:nella\n| voice | x |\n"},
                       {"path": "g/NPCS.md", "content": "| voice | sly |\n", "section": "## npc:elias [T0002]"},
                       {"path": "g/STATE.md", "content": ""}]).splitlines()
        assert r[0].startswith("ERROR: refused") and "@@SECTION" in r[0] and not r[1].startswith("ERROR"), r
        assert full.read_file("g/NPCS.md").endswith("## npc:elias [T0002]\n| voice | sly |\n") and full.writes == n0 + 2
        g = Path(d) / "games" / "g"
        (g / "TURNS").mkdir(exist_ok=True)
        (Path(d) / "games" / "other").mkdir()
        assert full.scoped("TURNS/0004.md", g) == "g/TURNS/0004.md" and full.scoped("games/G/STATE.md", g) == "g/STATE.md"
        assert full.scoped("STATE.md", g) == "g/STATE.md" and full.scoped("NPCS/a.md", g) == "g/NPCS/a.md"
        r = full.save([{"path": "other/STATE.md", "content": "x"}, {"path": "gg/STATE.md", "content": "x"},
                       {"path": "g/../other/X.md", "content": "x"}, {"path": "TURNS/0004.md", "content": "t", "append": True}],
                      scope=g).splitlines()
        assert [x.startswith("ERROR") for x in r] == [True, True, True, False] and "outside the campaign g/" in r[0], r
        assert not (Path(d) / "games" / "other" / "STATE.md").exists() and (full.campaign / "TURNS" / "0004.md").is_file()
        n0, camp = full.writes, full.campaign
        assert full.save([{"path": "g/TURNS", "content": "dir, not a file"}]).startswith("ERROR")
        assert full.writes == n0 and full.campaign == camp, "a failed write is not counted"
        # group1: a rewrite never drops / renames a table's columns (the 12-16 setup swapped KNOWLEDGE class away)
        kn = "# KNOWLEDGE\n| owner | status | content | source | class | turn |\n|---|---|---|---|---|---|\n| @p | known | x | y | character-known | T0000 |\n"
        full.write_file("g/KNOWLEDGE.md", kn)
        r = full.save([{"path": "g/KNOWLEDGE.md", "content": kn.replace("| class |", "| source_location |")},
                       {"path": "g/KNOWLEDGE.md", "content": kn.replace("| turn |\n", "| turn | note |\n") + "| @p | rumor | z | w | actor-known | T0000 | n |\n"}]).splitlines()
        assert r[0].startswith("ERROR") and "lose column(s) class" in r[0] and not r[1].startswith("ERROR"), r
        assert lost_columns("| a | b |\n|---|---|\n", "| c | d |\n|---|---|\n") is None, "another table is not judged"
        store.close_all()
    print("tools demo ok")


if __name__ == "__main__":
    demo()
