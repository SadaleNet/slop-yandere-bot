"""Unit tests for the Yandere game logic (no IRC involved).

Run from the project root:
    python3 -m unittest tests.test_game -v
"""

import math
import os
import random
import re
import unittest
from pathlib import Path

from yandere_bot import data, game

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "specs"

NICKS = ["Alice", "Bob", "Carol", "Dave", "Erin", "Frank", "Gina",
         "Hank", "Iris", "Jack"]


class FakeMessenger:
    def __init__(self):
        self.publics = []
        self.notices = []

    def public(self, text):
        self.publics.append(text)

    def notice(self, nick, text):
        self.notices.append((nick, text))

    # -- query helpers -------------------------------------------------
    def has_public(self, fragment):
        return any(fragment in m for m in self.publics)

    def has_notice(self, nick, fragment):
        return any(n == nick and fragment in m for n, m in self.notices)

    def last_public(self):
        return self.publics[-1]

    def last_notice_text(self):
        return self.notices[-1][1]

    def publics_since(self, marker_text):
        for i, m in enumerate(self.publics):
            if m == marker_text:
                return self.publics[i + 1:]
        raise AssertionError(f"marker not found: {marker_text!r}")


class StubRNG:
    """RNG stub: choice(seq) returns the first of `values` that is in seq."""

    def __init__(self, values=()):
        self.values = list(values)

    def choice(self, seq):
        for v in self.values:
            if v in seq:
                return v
        return seq[0]

    def random(self):
        return 0.99  # never rolls a neutral role

    def randrange(self, n):
        return 0

    def shuffle(self, seq):
        pass


def make_game(seed=1, **kwargs):
    t = [1000.0]
    m = FakeMessenger()
    g = game.Game(m, rng=random.Random(seed), now=lambda: t[0], **kwargs)
    return g, m, t


def join_players(g, nicks):
    g.on_public_command(nicks[0], "start")
    for n in nicks[1:]:
        g.on_public_command(n, "join")


def begin_game(g, m, t, roles):
    """Start a game with explicit roles (no start messages sent)."""
    nicks = NICKS[:len(roles)]
    join_players(g, nicks)
    g.manual_start(roles)
    return nicks


def begin_real_game(g, m, t, nicks):
    """Start a game through the normal start/join/tick flow."""
    join_players(g, nicks)
    t[0] += 61
    g.tick()
    return nicks


def vote(g, voter, target):
    g.on_public_command(voter, f"vote {target}")


def abstain(g, voter):
    g.on_public_command(voter, "abstain")


def note(g, user, text):
    g.on_private_message(user, text)


def fast_forward(t, seconds):
    t[0] += seconds


NIGHT_BANNER = ("Night time falls. If you have a night role, send "
                "this bot your action via /notice")


def no_lynch_day4(g, n):
    """A, B, C, D = nicks[0..3]: votes A->B, B->C, C->B, D->C (2-2 tie)."""
    vote(g, n[0], n[1])
    vote(g, n[1], n[2])
    vote(g, n[2], n[1])
    vote(g, n[3], n[2])


def all_vote(g, n, target):
    for nick in n:
        p = g.find_player(nick)
        if p.alive:
            vote(g, nick, target)


# ---------------------------------------------------------------------------
# Day/night flow
# ---------------------------------------------------------------------------
class TestDayNightFlow(unittest.TestCase):
    def test_day_ends_when_all_voted_no_lynch(self):
        g, m, t = make_game()
        nicks = begin_game(g, m, t, ["civilian", "janitor", "tsundere", "trap"])
        vote(g, nicks[0], nicks[1])
        vote(g, nicks[1], nicks[0])   # 1-1, day must continue
        self.assertEqual(g.phase, game.DAY)
        abstain(g, nicks[2])
        self.assertEqual(g.phase, game.DAY)  # one player still undecided
        abstain(g, nicks[3])
        # Everyone has voted: the day ended immediately (no tick needed),
        # and since nobody has a night ability the night ended too, so
        # the game is on the next day now.
        self.assertEqual(g.phase, game.DAY)
        pubs = m.publics
        self.assertLess(pubs.index("No one was lynched."), pubs.index(NIGHT_BANNER))
        self.assertLess(pubs.index(NIGHT_BANNER),
                        pubs.index("The dawn comes, and it seems everyone "
                                   "survived the night."))

    def test_night_with_no_abilities_ends_immediately(self):
        g, m, t = make_game()
        nicks = begin_game(g, m, t, ["civilian", "janitor", "tsundere", "trap"])
        vote(g, nicks[0], nicks[1])
        vote(g, nicks[1], nicks[0])
        abstain(g, nicks[2])
        abstain(g, nicks[3])
        # Nobody has a night ability, so the night ends right away and the
        # next day begins - still without any tick.
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_public("The dawn comes, and it seems everyone "
                                     "survived the night."))

    def test_day_ends_when_all_voted_with_lynch(self):
        g, m, t = make_game()
        nicks = begin_game(g, m, t, ["civilian", "janitor", "tsundere", "trap"])
        vote(g, nicks[0], nicks[1])
        vote(g, nicks[2], nicks[1])
        vote(g, nicks[3], nicks[1])   # 3 of 4 voted, day continues
        self.assertEqual(g.phase, game.DAY)
        abstain(g, nicks[1])          # last vote: 3/4 -> lynch the good player
        self.assertTrue(m.has_public(f"You lynch {nicks[1]}, and it turns out "
                                     f"{nicks[1]} was NOT a yandere!"))
        # The game continues (the trap is still alive), so the night follows
        # and, with no night abilities left, ends immediately.
        self.assertEqual(g.state, game.IN_PROGRESS)
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_public("The dawn comes, and it seems everyone "
                                     "survived the night."))

    def test_vote_none_is_not_a_player(self):
        g, m, t = make_game()
        nicks = begin_game(g, m, t, ["civilian", "janitor", "tsundere", "trap"])
        vote(g, nicks[0], "none")
        self.assertEqual(m.last_public(),
                         f"{nicks[0]}: The none you've specified is not a "
                         f"living player.")


