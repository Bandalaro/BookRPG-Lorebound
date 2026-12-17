"""The move bar as the TUI routes it: rpgtui app.RPGApp.on_input_submitted and its helpers (_wave3, _code_cmd,
_home_ask / _home_done, _run_ooc, action_journal, action_why + _ghost_why + _p5_why, _look_screen / _shop_cmd,
_game_view, _death, /audit /calibrate /credits /fame /retire /help /status). Same commands, same checks in the same
order, the same core calls and the same text. The TUI's outputs map onto the window:
  _add_gm(md)          -> gm(): a GM entry in the story pane (story.render, as a GM turn)
  _run_turn(text)      -> turn(): the window's turn worker (busy, the bar disabled, its "done")
  push_screen(screen)  -> screen(): the TUI's own screen hosted in the centre pane (tuiview + tuihost)
  notify(text)         -> win.status(text)
  @work threads        -> work(): a thread that posts its result to win.q as ("cmd", (what, data)) -> on_msg()
Every move ends with ONE "done" on win.q: a turn's own, or route's when nothing runs on (so the bar and a script see
a command end the way a turn ends). Never touches wx off the UI thread.
Twin: gui/rust/src/commands.rs (to write; mirrors rust/src/main.rs submit the same way)."""
import threading
from pathlib import Path

from rich.text import Text

from rpgtui.ai import suggest
from rpgtui.art import assetlib, lookui, lpc_look
from rpgtui.core import engine as eng
from rpgtui.core import engine_native, saves, store, tokens
from rpgtui.core.engine import CODE_CMDS, GAME_ASKS, HOME_ASKS, PREPARING, READ_ONLY, code_command
from rpgtui.games import diceledger
from rpgtui.memory import ftsindex, knows
from rpgtui.memory import guard as cguard
from rpgtui.pack import export, worldpack
from rpgtui.ui import hud, views, whyview

from . import story, tuiview

NO_GAME = "*(No active campaign under `games/`.)*"
OOC = ("/validate", "/doctor", "/search", "/recall", "/graph", "/export", "/pack", "/verify", "/knows")
JOURNAL = ("/quests", "/board", "/party", "/calendar", "/codex", "/roads", "/ripples", "/standing", "/learning")


# ------------------------------------------------------------------ the routing (on_input_submitted, after _add_you)
def route(win, text: str) -> None:
    """A move from the bar (app.submit drew the "› move" line and set busy): the TUI's checks in its order."""
    if not _route(win, text):
        free(win)


def _route(win, text: str) -> bool:
    """True = a turn or a worker runs on and posts the move's "done" itself."""
    cmd = text.split()[0].lower()
    if cmd == "/credits":
        return credits(win)
    arg = text[len(text.split()[0]):].strip()
    if cmd == "/why":
        if arg and not (arg.isascii() and arg.lstrip("Tt").isdigit()):
            return gm(win, "**/why**\n\n```\nUsage: /why [turn]  (e.g. /why 42)\n```")
        n = int(arg.lstrip("Tt")) if arg else None
        ghost_why(win)    # ghost-hero.md: the hero's acts that turned a ghost off its old path
        p5_why(win, n)    # Phase 5: ripple chains + skill precedents
        return why(win, n)
    if cmd == "/audit":
        return audit(win)
    if cmd == "/calibrate":   # low-end-phase-CDE.md §C: the bar stays off while the local model is measured
        gm(win, "*(calibrating the local model through Ollama, about 20 s...)*")
        return work(win, _calibrate)
    if cmd in ("/look", "/shop") or (cmd == "/buy" and not arg):   # the look setting / the MERCHANT screen
        return look_screen(win, cmd, arg if cmd == "/shop" else None)
    if cmd in OOC:   # read-only dev surface: never routed to the model (CODE-01)
        return run_ooc(win, cmd, arg)
    if cmd in JOURNAL or (cmd == "/home" and not arg):   # the journal views (no model call)
        return journal(win, cmd[1:])
    if wave3(win, cmd, arg, text):   # games, Hall of Fame, /retire, sealed runs
        return False
    if cmd in CODE_CMDS:   # code first (time, needs, practice, coins), then a turn narrates the note
        return code_cmd(win, cmd, arg, text)
    if cmd in HOME_ASKS or cmd in GAME_ASKS:   # the AI invents the home / staff / animal / table first, code prices it
        game = current(win)
        if game is None or not (game / "STATE.md").is_file():
            return gm(win, NO_GAME)
        win.status(PREPARING)
        return work(win, _ask, game, cmd, arg, text)
    if cmd == "/help":   # the app's own commands first, then the GM's own /help answer
        gm(win, "```\n" + "\n".join(hud.HELP) + "\n```")
    if cmd == "/status":   # the token meter first, then the GM's own /status answer
        game = current(win)
        if game is not None:
            gm(win, "```\n" + "\n".join(tokens.status_lines(game.name)) + "\n```")
    lines = tuiview.combine(win.app_lines)   # the GM hears the equip / buy lines first (not shown in the story)
    win.app_lines = []
    return turn(win, f"{lines}\n{text}" if lines else text)


