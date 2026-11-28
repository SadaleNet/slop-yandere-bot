"""Yandere game logic.

This module is deliberately independent of IRC so it can be unit tested
with a fake messenger and a fake clock. The IRC layer (irc.py / main.py)
translates IRC traffic into the events below:

  * user_joined_channel(nick) / user_left_channel(nick)
  * set_channel_users({lower_nick: canonical_nick})
  * on_public_command(nick, payload)   # text after the command prefix
  * on_private_message(nick, text)     # /notice to the bot
  * tick()                             # called periodically; fires deadlines
"""

import math
import random
import time

from . import data

IDLE = "idle"
JOINING = "joining-window"
IN_PROGRESS = "in-progress"

DAY = "day"
NIGHT = "night"

USAGE_ONCE = "once"
USAGE_MULTIPLE = "multiple"
USAGE_PASSIVE = "passive"

MIN_PLAYERS = 4
DEFAULT_WINDOW_TIMEOUT = 60
DEFAULT_DAY_TIMEOUT = 15 * 60
DEFAULT_NIGHT_TIMEOUT = 5 * 60
DEFAULT_HURRY_TIMEOUT = 60


class Ability:
    __slots__ = ("name", "usage", "spent", "used_this_phase")

    def __init__(self, name, usage):
        self.name = name
        self.usage = usage
        self.spent = False            # "once" abilities: used up for the game
        self.used_this_phase = False  # used already during the current phase

    def available(self):
        if self.usage == USAGE_PASSIVE:
            return True
        if self.usage == USAGE_ONCE and self.spent:
            return False
        if self.used_this_phase:
            return False
        return True

    def reset_phase(self):
        self.used_this_phase = False


class Player:
    def __init__(self, nick):
        self.nick = nick
        self.role = None
        self.alignment = None
        self.spy_role = None
        self.abilities = {}
        self.alive = True
        self.vote = None          # None = undecided | "abstain" | target nick
        self.done = False         # said "done" for the current night
        self.hurried = False      # hurried during the current phase
        self.night_action = None  # (ability, target_nick or None)

    def assign_role(self, role, rng):
        self.role = role
        self.alignment = data.role_info(role)[0]
        self.abilities = {name: Ability(name, usage)
                          for name, usage in data.role_abilities(role)}
        self.spy_role = data.roll_spy_role(role, rng)

    def reset_phase(self):
        self.vote = None
        self.done = False
        self.hurried = False
        self.night_action = None
        for ability in self.abilities.values():
            ability.reset_phase()

    def has_ability(self, name):
        return name in self.abilities

    def active_abilities(self, phase):
        """Active (non-passive) abilities usable in the given phase."""
        return [a for a in self.abilities.values()
                if a.usage != USAGE_PASSIVE and data.ABILITIES[a.name]["phase"] == phase]

    def usable_abilities(self, phase):
        """Active abilities in the given phase that can be used right now."""
        return [a for a in self.active_abilities(phase) if a.available()]