def read_tab(name):
    rows = []
    with open(SPECS / name, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            cols = line.split("\t")
            rows.append(cols)
    return rows[1:]  # drop header


class TestDataSpecConsistency(unittest.TestCase):
    def test_roles(self):
        for alignment, role, top, message in read_tab("roles.tab"):
            self.assertIn(role, data.ROLES)
            a, t, m = data.ROLES[role]
            self.assertEqual(a, alignment)
            self.assertEqual(t, (top == "Y"))
            self.assertEqual(m, message)
        self.assertEqual(len(data.ROLES), len(read_tab("roles.tab")))

    def test_role_ability_list(self):
        # Roles without abilities are not listed in the spec file.
        expected = {}
        for alignment, ability, usage, role in read_tab("role_ability_list.tab"):
            expected.setdefault(role, []).append((ability, usage))
            self.assertEqual(data.ROLES[role][0], alignment)
        for role, abilities in expected.items():
            self.assertEqual(data.ROLE_ABILITIES[role], abilities, role)
        for role in data.ROLES:
            if role not in expected:
                self.assertEqual(data.ROLE_ABILITIES[role], [])

    def test_ability_descriptions(self):
        for ability, typ, command, desc in read_tab("ability_description.tab"):
            self.assertIn(ability, data.ABILITIES)
            self.assertEqual(data.ABILITIES[ability]["command"], command)
            if typ == "passive":
                self.assertEqual(data.ABILITIES[ability]["phase"], "passive")
            else:
                self.assertIn(data.ABILITIES[ability]["phase"], ("day", "night"))

    def test_upgrades(self):
        expected = {}
        for role, upgraded in read_tab("upgrade.tab"):
            expected[role] = [u.strip() for u in upgraded.split(",")]
        self.assertEqual(data.UPGRADES, expected)

    def test_reveal_special(self):
        expected = {role: revealed for role, revealed in read_tab("reveal_special.tab")}
        self.assertEqual(data.REVEAL_SPECIAL, expected)

    def test_spying_special(self):
        expected = {}
        for role, appears in read_tab("spying_special.tab"):
            expected[role] = [a.strip() for a in appears.split(",")]
        self.assertEqual(data.SPY_SPECIAL, expected)

    def test_every_role_has_data(self):
        for role in data.ROLES:
            self.assertIn(role, data.ROLE_ABILITIES)
            for ability, usage in data.ROLE_ABILITIES[role]:
                self.assertIn(ability, data.ABILITIES)
                self.assertIn(usage, ("once", "multiple", "passive"))
        # no role has more than one active night ability or day ability
        for role, abilities in data.ROLE_ABILITIES.items():
            for phase in ("night", "day"):
                count = sum(1 for a, u in abilities
                            if u != "passive" and data.ABILITIES[a]["phase"] == phase)
                self.assertLessEqual(count, 1, role)


# ---------------------------------------------------------------------------
# Role assignment
# ---------------------------------------------------------------------------
class TestRoleAssignment(unittest.TestCase):
    def test_assignment_invariants(self):
        for seed in range(200):
            for n in (4, 5, 6, 7, 8, 9, 10):
                g, m, t = make_game(seed=seed * 100 + n)
                begin_real_game(g, m, t, NICKS[:n])
                self.assertEqual(g.state, game.IN_PROGRESS)
                alignments = [p.alignment for p in g.players]
                self.assertEqual(alignals_count(alignments, data.ALIGNMENT_EVIL), 1,
                                 (seed, n))
                neutral = alignals_count(alignments, data.ALIGNMENT_NEUTRAL)
                self.assertLessEqual(neutral, 1)
                if n < 5:
                    self.assertEqual(neutral, 0)
                good = alignals_count(alignments, data.ALIGNMENT_GOOD)
                self.assertEqual(len(g.players), good + 1 + neutral)
                score = sum(data.ability_score(p.role) for p in g.players
                            if p.alignment == data.ALIGNMENT_GOOD)
                self.assertGreaterEqual(score, math.ceil(n * 0.5), (seed, n, score))
                self.assertLessEqual(score, n, (seed, n, score))
                for p in g.players:
                    self.assertIn(p.role, data.ROLES)
                    self.assertEqual(p.spy_role, data.roll_spy_role(
                        p.role, random.Random(0)) if p.role not in data.SPY_SPECIAL
                        else p.spy_role)

    def test_neutral_occurs_sometimes(self):
        with_neutral = 0
        total = 0
        for seed in range(200):
            g, m, t = make_game(seed=seed)
            begin_real_game(g, m, t, NICKS[:6])
            total += 1
            if any(p.alignment == data.ALIGNMENT_NEUTRAL for p in g.players):
                with_neutral += 1
        self.assertGreater(with_neutral, 50)
        self.assertLess(with_neutral, total - 50)

    def test_evil_role_candidates(self):
        self.assertNotIn("yandere ronin", data.evil_role_candidates(4))
        self.assertIn("yandere ronin", data.evil_role_candidates(5))
        self.assertEqual(len(data.evil_role_candidates(5)), len(data.EVIL_ROLES))
        self.assertEqual(len(data.evil_role_candidates(10)), len(data.EVIL_ROLES))

    def test_no_day_kill_evil_below_five_players(self):
        for seed in range(100):
            g, m, t = make_game(seed=seed)
            begin_real_game(g, m, t, NICKS[:4])
            evil = [p.role for p in g.players
                    if p.alignment == data.ALIGNMENT_EVIL]
            self.assertNotIn("yandere ronin", evil, seed)

    def test_day_kill_evil_possible_with_five_players(self):
        found = False
        for seed in range(400):
            g, m, t = make_game(seed=seed)
            begin_real_game(g, m, t, NICKS[:5])
            if any(p.role == "yandere ronin" for p in g.players):
                found = True
                break
        self.assertTrue(found)

    def test_no_ability_pools(self):
        self.assertEqual(sorted(data.GOOD_ROLES_NO_ABILITY),
                         ["civilian", "janitor", "tsundere"])
        self.assertEqual(data.NEUTRAL_ROLES_NO_ABILITY, ["baka ranger"])
        for r in data.GOOD_ROLES:
            self.assertEqual(bool(data.ROLE_ABILITIES[r]),
                             r in data.GOOD_ROLES_WITH_ABILITY)
        for r in data.NEUTRAL_ROLES:
            self.assertEqual(bool(data.ROLE_ABILITIES[r]),
                             r in data.NEUTRAL_ROLES_WITH_ABILITY)

    def test_pick_biased_role(self):
        g, m, t = make_game()

        class Coin:
            def __init__(self, v):
                self.v = v

            def random(self):
                return self.v

            def choice(self, seq):
                return seq[0]

        g.rng = Coin(0.25)
        self.assertIn(g.pick_biased_role(data.GOOD_ROLES_NO_ABILITY,
                                         data.GOOD_ROLES_WITH_ABILITY),
                      data.GOOD_ROLES_NO_ABILITY)
        g.rng = Coin(0.75)
        self.assertIn(g.pick_biased_role(data.GOOD_ROLES_NO_ABILITY,
                                         data.GOOD_ROLES_WITH_ABILITY),
                      data.GOOD_ROLES_WITH_ABILITY)


def alignals_count(alignments, alignment):
    return sum(1 for a in alignments if a == alignment)


# ---------------------------------------------------------------------------
# Game start flow
# ---------------------------------------------------------------------------
class TestStartFlow(unittest.TestCase):
    def test_not_enough_players(self):
        g, m, t = make_game()
        g.on_public_command(NICKS[0], "start")
        self.assertEqual(g.state, game.JOINING)
        g.on_public_command(NICKS[1], "join")
        g.on_public_command(NICKS[2], "y")
        fast_forward(t, 61)
        g.tick()
        self.assertEqual(g.state, game.JOINING)
        self.assertTrue(m.has_public("Not enough players yet"))
        fast_forward(t, 61)
        g.tick()
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public("There aren't enough players to start the game."))
        # can start again afterwards
        g.on_public_command(NICKS[0], "start")
        self.assertEqual(g.state, game.JOINING)

    def test_start_in_progress_error(self):
        g, m, t = make_game()
        begin_real_game(g, m, t, NICKS[:4])
        g.on_public_command(NICKS[0], "start")
        self.assertEqual(m.last_public(), f"{NICKS[0]}: There's already an on-going game.")

    def test_start_messages_and_notices(self):
        g, m, t = make_game(seed=7)
        nicks = begin_real_game(g, m, t, NICKS[:4])
        publics = m.publics
        # publics[0] is the joining-window announcement, then the join
        # feedback, then the game-start messages.
        self.assertIn(f"{nicks[1]} has joined the game! (2 players so far)",
                      publics)
        self.assertIn(f"{nicks[3]} has joined the game! (4 players so far)",
                      publics)
        intro_idx = next(i for i, p in enumerate(publics)
                         if any(w in p for w in data.WORK_OF_YANDERE))
        intro = publics[intro_idx]
        self.assertNotIn("<", intro)
        self.assertTrue(any(name in intro for name, _ in data.INTRO_NAMES), intro)
        # yandere count
        self.assertEqual(publics[intro_idx + 1],
                         "This game has 1 yandere(s). It's your job to determine the yanderes.")
        # day start
        self.assertEqual(publics[intro_idx + 2], "This game starts at DAY. Discuss.")
        # day end condition
        self.assertEqual(publics[intro_idx + 3], "The day ends as soon as everyone had casted their vote. "
                                                 "If you have any day abilities, use them before voting.")
        # player list
        self.assertEqual(publics[intro_idx + 4], "Current players: " + ", ".join(nicks))
        # per-player notices
        for p in g.players:
            self.assertTrue(m.has_notice(p.nick, f"You are {p.role}. "), p.nick)
            self.assertTrue(m.has_notice(
                p.nick, data.ROLES[data.role_base(p.role)][2]), p.nick)
            for name, usage in data.role_abilities(p.role):
                if usage == "passive":
                    continue
                expected = (f"To use your {name} ability, run /notice "
                            f"YandereBot {data.ABILITIES[name]['command']}")
                self.assertTrue(m.has_notice(p.nick, expected), (p.nick, name))

    def test_start_join_feedback(self):
        g, m, t = make_game()
        g.on_public_command(NICKS[0], "start")
        g.on_public_command(NICKS[1], "join")
        self.assertEqual(m.last_public(),
                         f"{NICKS[1]} has joined the game! (2 players so far)")
        g.on_public_command(NICKS[1], "join")
        self.assertEqual(m.last_public(),
                         f"{NICKS[1]}: You have already joined the game.")
        g.on_public_command(NICKS[2], "y")
        self.assertEqual(m.last_public(),
                         f"{NICKS[2]} has joined the game! (3 players so far)")

    def test_help_public(self):
        g, m, t = make_game()
        g.on_public_command(NICKS[0], "help")
        self.assertEqual(m.last_public(),
                         "Public commands: !nicks, !start, !join, !y, "
                         "!vote <nick>, !abstain, !hurry, !terminate, !help")

    def test_unknown_public_command(self):
        g, m, t = make_game()
        g.on_public_command(NICKS[0], "dance")
        self.assertEqual(m.last_public(),
                         f"{NICKS[0]}: Unknown command. Use !help.")

    def test_nicks_command(self):
        g, m, t = make_game()
        g.set_channel_users(["Alice", "Bob", "YandereBot"])
        g.on_public_command("Alice", "nicks")
        msg = m.last_public()
        self.assertIn("@Alice", msg)
        self.assertIn("@Bob", msg)
        self.assertNotIn("@YandereBot", msg)


