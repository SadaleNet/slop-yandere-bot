"""Wiring: IRC client + game. The main loop dispatches IRC events into
the Game and periodically calls Game.tick() to fire phase deadlines."""

import os
import queue
import random
import signal
import sys
import time

from . import game as game_mod
from .config import load_config
from .irc import IRCClient


class Messenger:
    """Bridges game messages to IRC."""

    def __init__(self, client, channel):
        self.client = client
        self.channel = channel

    def public(self, text):
        self.client.privmsg(self.channel, text)

    def notice(self, nick, text):
        self.client.notice(nick, text)


def env_int(name, default):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        print(f"ignoring invalid {name}={value!r}", file=sys.stderr)
        return default


def build_game(cfg, client):
    seed = os.environ.get("YANDERE_RNG_SEED")
    rng = random.SystemRandom()
    return game_mod.Game(
        Messenger(client, cfg["channel"]),
        rng=rng,
        prefix=cfg["command_prefix"],
        bot_nick=cfg["nick"],
        window_timeout=env_int("YANDERE_WINDOW_TIMEOUT", game_mod.DEFAULT_WINDOW_TIMEOUT),
        day_timeout=env_int("YANDERE_DAY_TIMEOUT", game_mod.DEFAULT_DAY_TIMEOUT),
        night_timeout=env_int("YANDERE_NIGHT_TIMEOUT", game_mod.DEFAULT_NIGHT_TIMEOUT),
        hurry_timeout=env_int("YANDERE_HURRY_TIMEOUT", game_mod.DEFAULT_HURRY_TIMEOUT),
    )


def run_bot(cfg):
    client = IRCClient(cfg["host"], cfg["port"], cfg["nick"], cfg["channel"],
                       cfg.get("password"), cfg.get("ssl"))
    game = build_game(cfg, client)
    client.start()
    print(f"Yandere bot {cfg['nick']} connecting to {cfg['host']}:{cfg['port']} "
          f"channel {cfg['channel']} prefix {cfg['command_prefix']!r}", flush=True)

    join_tick = None
    joined = False
    stop = {"flag": False}

    def handle_signal(signum, frame):
        stop["flag"] = True

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    while not stop["flag"]:
        try:
            event = client.events.get(timeout=0.5)
        except queue.Empty:
            game.tick()
            if join_tick and time.monotonic() >= join_tick:
                client.join(cfg["channel"])
                joined = True
                join_tick = None
                print("joined", cfg["channel"], flush=True)
            continue
        kind = event[0]


        if kind == "welcome":
            if cfg.get("password"):
                # NickServ login (spec: "password of the bot for logging in
                # with NickServ"). LOGIN registers or logs in; IDENTIFY
                # authenticates an already-registered nick.
                client.privmsg("NickServ", f"LOGIN {client.nick} {cfg['password']}")
                client.privmsg("NickServ", f"IDENTIFY {cfg['password']}")
            print("connected", flush=True)
            join_tick = time.monotonic() + 10.0  # Wait for 10 seconds before joining the channel
        elif kind == "disconnected":
            joined = False
            join_tick = None
            print("connection lost, reconnecting...", flush=True)
        elif kind == "privmsg":
            _, sender, target, text = event
            if sender is None or sender.lower() == cfg["nick"].lower():
                continue
            if target.lower() == cfg["nick"].lower():
                game.on_private_message(sender, text)
            if target == cfg["channel"] and text.startswith(cfg["command_prefix"]):
                game.on_public_command(sender, text[len(cfg["command_prefix"]):])
        elif kind == "notice":
            _, sender, target, text = event
            if sender is None or sender.lower() == cfg["nick"].lower():
                continue
            game.on_private_message(sender, text)
        elif kind == "join":
            _, sender, channel = event
            if sender is not None and sender.lower() != cfg["nick"].lower() \
                    and channel == cfg["channel"]:
                game.user_joined_channel(sender)
        elif kind == "part":
            _, sender, channel = event
            if sender is not None and channel == cfg["channel"]:
                game.user_left_channel(sender)
        elif kind == "quit":
            sender = event[1]
            if sender is not None:
                game.user_left_channel(sender)
        elif kind == "names":
            _, channel, nicks = event
            if channel == cfg["channel"]:
                game.set_channel_users(nicks)
        elif kind == "nick":
            old, new = event[1], event[2]
            if old.lower() == cfg["nick"].lower():
                cfg["nick"] = new
                game.bot_nick = new

    client.quit()
    print("bye", flush=True)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print(f"usage: {sys.argv[0]} <config.ini>", file=sys.stderr)
        return 2
    try:
        cfg = load_config(argv[0])
    except Exception as exc:  # ConfigError and friends
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    run_bot(cfg)
    return 0