def on_msg(win, what: str, data) -> None:
    """A worker's or a hosted screen's result, on the UI thread (app.on_poll kind "cmd")."""
    if what == "gm":
        gm(win, data)
    elif what == "turn":   # the shop's /buy /haggle /sell (rpgtui app._shop_cmd: take_ffx, then the turn)
        win.take_ffx()
        win.run_turn(data)
    elif what == "home":
        home_done(win, *data)
    elif what == "calibrated":
        calibrated(win, data)


# ------------------------------------------------------------------ outputs
def gm(win, md: str) -> None:
    """_add_gm: a GM entry in the story pane. Under a streaming turn (the /export report) it goes in front of the
    turn's entry, which re-renders below it (the TUI mounts it after; either way nothing is lost)."""
    if win.gm_start < 0:
        win.story.add("gm", runs(md))
        return
    win.story.insert(win.gm_start, "gm", runs(md))   # its own bubble, above the streaming one
    win.gm_start += 1


def runs(md: str) -> list:
    """story.render, but a ``` block is shown as it is (a report, not prose: no marks, no dialogue colour, no blank
    fence lines), as the TUI's gmtext shows code."""
    out, part, code = [], [], False
    for line in md.split("\n") + ["```"]:
        if not line.strip().startswith("```"):
            part.append(line)
            continue
        if part:
            out += [("\n", "text", False, False, False)] if out else []
            out += [("\n".join(part), "text", False, False, False)] if code else story.render("\n".join(part))
        part, code = [], not code
    return out


def turn(win, text: str) -> bool:
    win.run_turn(text)
    return True


def free(win) -> None:
    """The move is over with no turn: the bar comes back through the same "done" a turn ends with."""
    win.q.put(("done", None))


def work(win, fn, *args) -> bool:
    """@work(thread=True): fn(win, *args) off the UI thread; it reports through win.q only."""
    threading.Thread(target=fn, args=(win, *args), daemon=True).start()
    return True


def screen(win, caption: str, make, on_close=None) -> None:
    """push_screen: the TUI screen make(app) in the centre pane; on_close(result) on the UI thread once dismissed."""
    game = current(win)
    win.tui.show(make, hud.world_for(game) if game is not None else None, on_close)
    win.aui.GetPane("tui").Caption(caption)
    win.set_view("tui")
    win.tui.pane.SetFocus()


def current(win):
    """_current_campaign: this session's campaign if it wrote one, else the open save, else the newest campaign."""
    if win.engine is not None and win.engine.sandbox.campaign is not None:
        return win.engine.sandbox.campaign
    if win.game_dir is not None:
        return win.game_dir
    found = saves.scan(win.cfg.games_dir)
    return store.open_campaign(found[0].path)[0] if found else None


def hero(win) -> str:
    return (win.vit_h or {}).get("hero", "")


# ------------------------------------------------------------------ views
def credits(win) -> None:
    """The Credits screen: BookRPG + the LPC artists of the characters on the band (lpc-art.md)."""
    from rpgtui.ui.screens import CreditsScreen
    v = win.scene
    figs = v["stage"].cast_figs(v["figs"]) if v else []
    specs = [f.spec for f in figs if hasattr(f, "spec")]
    screen(win, "Credits", lambda app: CreditsScreen(specs))


