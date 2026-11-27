"""Unit tests for the IRC client's line parsing/dispatch (no sockets)."""

import unittest

from yandere_bot.irc import IRCClient


class TestDispatch(unittest.TestCase):
    def setUp(self):
        self.client = IRCClient("127.0.0.1", 6667, "YandereBot", "#chan")

    def events(self, lines):
        for line in lines:
            self.client._dispatch(line)
        out = []
        while True:
            try:
                out.append(self.client.events.get_nowait())
            except Exception:
                return out

    def test_privmsg_channel(self):
        evs = self.events([":alice!a@x PRIVMSG #chan :hello world"])
        self.assertEqual(evs, [("privmsg", "alice", "#chan", "hello world")])

    def test_privmsg_nickserv(self):
        evs = self.events([":bob!b@x PRIVMSG NickServ :IDENTIFY pw"])
        self.assertEqual(evs, [("privmsg", "bob", "NickServ", "IDENTIFY pw")])

    def test_notice(self):
        evs = self.events([":alice!a@x NOTICE YandereBot :hide"])
        self.assertEqual(evs, [("notice", "alice", "YandereBot", "hide")])

    def test_notice_with_spaces_in_command(self):
        evs = self.events([":alice!a@x NOTICE YandereBot :guard Bob"])
        self.assertEqual(evs, [("notice", "alice", "YandereBot", "guard Bob")])

    def test_welcome(self):
        evs = self.events([":server 001 YandereBot :Hi, welcome to IRC"])
        self.assertEqual(evs[0][0], "welcome")

    def test_names(self):
        evs = self.events(
            [":server 353 YandereBot = #chan :@alice +bob carol"])
        self.assertEqual(evs, [("names", "#chan", ["alice", "bob", "carol"])])

    def test_join_part_quit(self):
        evs = self.events([
            ":alice!a@x JOIN #chan",
            ":bob!b@x PART #chan :brb",
            ":carol!c@x QUIT :gone",
        ])
        self.assertEqual(evs, [
            ("join", "alice", "#chan"),
            ("part", "bob", "#chan"),
            ("quit", "carol"),
        ])

    def test_nick_change(self):
        evs = self.events([":alice!a@x NICK :alice2"])
        self.assertEqual(evs, [("nick", "alice", "alice2")])

    def test_empty_message(self):
        evs = self.events([":alice!a@x PRIVMSG #chan :"])
        self.assertEqual(evs, [("privmsg", "alice", "#chan", "")])

    def test_long_line_split(self):
        text = "x" * 900
        sent = []
        original = self.client.send
        self.client.send = lambda line: sent.append(line)
        self.client._sock = True  # bypass "sock is None"
        self.client.privmsg("#chan", text)
        self.client.send = original
        self.assertEqual(len(sent), 3)
        joined = "".join(s.split(" :", 1)[1] for s in sent)
        self.assertEqual(joined, text)
        for s in sent:
            self.assertLessEqual(len(s.encode("utf-8")), 512)

    def test_ping_replies_with_pong(self):
        sent = []
        self.client.send = lambda line: sent.append(line)
        self.client._sock = True
        self.events([":server PING :irc.example.com"])
        self.assertEqual(sent, ["PONG :irc.example.com"])
        self.events([":server PING irc.example.com"])
        self.assertEqual(sent[1:], ["PONG irc.example.com"])

    def test_nick_collision(self):
        sent = []
        self.client.send = lambda line: sent.append(line)
        self.client._sock = True
        self.events([":server 433 YandereBot :Nickname is already in use"])
        self.assertNotEqual(self.client.nick, "YandereBot")
        self.assertTrue(self.client.nick.startswith("YandereBot_"))
        self.assertEqual(sent, [f"NICK :{self.client.nick}"])
        self.client.nick = "YandereBot_ab1"
        self.events([":server 433 YandereBot_ab1 :Nickname is already in use"])
        self.assertNotEqual(self.client.nick, "YandereBot_ab1")
        self.assertTrue(self.client.nick.startswith("YandereBot_"))


if __name__ == "__main__":
    unittest.main()