class Game:
    def __init__(self, messenger, rng=None, now=None, prefix="!",
                 bot_nick="YandereBot", min_players=MIN_PLAYERS,
                 window_timeout=DEFAULT_WINDOW_TIMEOUT,
                 day_timeout=DEFAULT_DAY_TIMEOUT,
                 night_timeout=DEFAULT_NIGHT_TIMEOUT,
                 hurry_timeout=DEFAULT_HURRY_TIMEOUT):
        self.m = messenger
        self.rng = rng if rng is not None else random.SystemRandom()
        self.now = now if now is not None else time.monotonic
        self.prefix = prefix
        self.bot_nick = bot_nick
        self.min_players = min_players
        self.window_timeout = window_timeout
        self.day_timeout = day_timeout
        self.night_timeout = night_timeout
        self.hurry_timeout = hurry_timeout

        self.state = IDLE
        self.phase = None            # DAY | NIGHT while in progress
        self.players = []            # Player, in join order
        self.channel_users = {}      # lowercased nick -> canonical nick
        self.window = 0              # joining window number (1 or 2)
        self.hurry_triggered = False
        self.night_deaths = []       # players to announce on the morning
        self.deadline = None
        self.deadline_gen = 0

    # ------------------------------------------------------------------
    # Channel / user tracking
    # ------------------------------------------------------------------
    def set_channel_users(self, canonical_nicks):
        self.channel_users = {n.lower(): n for n in canonical_nicks}

    def user_joined_channel(self, nick):
        self.channel_users[nick.lower()] = nick

    def user_left_channel(self, nick):
        # Per spec the bot assumes players never leave mid-game; we only
        # update the channel user list used by the "nicks" command.
        self.channel_users.pop(nick.lower(), None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def find_player(self, nick):
        low = nick.lower()
        for p in self.players:
            if p.nick.lower() == low:
                return p
        return None

    def living(self):
        return [p for p in self.players if p.alive]

    def count_alignment(self, alignment, alive_only=True):
        return sum(1 for p in self.players
                   if p.alignment == alignment and (p.alive or not alive_only))

    def set_deadline(self, seconds):
        self.deadline = self.now() + seconds
        self.deadline_gen += 1

    def clear_deadline(self):
        self.deadline = None
        self.deadline_gen += 1

    def players_line(self):
        return "Current players: " + ", ".join(p.nick for p in self.living())

    def public(self, text):
        self.m.public(text)

    def err(self, nick, message):
        # Error messages for public commands are prefixed with "<nick>: "
        self.m.public(f"{nick}: {message}")

    def notice(self, nick, message):
        self.m.notice(nick, message)

    def ability_notice(self, name):
        return (f"To use your {name} ability, run /notice "
                f"{self.bot_nick} {data.ABILITIES[name]['command']}")

    def ability_done_notice(self):
        return (f"To decide not to use any further night ability, "
                f"run /notice {self.bot_nick} done")

    def help_public(self):
        p = self.prefix
        return (f"Public commands: {p}nicks, {p}start, {p}join, {p}y, "
                f"{p}vote <nick>, {p}abstain, {p}hurry, {p}terminate, {p}help")

    def help_private(self):
        return ("Private commands: done, kill <nick>, spy <nick>, "
                "guard <nick>, hide, stalk <nick>, snoop <nick>, "
                "upgrade <nick>, reveal, help")

    def role_notice(self, player):
        message = data.role_info(player.role)[2]
        text = f"You are {player.role}. {message}"
        abilities = data.role_abilities(player.role)
        if abilities:
            names = ", ".join(name for name, _ in abilities)
            text += f" Abilities: {names}."
        return text

    def death_message(self, player):
        murder = data.roll_murder_message(self.rng)
        if player.alignment == data.ALIGNMENT_EVIL:
            return f"{player.nick}, who is a yandere, {murder}."
        return f"{player.nick}, who is NOT a yandere, {murder}."

    def reveal_name(self, player):
        return data.reveal_name(player.role)

    # ------------------------------------------------------------------
    # Role assignment
    # ------------------------------------------------------------------
    def assign_roles(self):
        """Pick roles for all players: exactly one evil, maybe one neutral,
        the rest good with a total ability score between 0.5*N and N.

        Good/neutral roles are picked with a 50% chance of a no-ability
        role; evil roles with a day kill are excluded from games with
        fewer than 5 players."""
        total = len(self.players)
        evil = self.rng.choice(data.evil_role_candidates(total))
        neutral = None
        if total >= 5 and self.rng.random() < 0.5:
            neutral = self.pick_biased_role(
                data.NEUTRAL_ROLES_NO_ABILITY, data.NEUTRAL_ROLES_WITH_ABILITY)
        good_count = total - 1 - (1 if neutral else 0)
        good_roles = self.roll_good_roles(good_count, total)
        roles = [evil] + good_roles
        if neutral:
            roles.append(neutral)
        self.rng.shuffle(roles)
        return roles

    def pick_biased_role(self, no_ability_pool, with_ability_pool):
        """Pick a random role: 50% chance of one with no abilities,
        50% chance of one with at least one ability."""
        def pick(pool):
            return self.rng.choice(pool) if pool else None

        if self.rng.random() < 0.5:
            return pick(no_ability_pool) or pick(with_ability_pool)
        return pick(with_ability_pool) or pick(no_ability_pool)

    def roll_good_roles(self, count, total):
        lo = math.ceil(total * 0.5)
        hi = total
        for _ in range(200):
            roles = [self.pick_biased_role(data.GOOD_ROLES_NO_ABILITY,
                                           data.GOOD_ROLES_WITH_ABILITY)
                     for _ in range(count)]
            score = sum(data.ability_score(r) for r in roles)
            if lo <= score <= hi:
                return roles
        # Deterministic repair (rarely needed): adjust scores up/down.
        roles = [self.pick_biased_role(data.GOOD_ROLES_NO_ABILITY,
                                       data.GOOD_ROLES_WITH_ABILITY)
                 for _ in range(count)]
        score = sum(data.ability_score(r) for r in roles)
        while score < lo:
            idx = self.rng.randrange(count)
            if data.ability_score(roles[idx]) >= 2:
                continue
            new_role = self.rng.choice(
                [r for r in data.GOOD_ROLES
                 if data.ability_score(r) > data.ability_score(roles[idx])])
            score += data.ability_score(new_role) - data.ability_score(roles[idx])
            roles[idx] = new_role
        while score > hi:
            idx = self.rng.randrange(count)
            if data.ability_score(roles[idx]) <= 0:
                continue
            new_role = self.rng.choice(
                [r for r in data.GOOD_ROLES
                 if data.ability_score(r) < data.ability_score(roles[idx])])
            score += data.ability_score(new_role) - data.ability_score(roles[idx])
            roles[idx] = new_role
        return roles

    # ------------------------------------------------------------------
    # Deadline handling
    # ------------------------------------------------------------------
    def tick(self):
        if self.deadline is None or self.now() < self.deadline:
            return
        self.deadline = None
        if self.state == JOINING:
            self.joining_timeout()
        elif self.state == IN_PROGRESS:
            if self.phase == DAY:
                self.end_day()
            elif self.phase == NIGHT:
                self.end_night()

    # ------------------------------------------------------------------
    # Public commands
    # ------------------------------------------------------------------
    def on_public_command(self, nick, payload):
        parts = payload.split()
        if not parts:
            return
        command = parts[0].lower()
        args = parts[1:]
        if command == "nicks":
            self.cmd_nicks()
        elif command in ("start", "join", "y"):
            self.cmd_start(nick)
        elif command == "hurry":
            self.cmd_hurry(nick)
        elif command == "vote":
            self.cmd_vote(nick, args)
        elif command == "abstain":
            self.cmd_abstain(nick)
        elif command == "terminate":
            self.cmd_terminate(nick)
        elif command == "help":
            self.public(self.help_public())
        else:
            self.err(nick, f"Unknown command. Use {self.prefix}help.")

    def cmd_nicks(self):
        others = [n for n in self.channel_users.values()
                  if n.lower() != self.bot_nick.lower()]
        if not others:
            self.public(f"A Yandere game is starting! Use {self.prefix}start to join.")
            return
        highlights = " ".join(f"@{n}" for n in others)
        self.public(f"{highlights} A Yandere game is starting! "
                    f"Use {self.prefix}start to join!")

    def cmd_start(self, nick):
        if self.state == IN_PROGRESS:
            self.err(nick, "There's already an on-going game.")
            return
        if self.state == IDLE:
            self.state = JOINING
            self.window = 1
            self.players = [Player(nick)]
            self.set_deadline(self.window_timeout)
            self.public(
                f"A Yandere game is starting! Use {self.prefix}start "
                f"(or {self.prefix}join / {self.prefix}y) to join. "
                f"You have {self.window_timeout} seconds.")
            return
        # joining-window: the issuer joins the game
        if self.find_player(nick) is None:
            self.players.append(Player(nick))
            self.public(f"{nick} has joined the game! "
                        f"({len(self.players)} players so far)")
        else:
            self.err(nick, "You have already joined the game.")

    def cmd_hurry(self, nick):
        if self.state == IDLE:
            self.err(nick, "There's no game going on right now.")
            return
        elif self.state == JOINING:
            self.set_deadline(0)
            return
        player = self.find_player(nick)
        if player is None:
            self.err(nick, "You are not in the game")
            return
        if not player.alive:
            self.err(nick, "You are not a living player.")
            return
        if self.hurry_triggered or player.hurried:
            self.err(nick, "You have already hurried.")
            return
        player.hurried = True
        living = self.living()
        hurriers = sum(1 for p in living if p.hurried)
        if 2 * hurriers >= len(living):
            self.hurry_triggered = True
            self.set_deadline(self.hurry_timeout)
            if self.phase == DAY:
                undecided = [p.nick for p in living if p.vote is None]
                message = ("People are getting impatient! You all have 1 minute "
                           "to cast your vote before the day ends.")
                if undecided:
                    message += " We're still waiting on " + ", ".join(undecided)
                self.public(message)
            else:
                self.public("People are getting impatient! The night roles have "
                            "1 minute to make their decisions before the night ends.")
                for p in living:
                    if p.done or p.night_action is not None:
                        continue
                    if p.usable_abilities(NIGHT):
                        self.notice(p.nick, "I need a decision from you.")
                        for ability in p.usable_abilities(NIGHT):
                            self.notice(p.nick, self.ability_notice(ability.name))
                        self.notice(p.nick, self.ability_done_notice())
        else:
            remaining = math.ceil(len(living) / 2) - hurriers
            if remaining == 1:
                phrase = "1 more living player needs to hurry"
            else:
                phrase = (f"{remaining} more living players need to hurry")
            self.public(f"{nick} has hurried. ({phrase} to end the phase "
                        f"in 1 minute.)")

    def cmd_vote(self, nick, args):
        if self.state != IN_PROGRESS:
            self.err(nick, "There's no game going on right now.")
            return
        player = self.find_player(nick)
        if player is None:
            self.err(nick, "You are not in the game")
            return
        if not player.alive:
            self.err(nick, "You are not a living player.")
            return
        if self.phase == NIGHT:
            self.err(nick, "You cannot vote at night.")
            return
        if len(args) != 1:
            self.err(nick, "Invalid command format.")
            return
        target = self.find_player(args[0])
        if target is None or not target.alive:
            self.err(nick, f"The {args[0]} you've specified is not a living player.")
            return
        player.vote = target.nick
        self.public(f"{player.nick} has voted for {target.nick}. {self.vote_stats()}")
        self.check_day_end()

    def cmd_abstain(self, nick):
        if self.state != IN_PROGRESS:
            self.err(nick, "There's no game going on right now.")
            return
        player = self.find_player(nick)
        if player is None:
            self.err(nick, "You are not in the game")
            return
        if not player.alive:
            self.err(nick, "You are not a living player.")
            return
        if self.phase == NIGHT:
            self.err(nick, "You cannot vote at night.")
            return
        player.vote = "abstain"
        self.public(f"{player.nick} had voted to abstain. {self.vote_stats()}")
        self.check_day_end()

    def cmd_terminate(self, nick):
        if self.state != IN_PROGRESS:
            self.err(nick, "There's no game going on right now.")
            return
        self.end_game("terminated")

    # ------------------------------------------------------------------
    # Voting
    # ------------------------------------------------------------------
    def vote_stats(self):
        parts = []
        for p in self.players:
            if not p.alive:
                continue
            count = sum(1 for q in self.living() if q.vote == p.nick)
            if count:
                parts.append(f"{p.nick}: {count}")
        abstain = sum(1 for q in self.living() if q.vote == "abstain")
        if abstain:
            parts.append(f"Abstain: {abstain}")
        undecided = sum(1 for q in self.living() if q.vote is None)
        if undecided:
            parts.append(f"Undecided: {undecided}")
        return ", ".join(parts)

    def check_day_end(self):
        if self.state != IN_PROGRESS or self.phase != DAY:
            return
        if all(p.vote is not None for p in self.living()):
            self.end_day()

    def end_day(self):
        living = self.living()
        counts = {}
        for q in living:
            if q.vote and q.vote != "abstain":
                counts[q.vote] = counts.get(q.vote, 0) + 1
        lynched = None
        if counts:
            top = max(counts.values())
            top_nicks = [n for n, c in counts.items() if c == top]
            if len(top_nicks) == 1 and 2 * top >= len(living):
                lynched = self.find_player(top_nicks[0])
        if lynched is not None:
            lynched.alive = False
            if lynched.alignment == data.ALIGNMENT_EVIL:
                self.public(f"You lynch {lynched.nick}, and it turns out "
                            f"{lynched.nick} was a yandere!")
            else:
                self.public(f"You lynch {lynched.nick}, and it turns out "
                            f"{lynched.nick} was NOT a yandere!")
        else:
            self.public("No one was lynched.")
        if self.check_game_end():
            return
        self.start_night()

    # ------------------------------------------------------------------
    # Game start (end of joining window)
    # ------------------------------------------------------------------
    def joining_timeout(self):
        if len(self.players) >= self.min_players:
            self.start_game()
            return
        if self.window == 1:
            self.window = 2
            self.set_deadline(self.window_timeout)
            self.public(f"Not enough players yet. {self.window_timeout} "
                        f"more seconds to join!")
            return
        self.public("There aren't enough players to start the game.")
        self.state = IDLE
        self.players = []
        self.window = 0

    def start_game(self):
        self.state = IN_PROGRESS
        self.phase = DAY
        roles = self.assign_roles()
        for player, role in zip(self.players, roles):
            player.assign_role(role, self.rng)

        self.public(data.make_intro_message(self.rng))
        self.public(f"This game has {self.count_alignment(data.ALIGNMENT_EVIL)} "
                    f"yandere(s). It's your job to determine the yanderes.")
        self.public("This game starts at DAY. Discuss.")
        self.public("The day ends as soon as everyone had casted their vote. "
                    "If you have any day abilities, use them before voting.")
        self.public(self.players_line())

        for player in self.players:
            self.notice(player.nick, self.role_notice(player))
            for name, usage in data.role_abilities(player.role):
                if usage != USAGE_PASSIVE:
                    self.notice(player.nick, self.ability_notice(name))

        self.hurry_triggered = False
        self.night_deaths = []
        self.set_deadline(self.day_timeout)

    # Test hook (and handy for manual play): start with explicit roles.
    def manual_start(self, roles):
        assert self.state == JOINING and len(roles) == len(self.players)
        self.state = IN_PROGRESS
        self.phase = DAY
        for player, role in zip(self.players, roles):
            player.assign_role(role, self.rng)
        self.hurry_triggered = False
        self.night_deaths = []
        self.set_deadline(self.day_timeout)

    # ------------------------------------------------------------------
    # Phase transitions
    # ------------------------------------------------------------------
    def start_night(self):
        self.phase = NIGHT
        for p in self.players:
            p.reset_phase()
        self.hurry_triggered = False
        self.night_deaths = []
        self.public(self.players_line())
        self.public("Night time falls. If you have a night role, send this bot "
                    "your action via /notice")
        for p in self.living():
            for ability in p.usable_abilities(NIGHT):
                self.notice(p.nick, self.ability_notice(ability.name))
            if p.usable_abilities(NIGHT):
                self.notice(p.nick, self.ability_done_notice())
        self.set_deadline(self.night_timeout)
        if not self.night_pending():
            # No living player has a usable night ability, so the night
            # is already over ("if all roles with usable night ability
            # had performed their action, the night ends").
            self.end_night()

    def start_day(self):
        self.public("The day ends as soon as everyone had casted their vote. "
                    "If you have any day abilities, use them before voting.")
        self.phase = DAY
        for p in self.players:
            p.reset_phase()
        self.hurry_triggered = False
        self.public(self.players_line())
        for p in self.living():
            for ability in p.usable_abilities(DAY):
                self.notice(p.nick, self.ability_notice(ability.name))
        self.set_deadline(self.day_timeout)

    # ------------------------------------------------------------------
    # Night
    # ------------------------------------------------------------------
    def night_pending(self):
        """True while some living player still has an unspent, unacted,
        undone night ability."""
        for p in self.living():
            if p.done or p.night_action is not None:
                continue
            if p.usable_abilities(NIGHT):
                return True
        return False

    def end_night(self):
        deaths = self.resolve_night()
        for p in deaths:
            p.alive = False
            self.night_deaths.append(p)
        self.send_night_reports()
        if self.night_deaths:
            self.announce_night_deaths(self.night_deaths)
            self.night_deaths = []
        else:
            self.public("The dawn comes, and it seems everyone survived the night.")
        if self.check_game_end():
            # The game ended at the end of the night: the day never
            # starts
            return
        self.start_day()

    def announce_night_deaths(self, deaths):
        if deaths:
            self.public("Morning comes with the stench of death.")
            for p in deaths:
                self.public(self.death_message(p))

    def resolve_night(self):
        kills, guards, hiders = [], [], set()
        for p in self.living():
            action = p.night_action
            if action is None:
                continue
            name, target_nick = action
            if name == "night kill":
                kills.append((p, self.find_player(target_nick)))
            elif name == "guard":
                guards.append((p, self.find_player(target_nick)))
            elif name == "hide":
                hiders.add(p)

        dead = set()
        guarded = {t.nick for _, t in guards}
        # Guarding an evil role kills the guarder (unless guard-safe).
        for guarder, target in guards:
            if target.alignment == data.ALIGNMENT_EVIL:
                if "guard-safe" not in target.abilities:
                    dead.add(guarder)
        # Night kills, unless the target is guarded or hidden.
        for _, target in kills:
            if target.nick in guarded:
                continue
            if target in hiders:
                continue
            dead.add(target)
        return [p for p in self.players if p in dead]

    def send_night_reports(self):
        for p in self.players:
            if not p.alive:
                continue
            action = p.night_action
            if action is None:
                continue
            name, target_nick = action
            if target_nick is None:  # e.g. hide
                continue
            target = self.find_player(target_nick)
            if name == "night spy":
                self.notice(p.nick, f"{target.nick} is a {target.spy_role}")
            elif name == "snoop":
                if target.alignment == data.ALIGNMENT_EVIL:
                    self.notice(p.nick, f"{target.nick} is evil.")
                else:
                    self.notice(p.nick, f"{target.nick} is not evil.")
            elif name == "stalk":
                if target.night_action is not None and target.night_action[1] is not None:
                    self.notice(p.nick,
                                f"{target.nick} had visited {target.night_action[1]} last night")
                else:
                    self.notice(p.nick, f"{target.nick} did not visit anyone.")

    # ------------------------------------------------------------------
    # Private commands (abilities + done)
    # ------------------------------------------------------------------
    def on_private_message(self, nick, text):
        # Private commands don't require the command prefix, but accept it.
        text = text.strip()
        if text.startswith(self.prefix):
            text = text[len(self.prefix):]
        parts = text.split()
        if not parts:
            return
        word = parts[0].lower()
        args = parts[1:]
        if word == "done":
            self.cmd_done(nick)
            return
        if word == "help":
            self.notice(nick, self.help_private())
            return
        if word in ("vote", "abstain"):
            if self.state != IN_PROGRESS:
                self.notice(nick, "There's no game going on right now.")
            else:
                self.notice(
                    nick, f"Voting is only available in the public channel: "
                          f"use {self.prefix}vote <nick> or {self.prefix}abstain.")
            return
        if word not in data.COMMAND_ABILITIES:
            if self.state != IN_PROGRESS:
                self.notice(nick, "There's no game going on right now.")
            else:
                self.notice(nick, "Unknown command. Send 'help' to see "
                                  "the private commands.")
            return
        self.cmd_ability(nick, word, args)

    def cmd_done(self, nick):
        if self.state != IN_PROGRESS:
            self.notice(nick, "There's no game going on right now.")
            return
        player = self.find_player(nick)
        if player is None:
            self.notice(nick, "You are not in the game")
            return
        if not player.alive:
            self.notice(nick, "You are not a living player.")
            return
        if self.phase == DAY:
            self.notice(nick, "The done command can only be used at night.")
            return
        player.done = True
        self.notice(nick, "Understood, you will do nothing else this night.")
        if not self.night_pending():
            self.end_night()

    def resolve_ability(self, player, word, phase):
        """Pick which of the candidate abilities for a command word the
        player has; default to the phase-mapped one for error messages.
        Candidates matching the current phase take precedence (a role with
        both a day and a night variant of an ability, like the yandere
        ronin, uses the one belonging to the current phase)."""
        candidates = data.COMMAND_ABILITIES[word]
        ordered = sorted(candidates,
                         key=lambda c: 0 if data.ABILITIES[c]["phase"] == phase else 1)
        for candidate in ordered:
            if player.has_ability(candidate):
                return candidate
        return data.ability_for_command(word, phase)

    def cmd_ability(self, nick, word, args):
        if self.state != IN_PROGRESS:
            self.notice(nick, "There's no game going on right now.")
            return
        player = self.find_player(nick)
        if player is None:
            self.notice(nick, "You are not in the game")
            return
        if not player.alive:
            self.notice(nick, "You are not a living player.")
            return
        if len(args) != data.COMMAND_ARITY[word]:
            self.notice(nick, "Invalid command format.")
            return
        ability_name = self.resolve_ability(player, word, self.phase)
        if not player.has_ability(ability_name):
            self.notice(nick, f"Your role doesn't have the {ability_name} ability.")
            return
        ability = player.abilities[ability_name]
        if data.ABILITIES[ability_name]["phase"] != self.phase:
            self.notice(nick,
                        f"You cannot use your {ability_name} ability at {self.phase}")
            return
        if ability.usage == USAGE_ONCE and ability.spent:
            self.notice(nick, f"Your {ability_name} ability has been consumed "
                              f"and cannot be used anymore.")
            return
        if ability.used_this_phase:
            self.notice(nick, f"Your {ability_name} ability has already been used "
                              f"for this {self.phase} and cannot be used until "
                              f"the next {self.phase}.")
            return

        target = None
        if data.ABILITIES[ability_name]["target"]:
            target = self.find_player(args[0])
            if target is None or not target.alive:
                self.notice(nick, f"{args[0]} is not a living player")
                return
            if target is player:
                self.notice(nick, "You cannot use an ability on yourself")
                return

        # Consume the ability and act.
        if ability.usage == USAGE_ONCE:
            ability.spent = True
        ability.used_this_phase = True
        self.execute_ability(player, ability_name, target)

    def execute_ability(self, player, name, target):
        if name in ("hide", "guard", "night kill", "night spy", "stalk", "snoop"):
            target_nick = target.nick if target is not None else None
            player.night_action = (name, target_nick)
            if name == "hide":
                self.notice(player.nick,
                            "You will be hidden from night killers this night.")
            else:
                self.notice(player.nick,
                            f"Your {name} on {target.nick} will be executed "
                            f"at the end of the night.")
            if self.phase == NIGHT and not self.night_pending():
                self.end_night()
        elif name == "day kill":
            self.do_day_kill(player, target)
        elif name == "day spy":
            self.notice(player.nick, f"{target.nick} is a {target.spy_role}")
        elif name == "reveal":
            self.public(f"{player.nick} is revealed as {self.reveal_name(player)}!")
        elif name == "upgrade":
            self.do_upgrade(player, target)

    # ------------------------------------------------------------------
    # Day abilities
    # ------------------------------------------------------------------
    def do_day_kill(self, killer, victim):
        victim.alive = False
        self.public(self.death_message(victim))
        self.public(self.players_line())
        for p in self.players:
            if p.alive and p.vote == victim.nick:
                p.vote = None
        self.check_game_end()

    def do_upgrade(self, upgrader, target):
        if target.role.endswith("+"):
            self.notice(upgrader.nick,
                        f"{target.nick} is already at the top level and "
                        f"cannot be upgraded.")
            return
        base = target.role
        if base in data.UPGRADES:
            new_role = self.rng.choice(data.UPGRADES[base])
        else:
            new_role = base + "+"
        target.assign_role(new_role, self.rng)
        self.public(f"{target.nick} has been upgraded!")
        self.notice(target.nick, "You have been upgraded! "
                    "Here's information of your new role:")
        self.notice(target.nick, self.role_notice(target))
        for name, usage in data.role_abilities(new_role):
            if usage != USAGE_PASSIVE:
                self.notice(target.nick, self.ability_notice(name))
        self.check_game_end()

    # ------------------------------------------------------------------
    # Game end
    # ------------------------------------------------------------------
    def check_game_end(self):
        evil = [p for p in self.living() if p.alignment == data.ALIGNMENT_EVIL]
        non_evil = [p for p in self.living() if p.alignment != data.ALIGNMENT_EVIL]
        if not evil:
            self.end_game("good")
            return True
        if len(evil) >= len(non_evil):
            self.end_game("evil")
            return True
        return False

    def end_game(self, kind):
        self.clear_deadline()
        if kind == "good":
            self.public("Congratulations! The last yandere has been defeated!")
        elif kind == "evil":
            self.public("Game over! The yandere wins!")
        elif kind == "terminated":
            self.public("Game over! The game has been forcefully terminated!")
        groups = {}
        for p in self.players:
            groups.setdefault(p.role, []).append(p.nick)
        for role, nicks in groups.items():
            self.public(f"{role}: " + ", ".join(nicks))
        self.state = IDLE
        self.phase = None
        self.players = []
        self.window = 0
        self.hurry_triggered = False
        self.night_deaths = []
