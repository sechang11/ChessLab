"""Profiles, the coach, and the critical-moment trainer.

Kept out of ``server.py`` because it is one subject with one rule running
through it: everything takes a player, nothing assumes which one. A profile is
a name and the accounts that belong to it, linking an account is typing a public
username, and from there the diagnosis, the plan and the positions all follow
from that person's games.

There is no password anywhere in here and no way to add one. Both sites publish
game histories openly, so there is nothing to log in to -- which also means
linking an account proves nothing about owning it. That is fine for a program
on your own machine and would not be for one on the open internet.
"""

from __future__ import annotations

import json
import secrets
import time
from typing import Callable

import chess
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from trainer import coach as coach_lib
from trainer import drills as drill_lib
from trainer import moments as moment_lib
from trainer.book import backfill_names, fetch_openings
from trainer.mine import game_id_for
from trainer.pipeline import read_all

from .games import legal_map, promotion_targets
from .importer import (
    ImportError_, account_games, fetch_lichess_game, iter_pgn, lichess_game_id, look_up,
)

FIRST_SYNC = 200              # games read when an account is first linked
MAX_PASTE = 12_000_000        # characters; a few thousand games
MAX_NAME = 40


class ProfileIn(BaseModel):
    name: str = ""
    minutes: int = coach_lib.DEFAULT_MINUTES


class AccountIn(BaseModel):
    source: str
    username: str


class CountedIn(BaseModel):
    counted: bool


class LeaveOutIn(BaseModel):
    latest: int               # how many of the newest games; 0 counts them all


class SyncIn(BaseModel):
    maxGames: int = FIRST_SYNC


class PasteIn(BaseModel):
    pgn: str


class AnswerIn(BaseModel):
    player: str | None = None
    id: str
    called: str               # something | nothing
    uci: str
    seconds: float | None = None


class PracticeIn(BaseModel):
    player: str
    kind: str                 # endgame | study | review
    ref: str
    passed: bool | None = None
    score: float | None = None
    detail: dict = {}


