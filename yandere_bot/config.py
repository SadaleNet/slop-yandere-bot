"""Configuration loading (INI file, stdlib configparser)."""

import configparser


class ConfigError(ValueError):
    pass


DEFAULTS = {
    "server": "127.0.0.1:6667",
    "channel": "#yandere",
    "nick": "YandereBot",
    "command_prefix": "!",
    "tls": "0",
}

REQUIRED = ("server", "channel", "nick", "command_prefix")


def parse_server(server):
    """'host' or 'host:port' -> (host, port). Default port 6667."""
    server = server.strip()
    if not server:
        raise ConfigError("server must not be empty")
    if server.startswith("irc://"):
        server = server[len("irc://"):]
    if server.startswith("ssl://"):
        raise ConfigError("ssl:// is not supported")
    if server.startswith("ircs://"):
        raise ConfigError("ircs:// is not supported")
    if ":" in server:
        host, _, port = server.rpartition(":")
        if not host:
            raise ConfigError(f"invalid server: {server!r}")
        try:
            port = int(port)
        except ValueError:
            raise ConfigError(f"invalid port in server: {server!r}")
        if not (0 < port < 65536):
            raise ConfigError(f"invalid port in server: {server!r}")
    else:
        host, port = server, 6667
    return host, port


def load_config(path):
    parser = configparser.ConfigParser()
    if not parser.read(path, encoding="utf-8"):
        raise ConfigError(f"cannot read config file: {path}")

    values = {}
    for section in parser.sections():
        for key, val in parser.items(section):
            values[key.strip().lower().replace("-", "_")] = val.strip()
    for key, val in parser.defaults().items():
        values.setdefault(key.strip().lower().replace("-", "_"), val.strip())

    cfg = {"password": None}
    for key, default in DEFAULTS.items():
        value = values.get(key, default)
        if not value:
            raise ConfigError(f"config value {key!r} must not be empty")
        cfg[key] = value
    if "password" in values and values["password"]:
        cfg["password"] = values["password"]

    host, port = parse_server(cfg["server"])
    cfg["host"] = host
    cfg["port"] = port

    if len(cfg["command_prefix"]) != 1:
        raise ConfigError("command-prefix must be a single character")

    channel = cfg["channel"]
    if not channel.startswith("#"):
        channel = "#" + channel
    cfg["channel"] = channel

    if not cfg["nick"] or any(c in cfg["nick"] for c in " \t:!?@&\r\n"):
        raise ConfigError(f"invalid nick: {cfg['nick']!r}")

    if "ssl" in values and values["ssl"]:
        try:
            cfg["ssl"] = bool(int(values["ssl"]))
        except ValueError:
            cfg["ssl"] = 0

    return cfg