def journal(win, tab: str = "quests") -> None:
    """j / the journal commands: the JOURNAL view on `tab`."""
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return gm(win, NO_GAME)
    h = hero(win)
    screen(win, "Journal", lambda app: views.JournalScreen(game, tab, h))


def why(win, turn_no: int | None = None) -> None:
    """WHY view (recall-why-view.md): what the GM was given + what each NPC knew, per crew turn."""
    game = current(win)
    if game is None:
        return win.status("No campaign yet — the WHY view opens once the GM has saved the campaign.")
    h = hero(win)
    screen(win, "Why", lambda app: whyview.WhyScreen(game, turn_no, h))


def ghost_why(win) -> None:
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return
    from rpgtui.social import ghost
    ch = ghost.changes(game)
    if ch:
        names = {g["id"]: g["name"] for g in ghost.ghosts(game)}
        gm(win, "**/why — ghosts**\n\n" + "\n".join(
            f"- your act at {c['cause']} turned {names.get(c['ghost'], c['ghost'])} off their old path"
            + (f": {c['what']}" if c["what"] else " (a hidden path)") for c in ch))


def p5_why(win, turn_no: int | None) -> None:
    """/why [turn]: the ripples the hero knows of that started at that turn (none = the last 5) + the skill
    precedents stored that turn (none = the last 5) + the travel time code added that turn (none = the last turn)."""
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return
    from rpgtui.power import skillfx
    from rpgtui.world import explore, ripple
    key = f"T{turn_no:04d}" if turn_no is not None else None
    rs = [j["text"] for j in ripple.journal(game) if key in (None, j["cause"])][-5:]
    ps = [f"{c.get('skill', '')}: {c.get('situation', '')} -> {c.get('shape', '')}"
          for c in skillfx._tables(game)["prec"] if key in (None, c.get("turn"))][-5:]
    ts = explore.floor_lines(game, turn_no)   # the travel-time floor's clock rows (engine-fixes-2026-12-15.md)
    out = (["**/why — ripples**", ""] + [f"- {x}" for x in rs] if rs else []) + \
        (([""] if rs else []) + ["**/why — skill precedents**", ""] + [f"- {x}" for x in ps] if ps else []) + \
        (([""] if rs or ps else []) + ["**/why — travel time**", ""] + [f"- {x}" for x in ts] if ts else [])
    if out:
        gm(win, "\n".join(out))


def look_screen(win, cmd: str, mid: str | None = None) -> None:
    """/look: the LOOK screen; /shop [merchant] and a bare /buy: the MERCHANT screen."""
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return gm(win, NO_GAME)
    parts = lookui.hero_parts(game)
    if parts is None:
        return gm(win, "*(The LPC art is not installed: assets/lpc.)*")
    words, gear, rows, rating = parts
    if cmd == "/look":
        return screen(win, "Look", lambda app: lookui.LookScreen(game, words, gear, rows, rating=rating))
    from rpgtui.art import shopui
    from rpgtui.social import shop
    if not shop.merchants_here(game):
        return gm(win, "*(No merchant here. `/buy <ware> [qty]` buys from one; the shop opens where wares are sold.)*")
    dressed, m = lpc_look.dress(words, gear, rows, rating), shop.merchant_of(game, mid) if mid else None
    screen(win, "Merchant", lambda app: shopui.ShopScreen(game, dressed, gear, rows, rating, mid=m,
                                                          on_cmd=lambda t: shop_cmd(win, t)))


def shop_cmd(win, text: str) -> str:
    """The shop's /buy /haggle /sell (on the host thread): _code_cmd's path, the note or the error back to the screen.
    One turn at a time: busy is claimed here, before the turn is queued (the TUI would start a second turn)."""
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return "No active campaign."
    if win.busy:
        return "The GM is writing — trade when the turn ends."
    cmd, _, arg = text.partition(" ")
    try:
        res = code_command(game, cmd, arg.strip(), text)
    except (OSError, ValueError) as e:
        res = {"error": f"{type(e).__name__}: {e}"}
    if "error" in res:
        return res["error"]
    win.busy = True
    win.q.put(("cmd", ("turn", res["note"])))
    return res["note"]


