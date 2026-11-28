# Yandere — an IRC yandere (social-deduction) game bot

A Python bot that runs a yandere-style social deduction game on IRC: players
secretly get roles, some evil players (yanderes) kill every night, and the
village tries to lynch the yanderes by day. Players can use day/night
abilities, spy on others, and upgrade their roles.

The rules are implemented from the specification in [`specs/`](specs/).

## Layout

```
yandere_bot/
  __main__.py    entry point:  python3 -m yandere_bot <config.ini>
  main.py        wiring: IRC client <-> game logic
  config.py      INI config + env-var overrides for timeouts / RNG seed
  data.py        static game data transcribed from specs/*.tab
  game.py        game state machine (phases, voting, abilities, endings)
  irc.py         minimal raw-socket IRC client (reconnect, nick collision)
tests/
  test_game.py   unit tests for the game rules
  test_irc.py    unit tests for the IRC client (mock socket)
  e2e.py         end-to-end test: real bot process against a local IRC server
sample_config.ini
specs/           the original game specification
```

## Running

```
python3 -m yandere_bot sample_config.ini
```

Config (INI):

```ini
[yandere]
server = 127.0.0.1:6667   ; IRC server host:port
channel = #yandere        ; channel the bot joins
nick = YandereBot         ; bot nickname
; password = ...          ; optional NickServ password (LOGIN/IDENTIFY)
; command-prefix = !      ; single character, default "!"
```

## How a game plays out

1. **Idle.** The bot sits in the channel. `!nicks` highlights everyone in the
   channel (except the bot) to tell the users that a game is starting.
   `!start` (aliases `!join`, `!y`) opens the joining window.
2. **Joining window.** For 60 seconds, running `!start` (or the aliases) adds
   players to the game. If there aren't enough players (minimum 4) after the
   window, the bot waits one more 60-second window; if there still aren't
   enough players it announces this and goes back to idle.
3. **Game start.** Each player gets a top-level role (and, if the role has
   spy support, a spy role) via private notice:
   `You are <role>. <message> [Abilities: ...]`
   Publicly the bot announces the game, the evil count, and the player list.
4. **Day.** Players vote (`!vote <target>` / `!abstain`); every vote shows
   the current stats (`nick: n, ... Abstain: n, Undecided: n`). The day ends
   once every living player has voted (or after the 15-minute timeout, or
   1 minute after `!hurry` with 50%+ of the living players). A player with
   50%+ of the living votes is lynched; ties lynch no one (votes for a
   day-killed player reset to undecided). Day abilities can be used
   (e.g. `!kill <t>`) and take effect immediately.
5. **Night.** Private notices tell each player with a usable night ability
   how to use it; they must use it or say `done`. The night ends as soon as
   every player with a usable night ability has acted (so a night with no
   such players ends immediately), or after the 5-minute timeout. Night
   actions resolve simultaneously at the end of the night: guarding a
   non-`guard-safe` evil role kills the guarder, and `hide`/`guard` block
   night kills (silently).
6. **Role upgrades.** A spy may `!upgrade` (once per game) into a better
   version of their role; spies see spy roles, non-spies see the real role.
7. **End.** The game ends when evil runs out (village win) or evil is at
   least half of the remaining players (yandere win). The bot reveals all
   roles in the channel. `!terminate` ends a game early (same win logic).

### Public commands (in-channel, prefixed with `!`)

| Command | Meaning |
|---|---|
| `!nicks` | highlight every user in the channel (except the bot) |
| `!start` (or `!join` / `!y`) | open the joining window / join the game during it |
| `!vote <player>` | vote for a living player (or yourself); shows the vote stats |
| `!abstain` | abstain from the vote; shows the vote stats |
| `!hurry` | In-game: end the current phase in 1 minute once 50%+ of the living players hurry; Joining window: force starting the game without waiting |
| `!terminate` | end the game immediately (anyone may use it) |
| `!help` | list the public commands (no descriptions) |