# ---------------------------------------------------------------------------
# Voting
# ---------------------------------------------------------------------------
class TestVoting(unittest.TestCase):
    ROLES = ["yandere", "civilian", "civilian", "civilian"]

    def setUp(self):
        self.g, self.m, self.t = make_game(seed=3)
        self.n = begin_game(self.g, self.m, self.t, self.ROLES)

    def test_vote_and_stats(self):
        A, B, C, D = self.n
        vote(self.g, A, B)
        self.assertEqual(self.m.last_public(), f"{A} has voted for {B}. {B}: 1, Undecided: 3")
        vote(self.g, B, A)
        self.assertEqual(self.m.last_public(), f"{B} has voted for {A}. {A}: 1, {B}: 1, Undecided: 2")
        vote(self.g, C, A)
        self.assertEqual(self.m.last_public(), f"{C} has voted for {A}. {A}: 2, {B}: 1, Undecided: 1")
        abstain(self.g, D)
        self.assertTrue(self.m.has_public(
            f"{D} had voted to abstain. {A}: 2, {B}: 1, Abstain: 1"))
        # day auto-ended (everyone decided): A lynched with 2/4 = 50%
        self.assertEqual(self.g.state, game.IDLE)  # yandere lynched -> game over
        self.assertTrue(self.m.has_public(f"You lynch {A}, and it turns out {A} was a yandere!"))
        self.assertTrue(self.m.has_public("Congratulations! The last yandere has been defeated!"))

    def test_vote_change(self):
        A, B, C, D = self.n
        vote(self.g, A, B)
        vote(self.g, A, C)
        self.assertEqual(self.m.last_public(), f"{A} has voted for {C}. {C}: 1, Undecided: 3")

    def test_vote_for_self(self):
        A, B, C, D = self.n
        vote(self.g, A, A)
        self.assertEqual(self.m.last_public(), f"{A} has voted for {A}. {A}: 1, Undecided: 3")

    def test_tie_no_lynch(self):
        A, B, C, D = self.n
        no_lynch_day4(self.g, self.n)
        self.assertTrue(self.m.has_public("No one was lynched."))
        self.assertEqual(self.g.phase, game.NIGHT)
        self.assertTrue(self.m.has_public(NIGHT_BANNER))

    def test_lynch_good_player(self):
        A, B, C, D = self.n
        all_vote(self.g, self.n, B)  # 4/4 for Bob (civilian)
        self.assertTrue(self.m.has_public(
            f"You lynch {B}, and it turns out {B} was NOT a yandere!"))

    def test_lynch_requires_half(self):
        roles = ["yandere", "civilian", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=4)
        n = begin_game(g, m, t, roles)
        # 2 votes for B out of 5 -> 40% -> no lynch
        vote(g, n[0], n[1])
        vote(g, n[1], n[1])
        vote(g, n[2], n[3])
        vote(g, n[3], n[4])
        vote(g, n[4], n[3])
        self.assertTrue(m.has_public("No one was lynched."))

    def test_vote_errors(self):
        g, m, t = self.g, self.m, self.t
        A, B, C, D = self.n
        # night errors
        no_lynch_day4(g, self.n)
        self.assertEqual(g.phase, game.NIGHT)
        g.on_public_command(A, f"vote {B}")
        self.assertEqual(m.last_public(), f"{A}: You cannot vote at night.")
        g.on_public_command(A, "abstain")
        self.assertEqual(m.last_public(), f"{A}: You cannot vote at night.")

    def test_vote_no_game(self):
        g, m, t = make_game()
        g.on_public_command("Alice", "vote Bob")
        self.assertEqual(m.last_public(), "Alice: There's no game going on right now.")

    def test_vote_not_in_game(self):
        g, m, t = make_game(seed=3)
        begin_game(g, m, t, self.ROLES)
        g.on_public_command("Zed", "vote Alice")
        self.assertEqual(m.last_public(), "Zed: You are not in the game")

    def test_vote_dead_player(self):
        g, m, t = make_game(seed=52)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian", "civilian"])
        A, B, C, D, E = n
        all_vote(g, n, D)  # lynch Dave (civilian) -> dead
        self.assertFalse(g.find_player(D).alive)
        self.assertEqual(g.phase, game.NIGHT)
        note(g, A, f"kill {C}")  # 1 evil vs 2 non-evil -> game continues
        self.assertEqual(g.phase, game.DAY)
        g.on_public_command(D, f"vote {A}")
        self.assertEqual(m.last_public(), f"{D}: You are not a living player.")

    def test_vote_dead_target(self):
        g, m, t = make_game(seed=53)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian", "civilian"])
        A, B, C, D, E = n
        all_vote(g, n, D)  # Dave lynched
        self.assertEqual(g.phase, game.NIGHT)
        note(g, A, f"kill {C}")
        self.assertEqual(g.phase, game.DAY)
        g.on_public_command(A, f"vote {D}")
        self.assertEqual(m.last_public(),
                         f"{A}: The {D} you've specified is not a living player.")

    def test_vote_bad_format(self):
        g, m, t = self.g, self.m, self.t
        g.on_public_command("Alice", "vote")
        self.assertEqual(m.last_public(), "Alice: Invalid command format.")
        g.on_public_command("Alice", "vote Bob Carol")
        self.assertEqual(m.last_public(), "Alice: Invalid command format.")