# ------------------------------------------------------------------ code + read-only commands
def audit(win) -> None:
    """/audit (referee.md must-fix 4): the referee's catches + the 30 s gate + the hooks backlog."""
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return gm(win, NO_GAME)
    from rpgtui.memory import referee
    from rpgtui.power import skillfx
    miss = skillfx.missing_hooks(game)
    lines = (referee.audit_lines(game) or ["No referee catches yet."]) + [""] + \
        referee.speed_lines(slug=game.name) + ([""] + ["Missing hooks (dev backlog): " + ", ".join(miss)]
                                               if miss else [])
    gm(win, "**/audit**\n\n```\n" + "\n".join(lines) + "\n```")


def player_view(report: str) -> str:
    """/validate and /doctor for the player: every reason stays; a quoted row that is (or defaults to) a GM secret loses
    its text ("...: | npc:x | known | the secret" -> "...: (row hidden: GM secret)"); repeats fold into one "(xN)".
    Twin: rust commands::player_view."""
    out: list[list] = []
    for ln in report.split("\n"):
        k = ln.find(": |")
        if "gm-secret" in ln.lower() and k >= 0:
            ln = ln[:k] + ": (row hidden: GM secret)"
        if out and out[-1][0] == ln:
            out[-1][1] += 1
        else:
            out.append([ln, 1])
    return "\n".join(ln + (f"  (x{n})" if n > 1 else "") for ln, n in out)


def run_ooc(win, cmd: str, arg: str = "") -> None:
    game = current(win)
    if game is None:
        return gm(win, NO_GAME)
    if cmd == "/validate":
        report = player_view(engine_native.format_validate(engine_native.validate(game)))
    elif cmd == "/doctor":
        report = player_view(engine_native.format_preflight(engine_native.preflight(game)))
    elif cmd == "/verify":
        ok, _, msg = diceledger.verify(game, diceledger.seed_of(game))
        report = ("✓ " if ok else "✗ ") + msg
    elif cmd == "/knows":
        report = knows.command(game, arg)
    elif cmd == "/export":   # the NPC diaries are model calls: the book is written off the UI thread, the bar is free
        chapter(win, game)   # world-lineage.md: the run's chapter (LINEAGE.md) is current in every export
        gm(win, f"**/export — {game.name}**\n\n*(writing the story book and the NPC diaries…)*")
        work(win, _export, game)
        return
    elif cmd == "/pack":
        # code only, never a GM turn. An old campaign (no snapshot) is rebuilt from its T0000 facts and the facts play
        # rewrote are left out (worldpack.settle).
        if not (game / worldpack.GENESIS).exists():
            worldpack.rebuild(game)
        n = worldpack.settle(game)
        try:
            ch = chapter(win, game)
            report = (f"World pack written to {worldpack.pack(game)}\n{ch}"
                      + (f"This campaign predates world packs: its starting world was rebuilt from the facts "
                         f"stamped T0000; {n} facts play changed were left out.\n" if n else "") +
                      "Share that file; others load it with New Game -> From a world pack, or bring your hero "
                      "into their own world as a ghost: /ghost import <this file>. A pack from another branch "
                      "of this world meets this one with /lineage import <pack>.")
            if assetlib.entries(game):
                report += "\n" + worldpack.ASSET_RIGHTS
        except (OSError, ValueError) as e:
            report = f"pack failed: {e}"
    elif cmd == "/graph":
        if not arg:
            report = "Usage: /graph <entity-id>  (e.g. /graph npc:nella-saye)"
        else:
            ftsindex.ensure_index(game)
            report = ftsindex.format_neighbors(ftsindex.neighbors(game, arg.strip()))
    elif cmd == "/recall":
        if not arg:
            report = "Usage: /recall <query>"
        else:
            ftsindex.ensure_index(game)
            rc = ftsindex.recall(game, arg)
            from rpgtui.memory import summaries   # lineage-integration.md: "World so far" above the turn snippets
            world = summaries.world_lines(game, arg, rc["seeds"])
            report = "\n".join(world + ([""] if world else [])) + ftsindex.format_recall(rc)
    else:   # /search
        if not arg:
            report = "Usage: /search <query>"
        else:
            ftsindex.ensure_index(game)
            report = ftsindex.format_search(game, arg, ftsindex.search(game, arg))
    gm(win, f"**{cmd} — {game.name}**\n\n```\n{report}\n```")