### Private notices (to the bot, no prefix needed)

| Command | Meaning |
|---|---|
| `done` | "I will do nothing else this night" (ends the night once everyone has acted) |
| `<ability> ...` | use an ability (e.g. `kill <t>`, `spy <t>`, `guard <t>`, `hide`, `stalk <t>`, `snoop <t>`, `upgrade <t>`, `reveal`) |
| `help` | list the private commands (no descriptions) |

Errors use the spec's stock text. For public commands the reply is prefixed
with `<nick>: ` (e.g. `alice: You are not a living player.`); private
replies have no prefix. Unknown commands are answered too: public with
`<nick>: Unknown command. Use !help.`, private with `Unknown command. Send
'help' to see the private commands.` A private `vote`/`abstain` gets a hint
that voting is public-channel-only.

### User feedback

Actions that change game state get an acknowledgement:

- joining the game during the joining window: `<nick> has joined the game!
  (N players so far)`; re-joining: `<nick>: You have already joined the
  game.`
- `done` at night: `Understood, you will do nothing else this night.`
- a night ability that gets queued: `Your <ability> on <nick> will be
  executed at the end of the night.` (for `hide`: `You will be hidden from
  night killers this night.`)
- a `hurry` that doesn't reach the threshold yet: `<nick> has hurried. (N
  more living player(s) need to hurry to end the phase in 1 minute.)`; a
  repeated hurry: `<nick>: You have already hurried.`

The spec's "no feedback" rule for failed night kills still holds: a
blocked/hidden kill gives no notice to the killer or the victim.

### Misc. rules implemented

- Roles, alignments, abilities, upgrades and the spy/reveal special tables
  are transcribed verbatim from `specs/*.tab`.
- Role assignment: one random evil role (evil roles with a day kill, i.e.
  yandere ronin, are only assigned in games with 5+ players); for 5+ players
  a 50% chance of one random neutral role; the rest good roles. Good and
  neutral roles are picked with a 50% chance of a no-ability role each, but
  the total good-player ability score is still constrained to 0.5*N..N
  inclusive (+1 per good player with a once/passive ability, +2 with a
  multiple-use ability) — re-rolled until in range.
- Upgrading a top-level role grants the once-only `reveal` ability and the
  role becomes `<role>+` (the `+` is shown when revealed); such roles cannot
  be upgraded further. Evil `+` roles reveal as the good roles listed in
  `reveal_special.tab`; everyone else reveals as their actual role.
- Spies report the target's spy role (`<nick> is a <role>`); the special
  appearances from `spying_special.tab` (tsundere, snoop, detective,
  cloaked yanderes, trap) apply, including the unplayable chocolate/vanilla/
  strawberry yandere appearances. Night spies, snoops and stalkers report
  at the end of the night if they survive it.
- A `once` ability is consumed for the whole game; `multiple` abilities
  reset each phase; day/night variants of an ability are resolved by the
  current phase. Night spies/snoops/stalkers who die keep no report.
- The bot re-joins the channel on reconnect; if its nick is taken it takes a
  new one (with a random suffix) and continues.
- All messages are chunked to <= 400 characters per IRC line.

## Testing

```
python3 -m unittest tests.test_game tests.test_irc   # unit tests
python3 tests/e2e.py [rng-seed]                       # end-to-end
```

The e2e test starts the real bot as a subprocess against the IRC server at
`127.0.0.1:6667` (the only server this project uses for testing), connects
five fake IRC users, plays a whole game through the channel and private
notices, and checks role assignment, day/night flow, voting, death and the
final reveal. An optional first argument sets the RNG seed for
reproducible games.

Timeouts and the RNG seed are overridable via env vars so the tests can be
fast and reproducible: `YANDERE_WINDOW_TIMEOUT`, `YANDERE_DAY_TIMEOUT`,
`YANDERE_NIGHT_TIMEOUT`, `YANDERE_HURRY_TIMEOUT`, `YANDERE_RNG_SEED`.