# ---------------------------------------------------------------------------
# Night mechanics
# ---------------------------------------------------------------------------
class TestNight(unittest.TestCase):
    def setUp(self):
        self.g, self.m, self.t = make_game(seed=5)
        self.n = begin_game(self.g, self.m, self.t,
                            ["yandere", "civilian", "civilian", "civilian"])
        no_lynch_day4(self.g, self.n)
        self.assertEqual(self.g.phase, game.NIGHT)

    def test_yandere_kill(self):
        A, B, C, D = self.n
        note(self.g, A, f"kill {B}")
        # A is the only player with a night ability -> night ended
        self.assertEqual(self.g.phase, game.DAY)
        self.assertTrue(self.m.has_public("Morning comes with the stench of death."))
        found = [p for p in self.m.publics
                 if re.match(rf"^{B}, who is (NOT a|a) yandere, .+$", p)]
        self.assertEqual(len(found), 1)

    def test_guard_protects_victim_no_feedback(self):
        roles = ["yandere", "guardian", "civilian", "civilian"]
        g, m, t = make_game(seed=6)
        n = begin_game(g, m, t, roles)
        no_lynch_day4(g, n)
        A, B, C, D = n
        note(g, A, f"kill {C}")
        note(g, B, f"guard {C}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_public("The dawn comes, and it seems everyone survived the night."))
        self.assertFalse(g.find_player(C).alive is False)
        # no feedback about the failed kill: the guardian is not told the
        # kill was blocked (only that their own action was queued), and
        # the victim is not told that anyone attempted to kill them.
        self.assertFalse(m.has_notice(B, "fail"))
        self.assertFalse(any("blocked" in msg or "failed" in msg
                             or "protected" in msg or "survived" in msg
                             for _, msg in m.notices
                             if _.lower() == B.lower()))
        self.assertFalse(m.has_notice(C, ""))

    def test_guard_on_evil_kills_guarder(self):
        roles = ["yandere", "guardian", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=7)
        n = begin_game(g, m, t, roles)
        A, B, C, D, E = n
        # day 1: tie (no lynch): A->C, B->C, C->D, D->E, E->D
        vote(g, A, C); vote(g, B, C); vote(g, C, D); vote(g, D, E); vote(g, E, D)
        self.assertTrue(m.has_public("No one was lynched."))
        A, B = n[0], n[1]
        note(g, A, f"kill {D}")
        note(g, B, f"guard {A}")  # guard the yandere -> guarder dies
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(g.find_player(A).alive)
        self.assertFalse(g.find_player(B).alive)
        self.assertFalse(g.find_player(D).alive)
        deaths = [p for p in m.publics
                  if re.match(rf"^({B}|{D}), who is", p)]
        self.assertEqual(len(deaths), 2)
        self.assertTrue(m.has_public("Morning comes with the stench of death."))

    def test_guard_safe(self):
        roles = ["yandere doppelganger", "guardian", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=8)
        n = begin_game(g, m, t, roles)
        A, B, C, D, E = n
        vote(g, A, C); vote(g, B, C); vote(g, C, D); vote(g, D, E); vote(g, E, D)
        note(g, A, f"kill {D}")
        note(g, B, f"guard {A}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(g.find_player(B).alive)   # guard-safe: guarder lives
        self.assertFalse(g.find_player(D).alive)  # kill still happens

    def test_hide_protects(self):
        roles = ["yandere", "civilian", "tokokyohi", "civilian", "civilian"]
        g, m, t = make_game(seed=9)
        n = begin_game(g, m, t, roles)
        A, B, C, D, E = n
        vote(g, A, B); vote(g, B, D); vote(g, C, E); vote(g, D, B); vote(g, E, D)
        note(g, A, f"kill {C}")
        note(g, C, "hide")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(g.find_player(C).alive)
        self.assertTrue(m.has_public("The dawn comes, and it seems everyone survived the night."))

    def test_good_night_kill_and_evil_kill_same_night(self):
        roles = ["shogun", "yandere", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=10)
        n = begin_game(g, m, t, roles)
        A, B, C, D, E = n
        no_lynch_day4(g, n)
        abstain(g, E)
        note(g, A, f"kill {C}")  # shogun kills civilian
        note(g, B, f"kill {D}")  # yandere kills civilian
        self.assertEqual(g.phase, game.DAY)
        self.assertFalse(g.find_player(C).alive)
        self.assertFalse(g.find_player(D).alive)
        # 1 evil vs 2 non-evil left -> game continues
        self.assertTrue(m.has_public("Morning comes with the stench of death."))
        deaths = [p for p in m.publics
                  if re.match(rf"^({C}|{D}), who is NOT a yandere, .+$", p)]
        self.assertEqual(len(deaths), 2)

    def test_good_night_kill_on_yandere_ends_game(self):
        roles = ["shogun", "yandere", "civilian", "civilian"]
        g, m, t = make_game(seed=11)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        no_lynch_day4(g, n)
        note(g, A, f"kill {B}")  # shogun kills the yandere
        self.assertEqual(g.phase, game.NIGHT)  # yandere still pending
        note(g, B, f"kill {C}")  # yandere kills a civilian
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public("Congratulations! The last yandere has been defeated!"))
        self.assertTrue(m.has_public(f"yandere: {B}"))
        self.assertTrue(m.has_public(f"civilian: {C}, {D}"))

    def test_night_spy_report(self):
        roles = ["spy", "tsundere", "civilian", "yandere"]
        g, m, t = make_game(seed=12)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        no_lynch_day4(g, n)
        spy_role_seen = g.find_player(B).spy_role
        note(g, A, f"spy {B}")
        note(g, D, f"kill {C}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_notice(A, f"{B} is a {spy_role_seen}"))
        self.assertIn(spy_role_seen, data.SPY_SPECIAL["tsundere"])

    def test_night_spy_no_report_if_dead(self):
        roles = ["spy", "tsundere", "civilian", "yandere"]
        g, m, t = make_game(seed=13)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        no_lynch_day4(g, n)
        note(g, A, f"spy {B}")
        note(g, D, f"kill {A}")
        self.assertEqual(g.phase, game.DAY)
        self.assertFalse(g.find_player(A).alive)
        self.assertFalse(any("is a" in msg for _, msg in m.notices
                             if _.lower() == A.lower() and "You are" not in msg
                             and "To use" not in msg
                             and "look like" not in msg))

    def test_snoop_reports(self):
        roles = ["detective", "yandere", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=14)
        n = begin_game(g, m, t, roles)
        A, B, C, D, E = n
        # day 1: all 1 vote -> no lynch
        vote(g, A, B); vote(g, B, C); vote(g, C, D); vote(g, D, E); vote(g, E, A)
        note(g, A, f"snoop {B}")
        note(g, B, f"kill {C}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_notice(A, f"{B} is evil."))
        # day 2: no lynch again (A,B,D,E)
        vote(g, A, B); vote(g, B, D); vote(g, D, E); vote(g, E, A)
        self.assertEqual(g.phase, game.NIGHT)
        note(g, A, f"snoop {D}")
        note(g, B, f"kill {E}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_notice(A, f"{D} is not evil."))

    def test_stalk_reports(self):
        roles = ["stalker", "yandere", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=15)
        n = begin_game(g, m, t, roles)
        A, B, C, D, E = n
        vote(g, A, B); vote(g, B, C); vote(g, C, D); vote(g, D, E); vote(g, E, A)
        note(g, A, f"stalk {D}")  # D did nothing
        note(g, B, f"kill {C}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_notice(A, f"{D} did not visit anyone."))
        # day 2
        vote(g, A, B); vote(g, B, D); vote(g, D, E); vote(g, E, A)
        note(g, A, f"stalk {B}")  # B killed E
        note(g, B, f"kill {E}")
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_notice(A, f"{B} had visited {E} last night"))

    def test_done_ends_night(self):
        roles = ["yandere", "guardian", "civilian", "civilian"]
        g, m, t = make_game(seed=16)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        no_lynch_day4(g, n)
        note(g, A, f"kill {C}")
        self.assertEqual(g.phase, game.NIGHT)  # guardian still pending
        note(g, B, "done")
        self.assertEqual(g.phase, game.DAY)

    def test_done_at_day_error(self):
        g, m, t = make_game(seed=17)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        note(g, n[0], "done")
        self.assertEqual(m.notices[-1][1], "The done command can only be used at night.")

    def test_private_commands_accept_optional_prefix(self):
        g, m, t = make_game()
        nicks = begin_game(g, m, t, ["civilian", "yandere", "janitor", "tsundere"])
        # day: "!done" with the prefix is still rejected like plain "done"
        note(g, nicks[0], "!done")
        self.assertEqual(m.last_notice_text(),
                         "The done command can only be used at night.")
        # end the day (all voted, tie -> no lynch) to get to the night
        vote(g, nicks[0], nicks[1])
        vote(g, nicks[1], nicks[0])
        vote(g, nicks[2], nicks[3])
        vote(g, nicks[3], nicks[2])
        self.assertEqual(g.phase, game.NIGHT)
        # night: "!done" (with prefix) ends the night the same as "done"
        note(g, nicks[0], "!done")
        note(g, nicks[2], "!done")
        note(g, nicks[3], "!done")
        self.assertEqual(g.phase, game.NIGHT)  # the yandere hasn't acted
        note(g, nicks[1], "!done")
        self.assertEqual(g.phase, game.DAY)

    def test_done_errors(self):
        g, m, t = make_game()
        note(g, "Alice", "done")
        self.assertEqual(m.notices[-1][1], "There's no game going on right now.")
        g2, m2, t2 = make_game(seed=18)
        begin_game(g2, m2, t2, ["yandere", "civilian", "civilian", "civilian"])
        note(g2, "Zed", "done")
        self.assertEqual(m2.notices[-1][1], "You are not in the game")

    def test_done_confirmation(self):
        g, m, t = make_game(seed=17)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        no_lynch_day4(g, n)
        note(g, n[1], "done")
        self.assertEqual(m.last_notice_text(),
                         "Understood, you will do nothing else this night.")

    def test_night_ability_confirmation(self):
        g, m, t = make_game(seed=18)
        n = begin_game(g, m, t, ["yandere", "guardian", "civilian", "civilian"])
        no_lynch_day4(g, n)
        note(g, n[0], f"kill {n[2]}")
        self.assertEqual(m.last_notice_text(),
                         f"Your night kill on {n[2]} will be executed "
                         f"at the end of the night.")
        note(g, n[1], f"guard {n[3]}")
        self.assertEqual(m.last_notice_text(),
                         f"Your guard on {n[3]} will be executed "
                         f"at the end of the night.")
        # night has now ended (both acted); the kill went through (Carol
        # was not guarded)
        self.assertEqual(g.phase, game.DAY)
        self.assertFalse(g.find_player(n[2]).alive)

    def test_hide_confirmation(self):
        g, m, t = make_game(seed=19)
        n = begin_game(g, m, t, ["yandere", "hikikomori", "civilian", "civilian"])
        no_lynch_day4(g, n)
        note(g, n[1], "hide")
        self.assertEqual(m.last_notice_text(),
                         "You will be hidden from night killers this night.")
        note(g, n[0], f"kill {n[1]}")
        # the hidden player survives the night
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(g.find_player(n[1]).alive)

    def test_help_private(self):
        g, m, t = make_game()
        note(g, NICKS[0], "help")
        self.assertEqual(m.last_notice_text(),
                         "Private commands: done, kill <nick>, spy <nick>, "
                         "guard <nick>, hide, stalk <nick>, snoop <nick>, "
                         "upgrade <nick>, reveal, help")

    def test_private_vote_hint(self):
        g, m, t = make_game()
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        note(g, n[0], "vote Bob")
        self.assertEqual(m.last_notice_text(),
                         "Voting is only available in the public channel: "
                         "use !vote <nick> or !abstain.")
        note(g, n[0], "abstain")
        self.assertEqual(m.last_notice_text(),
                         "Voting is only available in the public channel: "
                         "use !vote <nick> or !abstain.")
        # before a game is in progress: the stock no-game error
        g2, m2, t2 = make_game()
        g2.on_public_command(NICKS[0], "start")
        note(g2, NICKS[0], "vote Bob")
        self.assertEqual(m2.last_notice_text(),
                         "There's no game going on right now.")

    def test_unknown_private_command(self):
        g, m, t = make_game()
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        note(g, n[0], "kil Bob")
        self.assertEqual(m.last_notice_text(),
                         "Unknown command. Send 'help' to see the private "
                         "commands.")
        g2, m2, t2 = make_game()
        note(g2, NICKS[0], "foobar")
        self.assertEqual(m2.last_notice_text(),
                         "There's no game going on right now.")

    def test_night_timeout(self):
        g, m, t = self.g, self.m, self.t
        A, B, C, D = self.n
        # nobody acts; force the 5-minute timeout
        fast_forward(t, 301)
        g.tick()
        self.assertEqual(g.phase, game.DAY)
        self.assertTrue(m.has_public("The dawn comes, and it seems everyone survived the night."))

    def test_day_timeout(self):
        roles = ["yandere", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=19)
        n = begin_game(g, m, t, roles)
        vote(g, n[0], n[1])
        fast_forward(t, 901)
        g.tick()
        self.assertEqual(g.phase, game.NIGHT)


# ---------------------------------------------------------------------------
# Day abilities
# ---------------------------------------------------------------------------
class TestDayAbilities(unittest.TestCase):
    def test_day_kill_and_vote_reset(self):
        roles = ["samurai", "yandere", "civilian", "civilian"]
        g, m, t = make_game(seed=20)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        vote(g, C, B)
        vote(g, D, C)
        note(g, A, f"kill {C}")  # day kill, immediate
        self.assertFalse(g.find_player(C).alive)
        found = [p for p in m.publics if re.match(rf"^{C}, who is NOT a yandere, .+\.$", p)]
        self.assertEqual(len(found), 1)
        # D's vote for C was reset to undecided
        self.assertIsNone(g.find_player(D).vote)
        self.assertEqual(g.state, game.IN_PROGRESS)
        self.assertEqual(g.phase, game.DAY)
        # finish the day: A, B, D all vote D -> lynch D
        vote(g, A, D); vote(g, B, D); vote(g, D, D)
        self.assertTrue(m.has_public(f"You lynch {D}, and it turns out {D} was NOT a yandere!"))
        # 1 evil vs 1 non-evil left -> evil wins
        self.assertTrue(m.has_public("Game over! The yandere wins!"))

    def test_yandere_ronin_day_kill(self):
        roles = ["yandere ronin", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=21)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        note(g, A, f"kill {B}")
        self.assertFalse(g.find_player(B).alive)
        self.assertTrue(m.has_public("This game has 1 yandere(s).") if False
                        else any(p.startswith(f"{B}, who is NOT a yandere,") for p in m.publics))

    def test_day_spy_immediate_report(self):
        roles = ["esper", "trap", "civilian", "yandere"]
        g, m, t = make_game(seed=22)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        trap_appearance = g.find_player(B).spy_role
        note(g, A, f"spy {B}")
        self.assertTrue(m.has_notice(A, f"{B} is a {trap_appearance}"))
        self.assertIn(trap_appearance, data.SPY_SPECIAL["trap"])
        # spent: can't use again
        note(g, A, f"spy {C}")
        self.assertTrue(m.has_notice(A, "Your day spy ability has been consumed"))

    def test_reveal(self):
        roles = ["idol", "yandere", "civilian", "civilian"]
        g, m, t = make_game(seed=23)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        note(g, A, "reveal")
        self.assertEqual(m.last_public(), f"{A} is revealed as idol!")
        note(g, A, "reveal")
        self.assertTrue(m.has_notice(A, "Your reveal ability has been consumed"))

    def test_upgrade_good(self):
        roles = ["sensei", "civilian", "yandere", "civilian"]
        g, m, t = make_game(seed=24)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        note(g, A, f"upgrade {B}")
        new_role = g.find_player(B).role
        self.assertIn(new_role, data.UPGRADES["civilian"])
        self.assertTrue(m.has_public(f"{B} has been upgraded!"))
        self.assertTrue(m.has_notice(B, f"You are {new_role}. "))
        for name, usage in data.role_abilities(new_role):
            if usage == "passive":
                continue
            self.assertTrue(m.has_notice(
                B, f"To use your {name} ability, run /notice YandereBot "
                   f"{data.ABILITIES[name]['command']}"), name)
        # spy role was rerolled for the new role
        self.assertEqual(g.find_player(B).spy_role,
                         data.roll_spy_role(new_role, random.Random(0))
                         if new_role not in data.SPY_SPECIAL
                         else g.find_player(B).spy_role)
        # sensei's upgrade was consumed
        note(g, A, f"upgrade {C}")
        self.assertTrue(m.has_notice(A, "Your upgrade ability has been consumed"))

    def test_upgrade_top_level_role_becomes_plus(self):
        roles = ["sensei", "hikikomori", "yandere", "civilian"]
        g, m, t = make_game(seed=25)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        note(g, A, f"upgrade {B}")
        self.assertEqual(g.find_player(B).role, "hikikomori+")
        self.assertIn("reveal", g.find_player(B).abilities)
        # can reveal immediately
        note(g, B, "reveal")
        self.assertEqual(m.last_public(), f"{B} is revealed as hikikomori+!")

    def test_upgrade_plus_role_blocked(self):
        roles = ["shisho", "hikikomori", "yandere", "civilian"]
        g, m, t = make_game(seed=26)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        note(g, A, f"upgrade {B}")
        self.assertEqual(g.find_player(B).role, "hikikomori+")
        # shisho's upgrade is once-per-day; finish day 1 first
        all_vote(g, n, n[3])  # lynch the civilian
        self.assertEqual(g.phase, game.NIGHT)
        note(g, n[2], "done")  # yandere passes the night
        note(g, n[1], "done")  # hikikomori+ hides nothing
        self.assertEqual(g.phase, game.DAY)
        note(g, A, f"upgrade {B}")
        self.assertTrue(m.has_notice(A, f"{B} is already at the top level"))

    def test_upgrade_evil_gone_ends_game(self):
        roles = ["shisho", "trap", "civilian", "civilian"]
        g, m, t = make_game(seed=27)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        g.rng = StubRNG(["baka ranger"])
        note(g, A, f"upgrade {B}")
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public(f"{B} has been upgraded!"))
        self.assertTrue(m.has_public("Congratulations! The last yandere has been defeated!"))
        self.assertTrue(m.has_public(f"baka ranger: {B}"))

    def test_upgrade_evil_to_evil_continues(self):
        roles = ["shisho", "yandere", "civilian", "civilian"]
        g, m, t = make_game(seed=28)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        g.rng = StubRNG(["yandere spy"])
        note(g, A, f"upgrade {B}")
        self.assertEqual(g.find_player(B).role, "yandere spy")
        self.assertEqual(g.state, game.IN_PROGRESS)

    def test_reveal_special_evil(self):
        roles = ["shisho", "yandere spy", "civilian", "civilian"]
        g, m, t = make_game(seed=29)
        n = begin_game(g, m, t, roles)
        A, B, C, D = n
        note(g, A, f"upgrade {B}")  # top-level evil -> yandere spy+
        self.assertEqual(g.find_player(B).role, "yandere spy+")
        note(g, B, "reveal")
        self.assertEqual(m.last_public(), f"{B} is revealed as spy+!")


# ---------------------------------------------------------------------------
# Ability errors
# ---------------------------------------------------------------------------
class TestAbilityErrors(unittest.TestCase):
    def setUp(self):
        self.g, self.m, self.t = make_game(seed=30)
        self.n = begin_game(self.g, self.m, self.t,
                            ["yandere", "civilian", "civilian", "civilian"])

    def test_wrong_phase(self):
        A, B, C, D = self.n
        note(self.g, A, f"kill {B}")  # yandere trying day
        self.assertEqual(self.m.notices[-1][1],
                         "You cannot use your night kill ability at day")
        g, m, t = make_game(seed=31)
        n = begin_game(g, m, t, ["samurai", "yandere", "civilian", "civilian"])
        no_lynch_day4(g, n)
        note(g, n[0], f"kill {n[1]}")  # samurai at night
        self.assertEqual(m.notices[-1][1], "You cannot use your day kill ability at night")
        g2, m2, t2 = make_game(seed=32)
        n2 = begin_game(g2, m2, t2, ["spy", "yandere", "civilian", "civilian"])
        note(g2, n2[0], f"spy {n2[1]}")
        self.assertEqual(m2.notices[-1][1], "You cannot use your night spy ability at day")
        # guard at day is a wrong phase; reveal is not a guardian ability at all
        g4, m4, t4 = make_game(seed=34)
        n4 = begin_game(g4, m4, t4, ["guardian", "yandere", "civilian", "civilian"])
        note(g4, n4[0], f"guard {n4[1]}")
        self.assertEqual(m4.notices[-1][1], "You cannot use your guard ability at day")
        note(g4, n4[0], "reveal")
        self.assertEqual(m4.notices[-1][1], "Your role doesn't have the reveal ability.")
        no_lynch_day4(g4, n4)
        note(g4, n4[0], "reveal")
        self.assertEqual(m4.notices[-1][1], "Your role doesn't have the reveal ability.")

    def test_no_such_ability(self):
        A, B, C, D = self.n
        note(self.g, B, f"kill {A}")
        self.assertEqual(self.m.notices[-1][1],
                         "Your role doesn't have the day kill ability.")
        no_lynch_day4(self.g, self.n)
        note(self.g, B, f"kill {A}")
        self.assertEqual(self.m.notices[-1][1],
                         "Your role doesn't have the night kill ability.")

    def test_consumed_once_ability(self):
        g, m, t = make_game(seed=35)
        n = begin_game(g, m, t, ["warrior", "yandere", "civilian", "civilian", "civilian"])
        A, B, C, D, E = n
        # day 1: tie
        vote(g, A, C); vote(g, B, C); vote(g, C, D); vote(g, D, E); vote(g, E, D)
        note(g, A, f"kill {B}")  # warrior's one-time kill on the yandere
        self.assertEqual(g.phase, game.NIGHT)  # yandere still pending
        note(g, B, f"kill {C}")  # yandere retaliates
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public("Congratulations! The last yandere has been defeated!"))

    def test_consumed_once_ability_surviving_game(self):
        g, m, t = make_game(seed=36)
        n = begin_game(g, m, t, ["warrior", "yandere", "civilian", "civilian", "civilian"])
        A, B, C, D, E = n
        # day 1: tie
        vote(g, A, C); vote(g, B, C); vote(g, C, D); vote(g, D, E); vote(g, E, D)
        note(g, A, f"kill {C}")  # one-time night kill used
        note(g, B, f"kill {E}")  # yandere kills Erin
        self.assertEqual(g.phase, game.DAY)
        self.assertFalse(g.find_player(C).alive)
        self.assertFalse(g.find_player(E).alive)
        # day 2: nobody lynched (A,B,D)
        vote(g, A, B); vote(g, B, D); vote(g, D, A)
        self.assertEqual(g.phase, game.NIGHT)
        note(g, A, f"kill {D}")
        self.assertEqual(m.notices[-1][1],
                         "Your night kill ability has been consumed and cannot be used anymore.")
        # finish night (B kills D) -> 1 evil vs 0 non-evil -> evil wins
        note(g, B, f"kill {D}")
        self.assertTrue(m.has_public("Game over! The yandere wins!"))

    def test_used_this_phase(self):
        g, m, t = make_game(seed=37)
        n = begin_game(g, m, t, ["shogun", "yandere", "civilian", "civilian"])
        A, B, C, D = n
        no_lynch_day4(g, n)
        note(g, A, f"kill {C}")
        note(g, A, f"kill {D}")
        self.assertEqual(m.notices[-1][1],
                         "Your night kill ability has already been used for this night "
                         "and cannot be used until the next night.")

    def test_self_target(self):
        A, B, C, D = self.n
        no_lynch_day4(self.g, self.n)
        note(self.g, A, f"kill {A}")
        self.assertEqual(self.m.notices[-1][1], "You cannot use an ability on yourself")

    def test_dead_target(self):
        roles = ["yandere", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=38)
        n = begin_game(g, m, t, roles)
        all_vote(g, n, n[3])  # lynch Dave
        self.assertEqual(g.phase, game.NIGHT)
        note(g, n[0], f"kill {n[3]}")
        self.assertEqual(m.notices[-1][1], f"{n[3]} is not a living player")

    def test_non_player_target(self):
        A, B, C, D = self.n
        no_lynch_day4(self.g, self.n)
        note(self.g, A, "kill Zed")
        self.assertEqual(self.m.notices[-1][1], "Zed is not a living player")

    def test_bad_format(self):
        A, B, C, D = self.n
        note(self.g, A, "kill")
        self.assertEqual(self.m.notices[-1][1], "Invalid command format.")
        note(self.g, A, "kill Bob Carol")
        self.assertEqual(self.m.notices[-1][1], "Invalid command format.")
        note(self.g, A, "hide now")
        self.assertEqual(self.m.notices[-1][1], "Invalid command format.")
        note(self.g, A, "hide")  # yandere has no hide ability
        self.assertEqual(self.m.notices[-1][1], "Your role doesn't have the hide ability.")

    def test_not_in_game(self):
        note(self.g, "Zed", "hide")
        self.assertEqual(self.m.notices[-1][1], "You are not in the game")

    def test_no_game(self):
        g, m, t = make_game()
        note(g, "Alice", "hide")
        self.assertEqual(m.notices[-1][1], "There's no game going on right now.")

    def test_dead_player_ability(self):
        roles = ["yandere", "civilian", "civilian", "civilian"]
        g, m, t = make_game(seed=39)
        n = begin_game(g, m, t, roles)
        all_vote(g, n, n[0])  # lynch the yandere -> game over
        self.assertEqual(g.state, game.IDLE)
        # use a different setup where a dead player exists mid-game
        g2, m2, t2 = make_game(seed=40)
        n2 = begin_game(g2, m2, t2, ["yandere", "tokokyohi", "civilian", "civilian"])
        all_vote(g2, n2, n2[1])  # lynch tokokyohi (good)
        self.assertEqual(g2.phase, game.NIGHT)
        note(g2, n2[1], "hide")
        self.assertEqual(m2.notices[-1][1], "You are not a living player.")
        note(g2, n2[0], f"kill {n2[2]}")


# ---------------------------------------------------------------------------
# Hurry
# ---------------------------------------------------------------------------
class TestHurry(unittest.TestCase):
    def test_hurry_day(self):
        g, m, t = make_game(seed=41)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        A, B, C, D = n
        g.on_public_command(A, "hurry")  # 1/4 < 50%
        self.assertFalse(m.has_public("People are getting impatient!"))
        g.on_public_command(B, "hurry")  # 2/4 = 50%
        self.assertEqual(m.last_public(),
                         f"People are getting impatient! You all have 1 minute to cast "
                         f"your vote before the day ends. We're still waiting on "
                         f"{A}, {B}, {C}, {D}")
        g.on_public_command(C, "hurry")  # no re-trigger
        self.assertEqual(len([x for x in m.publics if "impatient" in x]), 1)
        # 1 minute later the day ends with no votes
        fast_forward(t, 61)
        g.tick()
        self.assertTrue(m.has_public("No one was lynched."))
        self.assertEqual(g.phase, game.NIGHT)

    def test_hurry_day_waiting_list(self):
        g, m, t = make_game(seed=42)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        A, B, C, D = n
        vote(g, C, A)
        g.on_public_command(A, "hurry")
        g.on_public_command(B, "hurry")
        self.assertEqual(m.last_public(),
                         f"People are getting impatient! You all have 1 minute to cast "
                         f"your vote before the day ends. We're still waiting on "
                         f"{A}, {B}, {D}")

    def test_hurry_night(self):
        g, m, t = make_game(seed=43)
        n = begin_game(g, m, t, ["yandere", "guardian", "civilian", "civilian"])
        A, B, C, D = n
        no_lynch_day4(g, n)
        g.on_public_command(A, "hurry")
        g.on_public_command(B, "hurry")
        self.assertEqual(m.last_public(),
                         "People are getting impatient! The night roles have 1 minute "
                         "to make their decisions before the night ends.")
        self.assertTrue(m.has_notice(A, "I need a decision from you."))
        self.assertTrue(m.has_notice(B, "I need a decision from you."))
        self.assertTrue(m.has_notice(
            A, "To use your night kill ability, run /notice YandereBot kill <nick>"))
        self.assertTrue(m.has_notice(
            B, "To use your guard ability, run /notice YandereBot guard <nick>"))
        # no notice to players without night abilities
        self.assertFalse(m.has_notice(C, "I need a decision from you."))
        # night ends after 1 minute even without actions
        fast_forward(t, 61)
        g.tick()
        self.assertEqual(g.phase, game.DAY)

    def test_hurry_errors(self):
        g, m, t = make_game()
        g.on_public_command("Alice", "hurry")
        self.assertEqual(m.last_public(), "Alice: There's no game going on right now.")
        g2, m2, t2 = make_game(seed=44)
        begin_game(g2, m2, t2, ["yandere", "civilian", "civilian", "civilian"])
        g2.on_public_command("Zed", "hurry")
        self.assertEqual(m2.last_public(), "Zed: You are not in the game")

    def test_hurry_acknowledgements(self):
        g, m, t = make_game(seed=41)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        A, B, C, D = n
        g.on_public_command(A, "hurry")  # 1/4 < 50%: acknowledgement
        self.assertEqual(m.last_public(),
                         f"{A} has hurried. (1 more living player needs to "
                         f"hurry to end the phase in 1 minute.)")
        g.on_public_command(A, "hurry")  # same player again
        self.assertEqual(m.last_public(), f"{A}: You have already hurried.")
        g.on_public_command(B, "hurry")  # 2/4 = 50%: trigger
        self.assertTrue(m.last_public().startswith("People are getting impatient!"))
        g.on_public_command(C, "hurry")  # after the trigger
        self.assertEqual(m.last_public(), f"{C}: You have already hurried.")

    def test_hurry_acknowledgement_plural(self):
        g, m, t = make_game(seed=45)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian",
                                 "civilian", "civilian"])  # 5 players
        g.on_public_command(n[0], "hurry")  # 1/5: need 3 more
        self.assertEqual(m.last_public(),
                         f"{n[0]} has hurried. (2 more living players need "
                         f"to hurry to end the phase in 1 minute.)")