def chapter(win, game) -> str:
    """world-lineage.md: this run's chapter into LINEAGE.md (alias = the player alias setting) -> a report line."""
    from rpgtui.world import lineage
    try:
        r = lineage.append_chapter(game, alias=win.cfg.player_alias)
    except Exception as e:   # noqa: BLE001 - the pack / book still go out without a chapter
        return f"(lineage chapter skipped: {e})\n"
    return "" if "error" in r else f"Lineage: chapter {r['run']} written ({r['changes']} world changes).\n"


def _export(win, game) -> None:
    """/export (worker): the story book + the NPC diaries; the AI polishes each diary when the provider is ready,
    else (or on any failure) the code-written diary goes in."""
    cfg = win.cfg
    line = cguard.rating_line(cguard.rating(game))   # content-guard.md: the rating line on the diary calls too
    ask = (lambda m: suggest._call(cfg, cguard.rated(m[0]["content"], line), m[1]["content"],
                                   knows.K["diary_max_tokens"])) if cfg.is_ready() else None
    try:
        rating = engine_native.campaign_rating(game) or "standard"
        extra = knows.book_html(knows.diaries(game, ask, rules_text=f"Content rating: {rating}"))
        report = f"Story book written to {export.export_story(game, extra)}"
    except (OSError, ValueError) as e:
        report = f"export failed: {e}"
    win.q.put(("cmd", ("gm", f"**/export — {game.name}**\n\n```\n{report}\n```")))


def code_cmd(win, cmd: str, arg: str, text: str) -> bool:
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return gm(win, NO_GAME)
    try:
        res = code_command(game, cmd, arg, text)
    except (OSError, ValueError) as e:
        res = {"error": f"{type(e).__name__}: {e}"}
    if "error" in res:
        return gm(win, f"**{cmd}**\n\n```\n{res['error']}\n```")
    win.take_ffx()   # /train may have ranked the class up
    return turn(win, res["note"])


def _ask(win, game, cmd: str, arg: str, text: str) -> None:
    """HOME_ASKS / GAME_ASKS (worker): engine.home_ask / game_ask -> home_done on the UI thread."""
    try:
        res = (win.engine.game_ask if cmd in GAME_ASKS else win.engine.home_ask)(game, cmd, arg, text)
    except Exception as e:   # noqa: BLE001 - shown, no turn
        res = {"error": f"{type(e).__name__}: {e}"}
    win.q.put(("cmd", ("home", (cmd, res))))


def home_done(win, cmd: str, res: dict) -> None:
    win.status("")
    if "error" in res:
        gm(win, f"**{cmd}**\n\n```\n{res['error']}\n```")
        return free(win)
    if res.get("card"):   # fishing / cooking / contest / race result card
        gm(win, f"**{cmd}**\n\n```\n{res['card']}\n```")
    win.take_ffx()
    if cmd in ("/ghost", "/lineage"):   # a friend's hero imported / a branch met / a letter: a card, no turn
        return free(win)
    if cmd in ("/play", "/move") and not res.get("done"):   # the game goes on: its view, no narrated turn yet
        free(win)
        return game_view(win, cmd, res.get("note", ""))
    win.run_turn(res["note"])


def _calibrate(win) -> None:
    from rpgtui.core import hw
    win.q.put(("cmd", ("calibrated", hw.run(win.cfg))))   # sets cfg.local_profile (auto); the engine re-reads it


def calibrated(win, msg: str) -> None:
    if win.engine is not None:
        win.engine.set_profile()
    gm(win, f"**/calibrate**\n\n```\n{msg}\n```")
    free(win)


