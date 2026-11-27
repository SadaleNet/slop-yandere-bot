"""End-to-end test for the Yandere bot.

Runs the actual bot (python3 -m yandere_bot) against the IRC server on
127.0.0.1:6667 (the only server this project may use for testing) with
five fake IRC users that play a full game to completion.

Usage:
    python3 tests/e2e.py
"""

import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from yandere_bot import data  # noqa: E402

SERVER = "127.0.0.1"
PORT = 6667
BOT_NICK = "YandereBot"
CHANNEL = f"#yandere_e2e_{int(time.time()) % 100000}"
USER_NICKS = ["alice", "bob", "carol", "dave", "erin"]

END_GOOD = "Congratulations! The last yandere has been defeated!"
END_EVIL = "Game over! The yandere wins!"


def check_server_up():
    s = socket.create_connection((SERVER, PORT), timeout=5)
    s.close()
    print(f"[e2e] IRC server reachable at {SERVER}:{PORT}")


class FakeUser:
    def __init__(self, nick):
        self.nick = nick
        self.sock = None
        self.welcome = threading.Event()
        self.pubmsgs = []    # (sender, target, text)
        self.notices = []    # (sender, target, text)
        self.joins = []      # nicks that joined (incl. ourselves)
        self.leaves = []     # nicks that left (PART/QUIT)
        self.channel = None
        self.channel_members = set()  # from NAMES (353), updated on JOIN/PART/QUIT
        self._lock = threading.Lock()

    def connect(self):
        self.sock = socket.create_connection((SERVER, PORT), timeout=10)
        # Block indefinitely on recv after connecting: the channel can be
        # silent for minutes, and a recv timeout (socket.timeout is an
        # OSError) would kill the reader thread, which would stop answering
        # the server's PINGs and get the connection dropped.
        self.sock.settimeout(None)
        self.sock.sendall(f"NICK :{self.nick}\r\n".encode())
        self.sock.sendall(f"USER {self.nick} 0 * :{self.nick}\r\n".encode())
        threading.Thread(target=self._read_loop, daemon=True).start()

    def _read_loop(self):
        buf = b""
        while True:
            try:
                chunk = self.sock.recv(4096)
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.decode("utf-8", "replace").rstrip("\r")
                if line:
                    try:
                        self._dispatch(line)
                    except Exception:
                        import traceback, sys
                        print(f"[{self.nick}] _dispatch crashed on: {line!r}",
                              file=sys.stderr)
                        traceback.print_exc(file=sys.stderr)

    def _dispatch(self, line):
        prefix, rest = (line[1:].split(" ", 1) if line.startswith(":")
                        else (None, line))
        parts = rest.split(" ")
        if not parts:
            return
        cmd = parts[0].upper()
        args = parts[1:]
        params = None
        for i, a in enumerate(args):
            if a.startswith(":"):
                params = a[1:]
                if i + 1 < len(args):
                    params += " " + " ".join(args[i + 1:])
                args = args[:i]
                break
        sender = prefix.split("!")[0] if prefix else None
        if cmd == "PING":
            # Answer the server's keep-alive pings, otherwise the server
            # drops this (fake) connection after a ping timeout.
            token = params if params is not None else (args[0] if args else "")
            try:
                self.sock.sendall(f"PONG :{token}\r\n".encode())
            except OSError:
                pass
            return
        with self._lock:
            if cmd == "001":
                self.welcome.set()
            elif cmd == "PRIVMSG" and args and params is not None:
                self.pubmsgs.append((sender, args[0], params))
            elif cmd == "NOTICE" and args and params is not None:
                self.notices.append((sender, args[0], params))
            elif cmd == "JOIN" and args:
                self.joins.append(sender)
                if args[0] == self.channel and sender:
                    self.channel_members.add(sender)
            elif cmd == "PART" and args:
                if args[0] == self.channel and sender:
                    self.leaves.append(sender)
                    self.channel_members.discard(sender)
            elif cmd == "QUIT":
                if sender:
                    self.leaves.append(sender)
                    self.channel_members.discard(sender)
            elif cmd == "353" and args:
                # "353 <nick> = #chan :nicks..."
                if len(args) >= 3 and args[2] == self.channel and params:
                    self.channel_members = set(
                        n.lstrip("@+&~%") for n in params.split())

    def privmsg(self, target, text):
        self.sock.sendall(f"PRIVMSG {target} :{text}\r\n".encode())

    def notice(self, target, text):
        self.sock.sendall(f"NOTICE {target} :{text}\r\n".encode())

    def join_channel(self, channel):
        self.channel = channel
        self.sock.sendall(f"JOIN {channel}\r\n".encode())

    # -- helpers ---------------------------------------------------------
    def bot_publics(self, bot_nicks):
        return [t for s, tg, t in self.pubmsgs
                if s in bot_nicks and tg == CHANNEL]

    def bot_notices(self, bot_nicks):
        return [(s, t) for s, tg, t in self.notices
                if s in bot_nicks and tg == self.nick]

    def wait_for(self, bot_nicks, predicate, timeout=30.0, private=False):
        # Only messages received from now on are considered, so that old
        # phase announcements from earlier in the game never match.
        msgs = self.notices if private else self.pubmsgs
        with self._lock:
            start = len(msgs)
        end = time.time() + timeout
        while time.time() < end:
            with self._lock:
                snapshot = list(msgs[start:])
            for s, tg, t in snapshot:
                if s in bot_nicks and predicate(t):
                    return t
            time.sleep(0.1)
        raise TimeoutError(f"{self.nick}: timed out waiting for bot message")