# ---------------------------------------------------------------------------
# Termination and role reveal at the end
# ---------------------------------------------------------------------------
class TestTerminate(unittest.TestCase):
    def test_terminate(self):
        g, m, t = make_game(seed=45)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        g.on_public_command("Zed", "terminate")  # anyone can
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public("Game over! The game has been forcefully terminated!"))
        # role list follows
        tail = m.publics[m.publics.index(
            "Game over! The game has been forcefully terminated!") + 1:]
        self.assertIn(f"yandere: {n[0]}", tail)
        self.assertIn(f"civilian: {n[1]}, {n[2]}, {n[3]}", tail)

    def test_terminate_no_game(self):
        g, m, t = make_game()
        g.on_public_command("Alice", "terminate")
        self.assertEqual(m.last_public(), "Alice: There's no game going on right now.")


# ---------------------------------------------------------------------------
# End of game / role list
# ---------------------------------------------------------------------------
class TestEndOfGame(unittest.TestCase):
    def test_end_role_list_groups(self):
        # (manual test with two evil roles) lynch both yanderes over two days
        g, m, t = make_game(seed=46)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "yandere", "civilian"])
        all_vote(g, n, n[0])  # day 1: lynch the first yandere
        self.assertEqual(g.phase, game.NIGHT)
        note(g, n[3], f"kill {n[1]}")  # second yandere kills Bob
        self.assertEqual(g.phase, game.DAY)
        all_vote(g, n, n[3])  # day 2: lynch the second yandere
        self.assertTrue(m.has_public("Congratulations! The last yandere has been defeated!"))
        tail = m.publics[m.publics.index(
            "Congratulations! The last yandere has been defeated!") + 1:]
        # both yanderes grouped together (alive or not)
        self.assertIn(f"yandere: {n[0]}, {n[3]}", tail)
        self.assertIn(f"civilian: {n[1]}, {n[2]}, {n[4]}", tail)

    def test_evil_wins_by_kills(self):
        # 4 players: 1 evil, 3 good. Yandere kills 2 good over 2 nights
        # while good players kill nothing -> 1 evil >= 1 non-evil.
        g, m, t = make_game(seed=47)
        n = begin_game(g, m, t, ["yandere", "civilian", "civilian", "civilian"])
        A, B, C, D = n
        no_lynch_day4(g, n)
        note(g, A, f"kill {B}")
        self.assertEqual(g.phase, game.DAY)
        # day 2: A,C,D -> lynch nobody: A->C, C->D, D->C -> C:2/3 -> lynch C
        vote(g, A, C); vote(g, C, D); vote(g, D, C)
        self.assertTrue(m.has_public(f"You lynch {C}, and it turns out {C} was NOT a yandere!"))
        # night 2: A kills D -> 1 evil vs 0 non-evil -> evil wins
        # (the game actually ends at the day-2 lynch, when 1 evil vs
        # 1 non-evil remain; the "kill D" below is ignored, no game on)
        note(g, A, f"kill {D}")
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public("Game over! The yandere wins!"))

    def test_night_deaths_announced_when_game_ends(self):
        # 4 players: the yandere kills a civilian while the guardian
        # guards the yandere (and dies). 1 evil vs 1 non-evil remains
        # -> evil wins at the end of the night, and both of the night's
        # deaths are announced after the victory message.
        g, m, t = make_game(seed=53)
        n = begin_game(g, m, t, ["yandere", "guardian", "civilian", "civilian"])
        A, B, C, D = n
        no_lynch_day4(g, n)
        note(g, A, f"kill {C}")
        note(g, B, f"guard {A}")
        self.assertEqual(g.state, game.IDLE)
        self.assertTrue(m.has_public("Game over! The yandere wins!"))
        self.assertTrue(m.has_public("Morning comes with the stench of death."))
        tail = m.publics[m.publics.index("Game over! The yandere wins!") - 2: m.publics.index("Game over! The yandere wins!")]
        self.assertIn(f"{C}, who is NOT a yandere", " ".join(tail))
        self.assertIn(f"{B}, who is NOT a yandere", " ".join(tail))


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
class TestMessages(unittest.TestCase):
    def test_intro_message_all_templates(self):
        class PickRNG:
            def __init__(self, name_idx, tpl_idx, mur_idx, work_idx, weap_idx):
                self.name_idx = name_idx
                self.tpl_idx = tpl_idx
                self.mur_idx = mur_idx
                self.work_idx = work_idx
                self.weap_idx = weap_idx

            def choice(self, seq):
                if seq is data.INTRO_NAMES:
                    return data.INTRO_NAMES[self.name_idx]
                if seq is data.INTRO_TEMPLATES:
                    return data.INTRO_TEMPLATES[self.tpl_idx]
                if seq is data.MURDER_MESSAGES:
                    return data.MURDER_MESSAGES[self.mur_idx]
                if seq is data.WEAPONS:
                    return data.WEAPONS[self.weap_idx]
                if seq is data.WORK_OF_YANDERE:
                    return data.WORK_OF_YANDERE[self.work_idx]
                return seq[0]

        for tpl_idx in range(len(data.INTRO_TEMPLATES)):
            tpl = data.INTRO_TEMPLATES[tpl_idx]
            for name_idx in range(len(data.INTRO_NAMES)):
                rng = PickRNG(name_idx, tpl_idx, 0, 0, 0)
                msg = data.make_intro_message(rng)
                self.assertNotIn("<", msg, msg)
                name, gender = data.INTRO_NAMES[name_idx]
                self.assertIn(name, msg, msg)
                male = gender == "male"
                # only check pronouns the template actually contains
                if "<his/her>" in tpl:
                    self.assertRegex(msg, r"\bhis\b" if male else r"\bher\b")
                if "<him/her>" in tpl:
                    self.assertRegex(msg, r"\bhim\b" if male else r"\bher\b")
                if "<he/she>" in tpl or "<He/She>" in tpl:
                    self.assertRegex(msg, r"\bhe\b" if male else r"\bshe\b")

    def test_death_message_format(self):
        g, m, t = make_game(seed=48)
        p_good = game.Player("Alice")
        p_good.assign_role("civilian", random.Random(1))
        p_evil = game.Player("Bob")
        p_evil.assign_role("yandere", random.Random(1))
        d_good = g.death_message(p_good)
        d_evil = g.death_message(p_evil)
        self.assertRegex(d_good, r"^Alice, who is NOT a yandere, .+\.$")
        self.assertRegex(d_evil, r"^Bob, who is a yandere, .+\.$")
        for d in (d_good, d_evil):
            body = d.split(", who is", 1)[1].split(" ", 2)[2]
            self.assertTrue(any(w in d for w in data.WEAPONS), d)

    def test_lynch_and_death_alignment_neutral(self):
        g, m, t = make_game(seed=49)
        p = game.Player("Erin")
        p.assign_role("myth", random.Random(1))
        self.assertIn("who is NOT a yandere", g.death_message(p))