# ------------------------------------------------------------------ wave 3 (phase3-wave3-integration.md)
def wave3(win, cmd: str, arg: str, text: str) -> bool:
    """Views (/table /boardgame /arena /race with no argument, /fame, /ghost, /lineage), /retire, and the read-only
    memorial of a sealed run. True = handled."""
    from rpgtui.pack import legacy
    if cmd == "/fame":
        screen(win, "Hall of Fame", lambda app: views.hall_screen(Path(win.cfg.games_dir)))
        return True
    game = current(win)
    if game is None or not (game / "STATE.md").is_file():
        return False
    sealed = legacy.writable(game)
    if sealed and cmd not in READ_ONLY:
        gm(win, f"*({sealed} Views, /export, /recall, /search and /fame still work.)*")
        return True
    if cmd in ("/table", "/boardgame") and not arg:
        game_view(win, "/play" if cmd == "/table" else "/move", "")
        return True
    if cmd == "/ghost" and not arg:   # ghost-hero.md: what the hero knows of each ghost
        from rpgtui.social import ghost
        screen(win, "Ghosts", lambda app: views.PanelScreen("GHOSTS", lambda _s: Text(ghost.view(game))))
        return True
    if cmd == "/lineage" and not arg:   # lineage-integration.md: the runs of this world + the what-if letters
        from rpgtui.world import lineage

        def body(_s):
            ws = lineage.whatifs(lineage.tables(game))
            return Text(lineage.view(game) + ("\n\nLetters (what became of a hero here):\n" + "\n".join(
                f"  /lineage letter {i}  —  {w['hero']} in {w['in_hero']}'s run" for i, w in enumerate(ws, 1))
                if ws else ""))
        screen(win, "Lineage", lambda app: views.PanelScreen("LINEAGE", body))
        return True
    if cmd in ("/arena", "/race") and not arg:
        screen(win, cmd[1:].title(), lambda app: views.PanelScreen(cmd[1:].upper(), lambda _s: views.arena_text(game)))
        return True
    if cmd == "/retire":
        if arg.strip().lower() != "yes":
            gm(win, "**/retire** ends this run for good: the hero leaves the story and enters the Hall of "
                    "Fame; the save becomes a read-only memorial. Type `/retire yes` to go on.")
            return True

        def done(yes: bool) -> None:
            if not yes:
                return
            r = legacy.retire(game, Path(win.cfg.games_dir))
            if "error" in r:
                gm(win, f"**/retire**\n\n```\n{r['error']}\n```")
            else:
                death(win, game)
        from rpgtui.ui.screens import BurnScreen
        screen(win, "Retire", lambda app: BurnScreen("this run (retire the hero)"), done)
        return True
    return False


def game_view(win, cmd: str, note: str) -> None:
    """The tavern table (cmd /play: number keys = legal actions, r read, c cheat; each step is code; a finished game
    closes the view and a turn narrates the notes) or the board (cmd /move; moves are typed as /move <move>)."""
    game = current(win)
    if game is None:
        return
    if cmd == "/move":
        from rpgtui.games import boardgames
        from rpgtui.power import ladder
        g = eng.board_get(game)
        hint = ""
        if g and ladder.info_tier(game, boardgames.D["skills"]["info"]) >= 2 and \
                boardgames.status(g)["turn"] == g["hero"]:   # skill-ladder.md: an Expert sees the best move
            hint = "your read of the board: " + boardgames.bot_move(g, 7, min(2, ladder.info_tier(game, "strategy")))
        say = note.removeprefix("[games] ")
        return screen(win, "Board", lambda app: views.PanelScreen(
            "BOARD", lambda _s: views.board_view(g, hint, say),
            (("/move <move>", "play"), ("/resign", "give up"), ("esc", "back"))))
    notes = [note.removeprefix("[games] ")] if note else []

    def key(sc, k):   # on the host thread (the screen's key)
        tv = eng.table_view(game)
        acts = tv.get("legal") or []
        a = acts[int(k) - 1] if k.isdigit() and 0 < int(k) <= len(acts) else {"r": "read", "c": "cheat"}.get(k)
        if not a or not tv:
            return False
        try:
            res = code_command(game, "/table", a)
        except (OSError, ValueError) as e:
            res = {"error": f"{type(e).__name__}: {e}"}
        notes.append(res.get("error") or res["note"].removeprefix("[games] "))
        if res.get("done"):
            sc.dismiss("[games] " + "\n".join(notes))
        return True

    def closed(result) -> None:
        win.take_ffx()
        if result:
            win.run_turn(result)
    screen(win, "Tavern Table", lambda app: views.PanelScreen(
        "TAVERN TABLE", lambda _s: views.table_text(eng.table_view(game), notes),
        (("1-9", "act"), ("r", "read"), ("c", "cheat"), ("esc", "leave")), key), closed)


