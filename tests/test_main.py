"""Tests for the main-loop wiring (IRC events -> game logic -> IRC sends).

Uses a fake IRC client; no sockets are involved.
"""

import os
import queue
import signal
import tempfile
import threading
import time
import unittest

from yandere_bot import main as botmain
from yandere_bot.config import load_config


class FakeIRCClient:
    instances = []

    def __init__(self, host, port, nick, channel, password=None, ssl_enabled=0):
        self.host = host
        self.port = port
        self.nick = nick
        self.channel = channel
        self.password = password
        self.sent = []
        self.events = queue.Queue()
        FakeIRCClient.instances.append(self)

    def start(self):
        pass

    def stop(self):
        pass

    def send(self, line):
        self.sent.append(line)

    def privmsg(self, target, text):
        self.sent.append(f"PRIVMSG {target} :{text}")

    def notice(self, target, text):
        self.sent.append(f"NOTICE {target} :{text}")

    def join(self, channel):
        self.sent.append(f"JOIN {channel}")

    def quit(self, reason="leaving"):
        self.sent.append(f"QUIT :{reason}")


def write_config(text):
    fd, path = tempfile.mkstemp(suffix=".ini")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    return path


class TestRunBot(unittest.TestCase):
    def setUp(self):
        self._orig_client = botmain.IRCClient
        botmain.IRCClient = FakeIRCClient
        FakeIRCClient.instances = []
        self._env_patchers = {}

    def tearDown(self):
        botmain.IRCClient = self._orig_client
        for name in self._env_patchers:
            os.environ.pop(name, None)

    def set_env(self, **vars_):
        for name, value in vars_.items():
            old = os.environ.get(name)
            self._env_patchers[name] = old
            os.environ[name] = str(value)

    def run_bot_with_steps(self, cfg_path, steps, stop_delay):
        """Run run_bot() on the main thread. `steps` is a list of
        (delay_seconds, [events]) fed to the fake client in order; the
        bot is SIGTERM'd stop_delay seconds after the first step starts."""
        errors = []

        def feed():
            try:
                for delay, evs in steps:
                    time.sleep(delay)
                    if not FakeIRCClient.instances:
                        raise AssertionError("bot client was never created")
                    for ev in evs:
                        FakeIRCClient.instances[0].events.put(ev)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        feeder = threading.Thread(target=feed, daemon=True)
        feeder.start()
        stopper = threading.Timer(stop_delay, os.kill, [os.getpid(),
                                                        signal.SIGTERM])
        stopper.start()
        try:
            botmain.run_bot(load_config(cfg_path))
        finally:
            stopper.cancel()
            feeder.join(5)
        if errors:
            raise errors[0]

    def test_welcome_joins_and_nickserv_login(self):
        cfg = write_config("""[yandere]
server = 127.0.0.1:6667
channel = #chan
nick = YandereBot
password = secret
""")
        try:
            self.run_bot_with_steps(cfg, [
                (0.1, [("welcome", "YandereBot")]),
            ], 15.0)
        finally:
            os.unlink(cfg)
        client = FakeIRCClient.instances[0]
        sent = client.sent
        self.assertIn("PRIVMSG NickServ :LOGIN YandereBot secret", sent)
        self.assertIn("PRIVMSG NickServ :IDENTIFY secret", sent)
        self.assertIn("JOIN #chan", sent)
        self.assertIn("QUIT :leaving", sent)
        # LOGIN/IDENTIFY must be sent before joining the channel
        self.assertLess(sent.index("PRIVMSG NickServ :LOGIN YandereBot secret"),
                        sent.index("JOIN #chan"))

    def test_welcome_without_password_no_nickserv(self):
        cfg = write_config("""[yandere]
server = 127.0.0.1:6667
channel = #chan
nick = YandereBot
""")
        try:
            self.run_bot_with_steps(cfg, [
                (0.1, [("welcome", "YandereBot")]),
            ], 15.0)
        finally:
            os.unlink(cfg)
        client = FakeIRCClient.instances[0]
        for line in client.sent:
            self.assertNotIn("NickServ", line)
        self.assertIn("JOIN #chan", client.sent)

    def test_public_command_routing(self):
        cfg = write_config("""[yandere]
server = 127.0.0.1:6667
channel = #chan
nick = YandereBot
""")
        try:
            self.run_bot_with_steps(cfg, [
                (0.1, [
                    ("welcome", "YandereBot"),
                    ("names", "#chan", ["YandereBot", "alice", "bob"]),
                    ("privmsg", "alice", "#chan", "!nicks"),
                    # non-command chatter is ignored
                    ("privmsg", "bob", "#chan", "hello there"),
                    # messages from other channels are ignored
                    ("privmsg", "alice", "#other", "!nicks"),
                    # the bot's own echoed messages are ignored
                    ("privmsg", "YandereBot", "#chan", "!nicks"),
                    # wrong prefix
                    ("privmsg", "alice", "#chan", "!!nicks"),
                ]),
            ], 2.0)
        finally:
            os.unlink(cfg)
        client = FakeIRCClient.instances[0]
        nicks_replies = [s for s in client.sent
                         if s.startswith("PRIVMSG #chan :@alice")]
        self.assertEqual(len(nicks_replies), 1)
        self.assertIn("@bob", nicks_replies[0])
        self.assertIn("!start", nicks_replies[0])
        # "!!nicks" (payload "!nicks") is an unknown command
        self.assertIn("PRIVMSG #chan :alice: Unknown command. Use !help.",
                      client.sent)

    def test_private_notice_routing(self):
        # Start a real 4-player game (short join window), then check that
        # a non-player sending a private ability gets the stock error.
        self.set_env(YANDERE_WINDOW_TIMEOUT=3)
        cfg = write_config("""[yandere]
server = 127.0.0.1:6667
channel = #chan
nick = YandereBot
""")
        try:
            self.run_bot_with_steps(cfg, [
                (0.1, [
                    ("welcome", "YandereBot"),
                    ("names", "#chan", ["YandereBot", "alice", "bob",
                                        "carol", "dave", "erin"]),
                    ("privmsg", "alice", "#chan", "!start"),
                    ("privmsg", "bob", "#chan", "!join"),
                    ("privmsg", "carol", "#chan", "!join"),
                    ("privmsg", "dave", "#chan", "!join"),
                    # ignored while no game is in progress
                    ("notice", "bob", "YandereBot", "hide"),
                ]),
                # the 3s joining window has closed: the game is in progress
                (4.0, [
                    ("notice", "erin", "YandereBot", "hide"),
                    # a private vote is not an ability: ignored
                    ("notice", "alice", "YandereBot", "vote bob"),
                    # an unknown word: ignored
                    ("notice", "alice", "YandereBot", "foobar"),
                ]),
            ], 8.0)
        finally:
            os.unlink(cfg)
        client = FakeIRCClient.instances[0]
        notices = [s for s in client.sent if s.startswith("NOTICE ")]
        # the only error notices are for the non-player (erin); bob's
        # attempt happened during the joining window
        self.assertIn("NOTICE erin :You are not in the game", notices)
        self.assertIn("NOTICE bob :There's no game going on right now.",
                      notices)
        # private "vote" gets the public-channel hint, the unknown word
        # gets the unknown-command notice
        self.assertIn("NOTICE alice :Voting is only available in the public "
                      "channel: use !vote <nick> or !abstain.", notices)
        self.assertIn("NOTICE alice :Unknown command. Send 'help' to see "
                      "the private commands.", notices)
        self.assertNotIn("foobar", " ".join(notices))
        # the 4 players got their role notices
        role_notices = [s for s in notices
                        if ":You are " in s and "not in the game" not in s]
        self.assertEqual(len(role_notices), 4)

    def test_nick_change_updates_bot_nick(self):
        cfg = write_config("""[yandere]
server = 127.0.0.1:6667
channel = #chan
nick = YandereBot
""")
        try:
            self.run_bot_with_steps(cfg, [
                (0.1, [
                    ("welcome", "YandereBot"),
                    ("nick", "YandereBot", "YandereBot_x1"),
                    ("names", "#chan", ["YandereBot_x1", "alice"]),
                    # echo from the new nick must be ignored
                    ("privmsg", "YandereBot_x1", "#chan", "!nicks"),
                    ("privmsg", "alice", "#chan", "!nicks"),
                ]),
            ], 2.0)
        finally:
            os.unlink(cfg)
        client = FakeIRCClient.instances[0]
        nicks_replies = [s for s in client.sent
                         if s.startswith("PRIVMSG #chan :@alice")]
        self.assertEqual(len(nicks_replies), 1)


if __name__ == "__main__":
    unittest.main()