# ---------------------------------------------------------------------------
# Phase ability notifications
# ---------------------------------------------------------------------------
class TestPhaseNotices(unittest.TestCase):
    def test_day_notices_at_day_start(self):
        roles = ["ronin", "yandere", "civilian", "civilian"]
        g, m, t = make_game(seed=50)
        n = begin_game(g, m, t, roles)
        no_lynch_day4(g, n)
        note(g, n[1], f"kill {n[2]}")
        self.assertEqual(g.phase, game.DAY)
        # ronin (day kill, once, unspent) gets reminded at day start
        self.assertTrue(m.has_notice(
            n[0], "To use your day kill ability, run /notice YandereBot kill <nick>"))
        # yandere is dead; no night notice should have been sent to the civilians
        self.assertFalse(m.has_notice(n[2], "I need a decision"))

    def test_night_notices(self):
        roles = ["yandere", "guardian", "civilian", "civilian"]
        g, m, t = make_game(seed=51)
        n = begin_game(g, m, t, roles)
        no_lynch_day4(g, n)
        self.assertTrue(m.has_notice(
            n[0], "To use your night kill ability, run /notice YandereBot kill <nick>"))
        self.assertTrue(m.has_notice(
            n[1], "To use your guard ability, run /notice YandereBot guard <nick>"))
        self.assertFalse(m.has_notice(n[2], "To use your"))


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
class TestConfig(unittest.TestCase):
    def test_load(self):
        import tempfile
        from yandere_bot.config import load_config, ConfigError

        content = """
[yandere]
server = 127.0.0.1:7777
channel = testchan
nick = MyBot
command-prefix = ?
password = pw
"""
        with tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False) as fh:
            fh.write(content)
            path = fh.name
        try:
            cfg = load_config(path)
            self.assertEqual(cfg["host"], "127.0.0.1")
            self.assertEqual(cfg["port"], 7777)
            self.assertEqual(cfg["channel"], "#testchan")
            self.assertEqual(cfg["nick"], "MyBot")
            self.assertEqual(cfg["command_prefix"], "?")
            self.assertEqual(cfg["password"], "pw")
        finally:
            os.unlink(path)

    def test_default_port(self):
        from yandere_bot.config import parse_server
        self.assertEqual(parse_server("irc.example.com"), ("irc.example.com", 6667))

    def test_bad_prefix(self):
        import tempfile
        from yandere_bot.config import load_config, ConfigError
        content = """
[yandere]
server = 127.0.0.1:6667
channel = #x
nick = B
command-prefix = !!
"""
        with tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False) as fh:
            fh.write(content)
            path = fh.name
        try:
            with self.assertRaises(ConfigError):
                load_config(path)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