def death(win, game) -> None:
    """legacy-ironman.md death / retire screen: code's facts at once, the epitaph ask off the UI thread (one retry, {}
    on failure: nothing is lost), then enshrine and show the legend. esc -> the title."""
    from rpgtui.pack import legacy
    rec, box = legacy.facts(game), {"leg": None}
    screen(win, "The End", lambda app: views.PanelScreen("THE END", lambda _s: views.death_text(rec, box["leg"]),
                                                         (("esc", "to the title"),)), lambda _r: win.show_title())
    work(win, _epitaph, game, rec, box, win.tui.host)


def _epitaph(win, game, rec: dict, box: dict, host) -> None:
    from rpgtui.pack import legacy
    from rpgtui.social import crew
    ai = {}
    try:
        for _ in range(2):
            text = eng._drain(win.engine._once([{"role": "system", "content": legacy.epitaph_prompt(rec)},
                                                {"role": "user", "content": "Reply with the JSON object only."}]))
            ai = next((v for v in crew._objects(text) if isinstance(v, dict)), None) or {}
            if ai:
                break
    except Exception:   # noqa: BLE001 - no provider: the code's plain legend
        ai = {}
    r = legacy.enshrine(game, Path(win.cfg.games_dir), ai, win.cfg.player_alias)
    box["leg"] = r.get("legend") or {}
    if host is not None:   # the legend into THE END panel (on its host thread; a closed host ignores it)
        host.later(lambda: host.app.screen.show() if isinstance(host.app.screen, views.PanelScreen) else None)


def demo() -> None:
    """Self-check (no campaign, no window): where each move ends, in the TUI's order; a report block kept verbatim."""
    import queue
    import tempfile
    from types import SimpleNamespace as NS
    pv = player_view("35 error(s)\nFAIL  KNOWLEDGE.md: row class '(blank)' not one of a/gm-secret (default-deny → gm-secret): "
                     "| npc:x | known | the secret\nFAIL  KNOWLEDGE.md: row class '(blank)' not one of a/gm-secret "
                     "(default-deny → gm-secret): | npc:y | known | other\nWARN  CHARACTER.md: odd | kind")
    assert pv == ("35 error(s)\nFAIL  KNOWLEDGE.md: row class '(blank)' not one of a/gm-secret (default-deny → gm-secret): "
                  "(row hidden: GM secret)  (x2)\nWARN  CHARACTER.md: odd | kind"), pv
    got = runs('**/x — g**\n\n```\nsaid "hi *there*\n```')
    assert "".join(r[0] for r in got) == '/x — g\n\nsaid "hi *there*' and got[-1][1] == "text", got
    log: list[str] = []
    win = NS(q=queue.Queue(), gm_start=-1, app_lines=[], engine=NS(sandbox=NS(campaign=None)), game_dir=None,
             cfg=NS(games_dir=tempfile.mkdtemp()), vit_h=None, scene=None, set_view=lambda v: None,
             story=NS(add=lambda who, r: log.append("gm")), run_turn=lambda t: log.append("turn:" + t),
             status=lambda t: log.append("status"), tui=NS(show=lambda *a: None, pane=NS(SetFocus=lambda: None)),
             aui=NS(GetPane=lambda n: NS(Caption=lambda c: log.append("screen:" + c))))
    equip = views.APP_PREFIX + "main-hand: none -> iron jian]"
    for text, want in (("I look around", ["turn:I look around"]), ("/help", ["gm", "turn:/help"]),
                       ("/status", ["turn:/status"]), ("/recall lotus", ["gm", "done"]), ("/why 4x", ["gm", "done"]),
                       ("/why", ["status", "done"]), ("/quests", ["gm", "done"]), ("/home", ["gm", "done"]),
                       ("/fame", ["screen:Hall of Fame", "done"]), ("/credits", ["screen:Credits", "done"]),
                       ("/buy", ["gm", "done"]), ("/buy rope", ["gm", "done"]), ("/rent a room", ["gm", "done"]),
                       ("/audit", ["gm", "done"]), ("I go", ["turn:" + equip + "\nI go"])):
        log.clear()
        win.app_lines = [equip] if text == "I go" else []
        route(win, text)
        while not win.q.empty():
            log.append(win.q.get()[0])
        assert log == want, (text, log)
    print("commands ok")


if __name__ == "__main__":
    demo()