def build(
    get_store: Callable, engine, jobs, get_book: Callable, on_new_games: Callable
) -> APIRouter:
    """The routes, given the shared things ``server.py`` owns."""
    router = APIRouter(prefix="/api")

    # -- profiles ----------------------------------------------------------

    def accounts_of(profile_id: str) -> list[dict]:
        rows = get_store().query(
            """
            SELECT a.source, a.username, a.display, a.ratings, a.flagged, a.counted,
                   a.linked_at, a.synced_at,
                   (SELECT count(*) FROM game_facts f
                     WHERE f.username = a.username AND f.source = a.source),
                   (SELECT max(f.played_at) FROM game_facts f
                     WHERE f.username = a.username AND f.source = a.source)
            FROM profile_accounts a WHERE a.profile_id = ? ORDER BY a.linked_at
            """, [profile_id])
        left = {(r[0], r[1]): {"games": r[2], "to": r[3]} for r in get_store().query(
            """
            SELECT f.source, f.username, count(*), max(f.played_at)
            FROM left_out l JOIN game_facts f ON f.game_id = l.game_id
            WHERE l.profile_id = ? GROUP BY f.source, f.username
            """, [profile_id])}
        return [{
            "source": r[0], "username": r[1], "display": r[2],
            "ratings": json.loads(r[3] or "{}"), "flagged": bool(r[4]),
            "counted": bool(r[5]), "linkedAt": r[6], "syncedAt": r[7],
            "games": int(r[8] or 0), "newest": r[9],
            "leftOut": left.get((r[0], r[1]), {"games": 0, "to": None}),
        } for r in rows]

    def profile_of(profile_id: str) -> dict:
        row = get_store().query_one(
            "SELECT id, name, minutes, created_at FROM profiles WHERE id = ?", [profile_id])
        if row is None:
            raise HTTPException(404, "No such profile.")
        return {"id": row[0], "name": row[1], "minutes": row[2],
                "createdAt": row[3], "accounts": accounts_of(row[0])}

    @router.get("/profiles")
    def list_profiles() -> dict:
        rows = get_store().query("SELECT id FROM profiles ORDER BY created_at")
        return {"profiles": [profile_of(r[0]) for r in rows]}

    @router.post("/profiles")
    def create_profile(body: ProfileIn) -> dict:
        profile_id = "p_" + secrets.token_hex(5)
        get_store().execute(
            "INSERT INTO profiles VALUES (?, ?, ?, ?)",
            [profile_id, body.name.strip()[:MAX_NAME] or "Player",
             _minutes(body.minutes), time.time()])
        return profile_of(profile_id)

    @router.post("/profiles/{profile_id}")
    def change_profile(profile_id: str, body: ProfileIn) -> dict:
        current = profile_of(profile_id)
        get_store().execute(
            "UPDATE profiles SET name = ?, minutes = ? WHERE id = ?",
            [body.name.strip()[:MAX_NAME] or current["name"], _minutes(body.minutes), profile_id])
        return profile_of(profile_id)

    @router.delete("/profiles/{profile_id}")
    def remove_profile(profile_id: str) -> dict:
        """Forget the person and their training. The games stay in the library."""
        profile_of(profile_id)
        store = get_store()
        for table, column in (("profile_accounts", "profile_id"), ("left_out", "profile_id"),
                              ("moment_log", "player"),
                              ("practice_log", "player"), ("drill_log", "player"),
                              ("profiles", "id")):
            store.execute(f"DELETE FROM {table} WHERE {column} = ?", [profile_id])
        return {"removed": profile_id}

    @router.get("/accounts/lookup")
    def lookup(source: str, username: str) -> dict:
        try:
            return look_up(source, username)
        except ImportError_ as exc:
            raise HTTPException(404, str(exc))

    @router.post("/profiles/{profile_id}/accounts")
    def link(profile_id: str, body: AccountIn) -> dict:
        profile_of(profile_id)
        try:
            found = look_up(body.source, body.username)
        except ImportError_ as exc:
            raise HTTPException(404, str(exc))
        store = get_store()
        name = found["username"].lower()
        if store.query_one(
                "SELECT 1 FROM profile_accounts WHERE profile_id = ? AND source = ? AND username = ?",
                [profile_id, found["source"], name]):
            raise HTTPException(409, f"{found['username']} is already linked.")
        store.execute(
            "INSERT INTO profile_accounts VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            # An account the site has marked is linked but left out of the
            # numbers until its owner says otherwise. The mark does not say why,
            # and a diagnosis built on the wrong games is worse than a thin one.
            [profile_id, found["source"], name, found["username"],
             json.dumps(found["ratings"]), found["flagged"], not found["flagged"], time.time()])
        return profile_of(profile_id)

    def _account(profile_id: str, source: str, username: str) -> dict:
        for account in profile_of(profile_id)["accounts"]:
            if account["source"] == source and account["username"] == username.lower():
                return account
        raise HTTPException(404, "That account is not linked here.")

    @router.post("/profiles/{profile_id}/accounts/{source}/{username}")
    def count_account(profile_id: str, source: str, username: str, body: CountedIn) -> dict:
        _account(profile_id, source, username)
        get_store().execute(
            "UPDATE profile_accounts SET counted = ? "
            "WHERE profile_id = ? AND source = ? AND username = ?",
            [body.counted, profile_id, source, username.lower()])
        on_new_games(profile_id)              # the opening explorer was built from the others
        return profile_of(profile_id)

    @router.post("/profiles/{profile_id}/accounts/{source}/{username}/leave-out")
    def leave_out(profile_id: str, source: str, username: str, body: LeaveOutIn) -> dict:
        """Keep an account's newest games out of the training, or count them again."""
        _account(profile_id, source, username)
        get_store().leave_out(profile_id, source, username, body.latest)
        on_new_games(profile_id)
        return profile_of(profile_id)

    @router.delete("/profiles/{profile_id}/accounts/{source}/{username}")
    def unlink(profile_id: str, source: str, username: str) -> dict:
        _account(profile_id, source, username)
        get_store().leave_out(profile_id, source, username, 0)
        get_store().execute(
            "DELETE FROM profile_accounts "
            "WHERE profile_id = ? AND source = ? AND username = ?",
            [profile_id, source, username.lower()])
        on_new_games(profile_id)
        return profile_of(profile_id)

    # -- syncing -----------------------------------------------------------

    def _backlog(store, account: dict) -> list:
        """Games already stored for this account that were never read for facts:
        everything imported before there were any."""
        rows = store.query(
            """
            SELECT g.game_id, g.pgn FROM imported_games g
            WHERE lower(g.username) = ?
              AND NOT EXISTS (SELECT 1 FROM game_facts f
                              WHERE f.game_id = g.game_id AND f.username = ?)
            """, [account["username"]] * 2)
        games = []
        for _, pgn in rows:
            games.extend(iter_pgn(pgn))
        return games

    def _sync(profile_id: str, max_games: int, job) -> dict:
        store = get_store()
        profile = profile_of(profile_id)
        queue, seen, problems, asked = [], set(), [], []
        for account in profile["accounts"]:
            job.message = f"Asking {_site(account['source'])} for {account['display']}\u2019s games\u2026"
            try:
                fresh = look_up(account["source"], account["username"])
                store.execute(
                    "UPDATE profile_accounts SET ratings = ?, flagged = ? "
                    "WHERE profile_id = ? AND source = ? AND username = ?",
                    [json.dumps(fresh["ratings"]), fresh["flagged"], profile_id,
                     account["source"], account["username"]])
                since = account["newest"] if account["syncedAt"] else None
                games = account_games(account["source"], account["username"], max_games, since)
                asked.append(account)
            except ImportError_ as exc:
                problems.append(f"{account['display']}: {exc}")
                games = []
            known = {r[0] for r in store.query(
                "SELECT game_id FROM game_facts WHERE username = ? AND source = ?",
                [account["username"], account["source"]])}
            for game in games + _backlog(store, account):
                key = game_id_for(game)
                if key in known or key in seen:
                    continue
                seen.add(key)
                queue.append((game, account["username"], account["source"]))
        result = _read(profile_id, queue, problems, job)
        # Only a finished sync counts as one. Stopped half way, the next should
        # pick up the rest rather than ask only for what has been played since.
        if not job.cancelled():
            for account in asked:
                store.execute(
                    "UPDATE profile_accounts SET synced_at = ? "
                    "WHERE profile_id = ? AND source = ? AND username = ?",
                    [time.time(), profile_id, account["source"], account["username"]])
        return result

    def _read(profile_id: str, queue: list[tuple], problems: list[str], job) -> dict:
        """Work through (game, username, source) and keep what each one gives."""
        store = get_store()
        # Newest first, so that stopping early keeps the games that matter most.
        queue.sort(key=lambda q: (q[0].headers.get("UTCDate", ""),
                                  q[0].headers.get("UTCTime", "")), reverse=True)
        if queue and get_book().empty:
            # A new install knows no opening names, and a history without them
            # is a list of dates. Half a megabyte, once, and not worth failing
            # over: the games can be named later from the Paste PGN page.
            job.message = "Fetching opening names\u2026"
            try:
                fetch_openings(store)
                backfill_names(store)         # any games that came before them
                on_new_games(None)            # so the next line sees them
            except (OSError, ValueError):
                pass
        job.total = len(queue)
        job.message = f"Reading {len(queue)} games" if queue else "No new games"
        book = get_book()
        read = moments = mistakes = 0
        for result in read_all(queue, should_stop=job.cancelled):
            job.done += 1
            job.message = f"Reading game {job.done} of {job.total}"
            if result is None:
                continue
            game = next(iter_pgn(result.pgn), None)
            named = book.name_game(game) if game is not None and not book.empty else None
            store.record_pgn(
                result.game_id, result.source, result.username, result.date, result.pgn,
                eco=named.eco if named else None, opening=named.name if named else None)
            store.add(result.nodes)
            # Both players' are kept, and only one of them is being told.
            mistakes += sum(n.mover_name.lower() == result.username for n in result.nodes)
            if result.facts is not None:
                store.save_facts([result.facts])
                read += 1
            moments += store.save_moments(result.moments)
        on_new_games(profile_id)
        store.settle()
        return {"games": read, "found": len(queue), "moments": moments,
                "mistakes": mistakes, "problems": problems}

    @router.post("/profiles/{profile_id}/sync")
    def sync(profile_id: str, body: SyncIn) -> dict:
        if not profile_of(profile_id)["accounts"]:
            raise HTTPException(400, "Link an account first.")
        if jobs.active("import"):
            raise HTTPException(409, "Games are already being read. Wait for that to finish.")
        limit = max(1, min(1000, body.maxGames))
        return jobs.start("import", lambda job: _sync(profile_id, limit, job)).to_dict()

    @router.post("/profiles/{profile_id}/paste")
    def paste(profile_id: str, body: PasteIn) -> dict:
        """Games from a file, matched to whichever linked account played them.

        The way in for a site that cannot be reached from here: the same games,
        exported somewhere else, end up counted exactly as a sync would.
        """
        accounts = profile_of(profile_id)["accounts"]
        if not accounts:
            raise HTTPException(400, "Link an account first, so Orbit knows which side is yours.")
        if jobs.active("import"):
            raise HTTPException(409, "Games are already being read. Wait for that to finish.")
        if len(body.pgn) > MAX_PASTE:
            raise HTTPException(413, "That is too much to paste at once. Split it up.")

        def work(job) -> dict:
            text, queue, strangers = body.pgn, [], 0
            # The link to the game you just played is the obvious thing to paste.
            linked = lichess_game_id(text)
            if linked:
                job.message = "Fetching that game from Lichess\u2026"
                text = fetch_lichess_game(linked)
            for game in iter_pgn(text):
                if game.next() is None:
                    continue
                names = {game.headers.get(c, "").lower() for c in ("White", "Black")}
                site = " ".join(game.headers.get(h, "") for h in ("Site", "Link")).lower()
                mine = [a for a in accounts if a["username"] in names]
                # The same name can be linked on both sites. The game says which.
                exact = [a for a in mine if {"lichess": "lichess.org",
                                             "chesscom": "chess.com"}[a["source"]] in site]
                if not mine:
                    strangers += 1
                    continue
                account = (exact or mine)[0]
                queue.append((game, account["username"], account["source"]))
            problems = [f"{strangers} did not involve a linked account."] if strangers else []
            return _read(profile_id, queue, problems, job)

        return jobs.start("import", work).to_dict()

    @router.get("/profiles/{profile_id}/sync")
    def sync_state(profile_id: str) -> dict:
        """The import in progress, if there is one, so a reloaded page can pick it up."""
        running = jobs.active("import")
        return {"job": running[0].to_dict() if running else None}

    # -- coach -------------------------------------------------------------

    @router.get("/coach")
    def coach(player: str | None = None, minutes: int | None = None) -> dict:
        store = get_store()
        row = store.query_one(
            "SELECT name, minutes, created_at FROM profiles WHERE id = ?", [player or ""])
        if row is None:
            return {"linked": False}
        name, own_minutes, created = row
        history = store.moment_history(player)
        cards = drill_lib.queue_stats(store, player=player)
        advice = coach_lib.advise(
            games=store.facts(player), started=created,
            trained=moment_lib.summary(history), history=history,
            practice=store.practice(player), cards_due=cards["due"] + cards["new"],
            card_times=[r[0] for r in store.query(
                "SELECT logged_at FROM drill_log WHERE player = ?", [player])],
            minutes=_minutes(minutes or own_minutes))
        return {"linked": True, "name": name, "accounts": accounts_of(player),
                "minutesChoices": coach_lib.MINUTES, **advice}

    # -- critical moments ---------------------------------------------------

    def level_of(player: str | None) -> int | None:
        """Roughly how hard the starter positions should be. Taken from the
        strongest unflagged slower rating, since that is the play being trained."""
        found = [
            (account["ratings"].get(speed) or {}).get("rating")
            for account in (accounts_of(player) if player else []) if not account["flagged"]
            for speed in ("blitz", "rapid", "classical")]
        found = [f for f in found if f]
        return max(found) if found else None

    def ask(moment: dict) -> dict:
        """What the page may know before the answer: no kind, no stakes, no best move."""
        board = chess.Board(moment["fen"])
        return {
            "id": moment["id"], "fen": moment["fen"], "beforeFen": moment["before_fen"],
            "lastUci": moment["last_uci"], "lastSan": moment["last_san"],
            "turn": "white" if board.turn else "black",
            "moveNumber": board.fullmove_number,
            "legal": legal_map(board), "promotesFrom": promotion_targets(board),
            "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
            "own": not moment["id"].startswith("starter:"),
        }

    @router.get("/moments/set")
    def moment_set(player: str | None = None, size: int = moment_lib.SET_SIZE) -> dict:
        store = get_store()
        chosen = moment_lib.next_set(
            store, player, size=max(4, min(24, size)), level=level_of(player))
        return {
            "moments": [ask(m) for m in chosen],
            "own": sum(1 for m in chosen if not m["id"].startswith("starter:")),
            "pool": len(store.moments(player)) if player else 0,
        }

    @router.post("/moments/answer")
    def moment_answer(body: AnswerIn) -> dict:
        if body.called not in ("something", "nothing"):
            raise HTTPException(400, "Say whether something is there first.")
        store = get_store()
        moment = moment_lib.find(store, body.id)
        if moment is None:
            raise HTTPException(404, "That position is no longer here.")
        try:
            with engine.use() as analyst:
                marked = moment_lib.mark(moment, body.uci, body.called, analyst)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        if body.player:
            seconds = None if body.seconds is None else max(0.0, min(3600.0, body.seconds))
            store.log_moment(
                body.player, moment["id"], moment["kind"], body.called, marked["callRight"],
                body.uci, marked["lost"], marked["passed"], seconds, time.time())
        return marked

    @router.get("/moments/stats")
    def moment_stats(player: str) -> dict:
        return moment_lib.summary(get_store().moment_history(player))

    # -- other practice ----------------------------------------------------

    @router.post("/practice")
    def practice(body: PracticeIn) -> dict:
        if body.kind not in ("endgame", "study", "review"):
            raise HTTPException(400, "Unknown kind of practice.")
        get_store().log_practice(
            body.player, body.kind, body.ref[:80], body.passed, body.score,
            json.dumps(body.detail)[:4000], time.time())
        return {"saved": True}

    @router.get("/practice")
    def practice_done(player: str, kind: str | None = None) -> dict:
        rows = get_store().practice(player, kind)
        for row in rows:
            row["detail"] = json.loads(row["detail"] or "{}")
        return {"practice": rows}

    return router


def _minutes(value: int) -> int:
    return min(coach_lib.MINUTES, key=lambda m: abs(m - (value or coach_lib.DEFAULT_MINUTES)))


def _site(source: str) -> str:
    return "Lichess" if source == "lichess" else "Chess.com"


__all__ = ["build"]