def main():
    check_server_up()

    # -- bot config -------------------------------------------------------
    cfg_path = tempfile.NamedTemporaryFile(
        "w", suffix=".ini", delete=False, prefix="yandere_e2e_")
    cfg_path.write(f"""[yandere]
server = {SERVER}:{PORT}
channel = {CHANNEL}
nick = {BOT_NICK}
command-prefix = !
""")
    cfg_path.close()

    seed = sys.argv[1] if len(sys.argv) > 1 else "42"
    env = dict(os.environ)
    env.update({
        "YANDERE_RNG_SEED": seed,
        "YANDERE_WINDOW_TIMEOUT": "5",
        "YANDERE_DAY_TIMEOUT": "30",
        "YANDERE_NIGHT_TIMEOUT": "20",
        "YANDERE_HURRY_TIMEOUT": "10",
    })
    print(f"[e2e] RNG seed: {seed}")

    log = open(tempfile.mktemp(prefix="yandere_e2e_bot_"), "w")
    bot = subprocess.Popen(
        [sys.executable, "-m", "yandere_bot", cfg_path.name],
        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)

    users = {n: FakeUser(n) for n in USER_NICKS}
    try:
        run_game(users, bot, log)
    finally:
        bot.send_signal(15)
        try:
            bot.wait(timeout=10)
        except subprocess.TimeoutExpired:
            bot.kill()
        log.close()
        os.unlink(cfg_path.name)
        for u in users.values():
            try:
                u.sock.close()
            except OSError:
                pass

    print("\n[e2e] ALL E2E CHECKS PASSED")
    return 0


