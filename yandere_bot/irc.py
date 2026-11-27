"""Minimal raw-socket IRC client.

Runs a reader thread that decodes IRC protocol lines and pushes
structured events onto a queue. The bot's main loop consumes the queue,
so all game logic runs on a single thread.
"""

import queue
import random
import socket
import threading
import ssl

MAX_LINE_LEN = 400  # stay well under the IRC 512-byte limit


class IRCClient:
    def __init__(self, host, port, nick, channel, password=None, ssl_enabled=0):
        self.host = host
        self.port = port
        self.nick = nick
        self.channel = channel
        self.password = password
        self.events = queue.Queue()
        self._sock_ssl_context = ssl.create_default_context() if ssl_enabled else None
        self._sock = None
        self._send_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._welcome = threading.Event()
        self._thread = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._run, name="irc-io", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def wait_welcome(self, timeout=None):
        return self._welcome.wait(timeout)

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------
    def send(self, line):
        with self._send_lock:
            if self._sock is None:
                return
            try:
                self._sock.sendall((line + "\r\n").encode("utf-8"))
            except OSError:
                pass

    def send_long(self, command, target, text):
        for i in range(0, len(text), MAX_LINE_LEN):
            self.send(f"{command} {target} :{text[i:i + MAX_LINE_LEN]}")

    def privmsg(self, target, text):
        self.send_long("PRIVMSG", target, text)

    def notice(self, target, text):
        self.send_long("NOTICE", target, text)

    def join(self, channel):
        self.send(f"JOIN {channel}")

    def quit(self, reason="leaving"):
        self.send(f"QUIT :{reason}")
        self.stop()

    # ------------------------------------------------------------------
    # I/O loop
    # ------------------------------------------------------------------
    def _run(self):
        backoff = 2
        while not self._stop_event.is_set():
            try:
                sock = socket.create_connection((self.host, self.port), timeout=15)
                if self._sock_ssl_context is not None:
                    sock = self._sock_ssl_context.wrap_socket(sock, server_hostname=self.host)
                # Block indefinitely afterwards: an IRC connection is
                # normally silent for minutes, and a recv timeout would
                # tear down the connection.
                sock.settimeout(None)
            except OSError:
                self.events.put(("disconnected",))
                self._stop_event.wait(backoff)
                backoff = min(backoff * 2, 30)
                continue
            self._sock = sock
            backoff = 2
            try:
                self.send(f"NICK :{self.nick}")
                self.send(f"USER {self.nick} 0 * :{self.nick}")
                self._read_loop(sock)
            except OSError:
                pass
            finally:
                self._sock = None
                try:
                    sock.close()
                except OSError:
                    pass
            self._welcome.clear()
            self.events.put(("disconnected",))
            if self._stop_event.is_set():
                break
            self._stop_event.wait(backoff)

    def _read_loop(self, sock):
        buffer = b""
        while not self._stop_event.is_set():
            chunk = sock.recv(4096)
            if not chunk:
                raise OSError("connection closed")
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                line = line.decode("utf-8", "replace").rstrip("\r")
                if line:
                    self._dispatch(line)

    def _dispatch(self, line):
        prefix = None
        rest = line
        if line.startswith(":"):
            prefix, rest = line[1:].split(" ", 1)
        parts = rest.split(" ")
        command = parts[0].upper()
        args = parts[1:]
        params = None
        for i, arg in enumerate(args):
            if arg.startswith(":"):
                params = arg[1:]
                if i + 1 < len(args):
                    params += " " + " ".join(args[i + 1:])
                args = args[:i]
                break
        sender = prefix.split("!")[0] if prefix else None

        if command == "001":
            self._welcome.set()
            self.events.put(("welcome", args[0] if args else self.nick))
        elif command == "433":  # nickname in use
            self.nick = self.nick.rstrip("_") + "_" + "".join(
                random.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(3))
            self.send(f"NICK :{self.nick}")
        elif command == "353":
            # "353 <nick> <char> <channel> :<nicks>" (char is = + or @)
            nicks = []
            if len(args) >= 3 and params:
                for n in params.split():
                    nicks.append(n.lstrip("@+&~%"))
            self.events.put(("names", args[2] if len(args) >= 3 else "", nicks))
        elif command == "PRIVMSG" and args:
            self.events.put(("privmsg", sender, args[0], params or ""))
        elif command == "NOTICE" and args:
            self.events.put(("notice", sender, args[0], params or ""))
        elif command == "JOIN" and args:
            self.events.put(("join", sender, args[0]))
        elif command == "PART" and args:
            self.events.put(("part", sender, args[0]))
        elif command == "QUIT":
            self.events.put(("quit", sender))
        elif command == "NICK" and params and sender:
            self.events.put(("nick", sender, params))
        elif command == "PING":
            # Reply to the server's keep-alive pings, otherwise the
            # server drops the connection after a ping timeout.
            if params is not None:
                self.send(f"PONG :{params}")
            elif args:
                self.send(f"PONG {args[0]}")
        else:
            self.events.put(("raw", command, line))