def run_game(users, bot, log):
    # -- connect everyone -------------------------------------------------
    for u in users.values():
        u.connect()
        u.welcome.wait(10)
    for u in users.values():
        u.join_channel(CHANNEL)
    time.sleep(1.5)

    # Wait until every user's NAMES list contains the bot (robust against
    # the bot joining before/after the users, no JOIN-event race).
    deadline = time.time() + 20
    bot_nick = None
    bot_joined_at = None
    while time.time() < deadline:
        for u in users.values():
            with u._lock:
                members = set(u.channel_members)
            strangers = {m for m in members if m not in USER_NICKS}
            if len(strangers) == 1:
                bot_nick = strangers.pop()
            elif len(strangers) > 1:
                raise AssertionError(f"unexpected channel members: {strangers}")
        if bot_nick:
            bot_joined_at = time.time()
            break
        time.sleep(0.2)
    assert bot_nick, "bot did not join the channel"
    print(f"[e2e] bot in channel as {bot_nick}")

    botn = {bot_nick}
    first = users[USER_NICKS[0]]

    def bot_leaves():
        found = []
        for u in users.values():
            with u._lock:
                found.extend(n for n in u.leaves if n in botn)
        return found

    # -- nicks command ------------------------------------------------------
    first.privmsg(CHANNEL, "!nicks")
    msg = first.wait_for(botn, lambda t: t.startswith("@") or "@alice" in t)
    for nick in USER_NICKS:
        assert f"@{nick}" in msg, msg
    print("[e2e] nicks OK:", msg[:80], "...")

    # -- start + join window -------------------------------------------------
    first.privmsg(CHANNEL, "!start")
    first.wait_for(botn, lambda t: "starting" in t)
    for nick in USER_NICKS[1:]:
        users[nick].privmsg(CHANNEL, "!join")
    print("[e2e] join window announced")

    # -- game start ------------------------------------------------------------
    # The game-start messages are sent as one batch; wait for the last of
    # the public ones, then verify the rest in the full history.
    first.wait_for(botn, lambda t: t == "This game starts at DAY. Discuss.",
                   timeout=30)
    publics = first.bot_publics(botn)
    assert "This game has 1 yandere(s). It's your job to determine the yanderes." in publics
    assert any(t.startswith("Current players:") for t in publics)
    intro_msgs = [t for t in publics if any(w in t for w in data.WORK_OF_YANDERE)]
    assert intro_msgs and "<" not in intro_msgs[0]
    print("[e2e] game start OK:", intro_msgs[0][:70], "...")

    # roles: each user should get "You are <role>. <message>" (sent in the
    # same batch as the game start, so poll the full notice history)
    roles = {}
    deadline = time.time() + 30
    while time.time() < deadline:
        roles = {}
        for nick in USER_NICKS:
            matching = [t for s, t in users[nick].bot_notices(botn)
                        if t.startswith("You are ")]
            if not matching:
                break
            m = re.match(r"You are (.+?)\. (.+)", matching[0])
            assert m, matching[0]
            roles[nick] = m.group(1)
        if len(roles) == len(USER_NICKS):
            break
        time.sleep(0.2)
    assert len(roles) == len(USER_NICKS), roles
    for nick, role in roles.items():
        base = data.role_base(role)
        assert base in data.ROLES, role
        notice = [t for s, t in users[nick].bot_notices(botn)
                  if t.startswith(f"You are {role}. ")][0]
        expected = f"You are {role}. {data.ROLES[base][2]}"
        abilities = data.role_abilities(role)
        if abilities:
            expected += " Abilities: " + ", ".join(a for a, _ in abilities) + "."
        assert notice == expected, notice
    evil = [n for n, r in roles.items()
            if data.role_info(r)[0] == data.ALIGNMENT_EVIL]
    assert len(evil) == 1, roles
    for nick in USER_NICKS:
        for name, usage in data.role_abilities(roles[nick]):
            if usage == "passive":
                continue
            expected = (f"To use your {name} ability, run /notice "
                        f"{bot_nick} {data.ABILITIES[name]['command']}")
            assert any(t == expected for _, t in users[nick].bot_notices(botn)), \
                (nick, name, expected)
    print("[e2e] roles assigned:", roles)

    # -- play until the game ends --------------------------------------------
    alive = set(USER_NICKS)
    lynch_re = re.compile(r"You lynch (\w+), and it turns out (\w+) was (?:a|NOT a) yandere!")
    death_re = re.compile(r"^(\w+), who is (?:a|NOT a) yandere, ")
    end_re = re.compile(r"^(?:%s|%s)" % (re.escape(END_GOOD), re.escape(END_EVIL)))

    def first_other_living(nick):
        for other in USER_NICKS:
            if other != nick and other in alive:
                return other
        return None

    def apply_death_messages():
        for t in first.bot_publics(botn):
            for rx in (lynch_re, death_re):
                m = rx.search(t)
                if m:
                    alive.discard(m.group(1))

    phase = "day"
    for iteration in range(40):
        if phase == "day":
            # everyone votes for the first other living player
            for nick in USER_NICKS:
                if nick not in alive:
                    continue
                target = first_other_living(nick)
                users[nick].privmsg(CHANNEL, f"!vote {target}")
            # wait for night or the end
            msg = first.wait_for(botn, lambda t:
                                 t == "Night time falls. If you have a night role, "
                                 "send this bot your action or say done via /notice"
                                 or end_re.match(t), timeout=40)
            apply_death_messages()
            if end_re.match(msg):
                break
            assert "has voted for" in " ".join(first.bot_publics(botn))
            phase = "night"
            print(f"[e2e] day {iteration} done; alive={sorted(alive)}")
        else:
            # night actions
            for nick in USER_NICKS:
                if nick not in alive:
                    continue
                role = roles[nick]
                has_night_kill = any(name == "night kill"
                                     for name, _ in data.role_abilities(role))
                if has_night_kill:
                    target = first_other_living(nick)
                    users[nick].notice(bot_nick, f"kill {target}")
                else:
                    users[nick].notice(bot_nick, "done")
            # wait for the next morning or the end
            msg = first.wait_for(botn, lambda t:
                                 t == "Morning comes with the stench of death." or
                                 t == "The dawn comes, and it seems everyone survived the night."
                                 or end_re.match(t), timeout=40)
            # the morning also contains death messages; apply them
            apply_death_messages()
            if end_re.match(msg):
                break
            phase = "day"
            print(f"[e2e] night {iteration} done; alive={sorted(alive)}")
    else:
        log_content = log.name and Path(log.name).read_text()
        raise AssertionError(f"game did not end in 40 phases; bot log:\n{log_content}")

    # -- end of game: role reveal ---------------------------------------------
    end_msg = msg
    assert end_msg in (END_GOOD, END_EVIL)
    tail = []
    deadline = time.time() + 10
    while time.time() < deadline:
        tail = [t for t in first.bot_publics(botn)
                if re.match(r"^[\w+ ]+: \w+", t)]
        if len(tail) >= len(set(roles.values())):
            break
        time.sleep(0.2)
    # every player's role must appear in the role list
    by_role = {}
    for nick, role in roles.items():
        by_role.setdefault(role, []).append(nick)
    for role, nicks in by_role.items():
        line = f"{role}: " + ", ".join(nicks)
        assert line in tail, (line, tail)
    print(f"[e2e] game ended: {end_msg}")
    for line in tail:
        print("     ", line)
    assert bot.poll() is None, "bot process died during the game"
    assert not bot_leaves(), f"bot left the channel during the game: {bot_leaves()}"

    # -- the bot must survive idle PING cycles ------------------------------
    # The local server PINGs every 90s and drops clients that miss two
    # pings; an unanswered PING used to disconnect the idle bot.
    idle_seconds = int(os.environ.get("YANDERE_E2E_IDLE_SECONDS", "200"))
    idle_deadline = bot_joined_at + idle_seconds
    print(f"[e2e] idling the bot until {idle_seconds}s have passed "
          f"(across {idle_seconds // 90} PING cycles)...")
    while time.time() < idle_deadline:
        time.sleep(1)
    assert not bot_leaves(), f"bot left the channel while idle: {bot_leaves()}"
    first.privmsg(CHANNEL, "!nicks")
    msg = first.wait_for(botn,
                         lambda t: "A Yandere game is starting" in t,
                         timeout=30)
    assert msg, "bot did not answer !nicks after idle PING cycles"
    print("[e2e] bot survived idle PING cycles and still answers")


if __name__ == "__main__":
    sys.exit(main())
