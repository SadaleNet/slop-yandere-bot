"""Static game data, transcribed from the files in specs/.

All game constants live here: roles, abilities, upgrade mapping,
special spying/reveal tables and the random message pools.
"""

ALIGNMENT_GOOD = "good"
ALIGNMENT_EVIL = "evil"
ALIGNMENT_NEUTRAL = "neutral"

# ---------------------------------------------------------------------------
# Roles (specs/roles.tab)
#   role -> (alignment, is_top_level, message)
# ---------------------------------------------------------------------------
ROLES = {
    "civilian": (ALIGNMENT_GOOD, False,
                 "Civilians are normal townsfolk with no special abilities."),
    "janitor": (ALIGNMENT_GOOD, False,
                "Janitors are normal townsfolk with no special abilities, but nobody wants to pretend to be one."),
    "tsundere": (ALIGNMENT_GOOD, False,
                 "Tsunderes are normal civilians with no special abilities, except spies will mistake them for yanderes."),
    "tokokyohi": (ALIGNMENT_GOOD, False,
                  "Tokokyohi can choose to hide during a night of your choosing, keeping safe from any killers that night."),
    "hikikomori": (ALIGNMENT_GOOD, True,
                   "Hikikomoris can choose to hide during a night of your choosing, keeping safe from any killers that night."),
    "nurse": (ALIGNMENT_GOOD, False,
              "Nurses have the ability to protect a player from any danger once during the night. But be careful: if you protect a yandere, the yandere will also attack you!"),
    "guardian": (ALIGNMENT_GOOD, True,
                 "Guardians have the ability to protect a player from any danger during the night. But be careful: if you protect a yandere, the yandere will also attack you!"),
    "warrior": (ALIGNMENT_GOOD, False,
                "Warriors have the ability to single-handedly kill a player of their choosing once during a night of your choosing. Kill if you believe that person is a yandere."),
    "shogun": (ALIGNMENT_GOOD, True,
               "Shoguns have the ability to single-handedly kill a player of their choosing each night. Kill if you believe that person is a yandere."),
    "ronin": (ALIGNMENT_GOOD, False,
              "Ronin have the ability to single-handedly kill a player of their choosing once during a day of your choosing. Kill if you believe that person is a yandere."),
    "samurai": (ALIGNMENT_GOOD, True,
                "Samurai have the ability to single-handedly kill a player of their choosing each day. Kill if you believe that person is a yandere."),
    "esper": (ALIGNMENT_GOOD, False,
              "Espers can inspect another player's role one time during a day of your choosing. Be careful of disguised roles like traps and tsunderes which will be misreported."),
    "spy": (ALIGNMENT_GOOD, True,
            "Spies can inspect another player's role each night. Be careful of disguised roles like traps and tsunderes which will be misreported."),
    "day spy": (ALIGNMENT_GOOD, True,
                "Day spies can inspect another player's role each day. Be careful of disguised roles like traps and tsunderes which will be misreported."),
    "idol": (ALIGNMENT_GOOD, False,
             "Idols are famous! At any time during a day of your choice, you can prove to everyone that you're an idol."),
    "witness": (ALIGNMENT_GOOD, False,
                "A witness can learn where another player goes one time during the night of your choosing. Although you can see a player's target, you can't see what action the player is performing on that target."),
    "stalker": (ALIGNMENT_GOOD, True,
                "Stalkers can learn where another player goes during each night. Although you can see a player's target, you can't see what action the player is performing on that target."),
    "snoop": (ALIGNMENT_GOOD, False,
              "Snoops look like yanderes, but can inspect another player's alignment one time during a night of your choosing."),
    "detective": (ALIGNMENT_GOOD, True,
                  "Detectives look like yanderes, but can inspect another player's alignment each night."),
    "sensei": (ALIGNMENT_GOOD, False,
               "Sensei can upgrade any other player once during a day of your choosing."),
    "shisho": (ALIGNMENT_GOOD, True,
               "Shisho can upgrade any other player once each day."),
    "trap": (ALIGNMENT_EVIL, False,
             "Traps are normal civilians with no special abilities, except you only win if the yanderes win. You want to sabotage the game in favor of the yanderes. Spies will mistake you for a good role."),
    "yandere": (ALIGNMENT_EVIL, False,
                "Yanderes are the villains of the game. Each night, you can kill someone."),
    "yandere ronin": (ALIGNMENT_EVIL, True,
                      "Yandere ronins are yanderes that has the ability to single-handedly kill a player of their choosing once during a day of your choosing."),
    "psychic yandere": (ALIGNMENT_EVIL, False,
                        "Psychic yanderes are yanderes that can inspect another player's role one time during a day of your choosing."),
    "yandere spy": (ALIGNMENT_EVIL, True,
                    "Yandere spies are yanderes that can inspect another player's role each day of your choosing."),
    "yandere senpai": (ALIGNMENT_EVIL, True,
                       "Yandere senpai are yanderes that can upgrade any other player once during the day."),
    "yandere doppelganger": (ALIGNMENT_EVIL, False,
                             "Yandere doppelgangers are yanderes that can be safely guarded."),
    "cloaked yandere": (ALIGNMENT_EVIL, False,
                        "Cloaked yanderes are yanderes that look like civilians to spies. Each night, you can kill someone."),
    "cloaked psychic yandere": (ALIGNMENT_EVIL, True,
                                "Cloaked psychic yanderes are yanderes that look like civilians to spies and can inspect another player's role once during a day of your choosing. Each night, you can kill someone."),
    "baka ranger": (ALIGNMENT_NEUTRAL, False,
                    "Baka rangers have no stakes in the game. You win no matter who wins. Feel free to sabotage either side, and have fun with it. You don't have any special abilities."),
    "myth": (ALIGNMENT_NEUTRAL, True,
             "Myths have no stakes in the game. You win no matter who wins. Feel free to sabotage either side, and have fun with it. You can hide every night."),
    "psychic idiot": (ALIGNMENT_NEUTRAL, True,
                      "Psychic idiots have no stakes in the game. You win no matter who wins. Feel free to sabotage either side, and have fun with it. can inspect another player's role each day."),
    "idiot savant": (ALIGNMENT_NEUTRAL, True,
                     "Idiot savants have no stakes in the game. You win no matter who wins. Feel free to sabotage either side, and have fun with it. You can upgrade any other player once each day."),
    "null carrier": (ALIGNMENT_NEUTRAL, True,
                     "Null Carriers have no stakes in the game. You win no matter who wins. Feel free to sabotage either side, and have fun with it. You can single-handedly kill a player of your choosing each day."),
}

GOOD_ROLES = [r for r, (a, _, _) in ROLES.items() if a == ALIGNMENT_GOOD]
EVIL_ROLES = [r for r, (a, _, _) in ROLES.items() if a == ALIGNMENT_EVIL]
NEUTRAL_ROLES = [r for r, (a, _, _) in ROLES.items() if a == ALIGNMENT_NEUTRAL]

# ---------------------------------------------------------------------------
# Abilities (specs/ability_description.tab)
#   ability -> {"phase": day/night/passive, "target": needs a <nick> target,
#               "command": command as shown to the player}
# ---------------------------------------------------------------------------
ABILITIES = {
    "hide": {"phase": "night", "target": False, "command": "hide"},
    "guard": {"phase": "night", "target": True, "command": "guard <nick>"},
    "night kill": {"phase": "night", "target": True, "command": "kill <nick>"},
    "day kill": {"phase": "day", "target": True, "command": "kill <nick>"},
    "night spy": {"phase": "night", "target": True, "command": "spy <nick>"},
    "day spy": {"phase": "day", "target": True, "command": "spy <nick>"},
    "reveal": {"phase": "day", "target": False, "command": "reveal"},
    "stalk": {"phase": "night", "target": True, "command": "stalk <nick>"},
    "snoop": {"phase": "night", "target": True, "command": "snoop <nick>"},
    "upgrade": {"phase": "day", "target": True, "command": "upgrade <nick>"},
    "guard-safe": {"phase": "passive", "target": False, "command": "-"},
}

# ---------------------------------------------------------------------------
# Role abilities (specs/role_ability_list.tab)
#   role -> [(ability, usage)]  usage: "once" | "multiple" | "passive"
# ---------------------------------------------------------------------------
ROLE_ABILITIES = {
    "civilian": [],
    "janitor": [],
    "tsundere": [],
    "tokokyohi": [("hide", "once")],
    "hikikomori": [("hide", "multiple")],
    "nurse": [("guard", "once")],
    "guardian": [("guard", "multiple")],
    "warrior": [("night kill", "once")],
    "shogun": [("night kill", "multiple")],
    "ronin": [("day kill", "once")],
    "samurai": [("day kill", "multiple")],
    "esper": [("day spy", "once")],
    "spy": [("night spy", "multiple")],
    "day spy": [("day spy", "multiple")],
    "idol": [("reveal", "once")],
    "witness": [("stalk", "once")],
    "stalker": [("stalk", "multiple")],
    "snoop": [("snoop", "once")],
    "detective": [("snoop", "multiple")],
    "sensei": [("upgrade", "once")],
    "shisho": [("upgrade", "multiple")],
    "trap": [("guard-safe", "passive")],
    "yandere": [("night kill", "multiple")],
    "yandere ronin": [("day kill", "once"), ("night kill", "multiple")],
    "psychic yandere": [("day spy", "once"), ("night kill", "multiple")],
    "yandere spy": [("day spy", "multiple"), ("night kill", "multiple")],
    "yandere senpai": [("upgrade", "once"), ("night kill", "multiple")],
    "yandere doppelganger": [("guard-safe", "passive"), ("night kill", "multiple")],
    "cloaked yandere": [("night kill", "multiple")],
    "cloaked psychic yandere": [("day spy", "once"), ("night kill", "multiple")],
    "baka ranger": [],
    "myth": [("hide", "multiple")],
    "psychic idiot": [("day spy", "multiple")],
    "idiot savant": [("upgrade", "multiple")],
    "null carrier": [("day kill", "multiple")],
}

# Pools for the 50%-no-ability role assignment bias (good/neutral only).
GOOD_ROLES_NO_ABILITY = [r for r in GOOD_ROLES if not ROLE_ABILITIES[r]]
GOOD_ROLES_WITH_ABILITY = [r for r in GOOD_ROLES if ROLE_ABILITIES[r]]
NEUTRAL_ROLES_NO_ABILITY = [r for r in NEUTRAL_ROLES if not ROLE_ABILITIES[r]]
NEUTRAL_ROLES_WITH_ABILITY = [r for r in NEUTRAL_ROLES if ROLE_ABILITIES[r]]


def evil_role_candidates(total_players):
    """Evil roles assignable to a game with `total_players` players.

    Evil roles with a day kill (yandere ronin) are only assigned in games
    with 5 or more players."""
    if total_players >= 5:
        return list(EVIL_ROLES)
    return [r for r in EVIL_ROLES
            if "day kill" not in dict(ROLE_ABILITIES[r])]


def role_base(role):
    """Strip the trailing '+' from an upgraded top-level role name."""
    return role[:-1] if role.endswith("+") else role


def role_info(role):
    """(alignment, is_top, message) for a role (with or without '+')."""
    return ROLES[role_base(role)]


def role_abilities(role):
    """[(ability, usage)] for a role. Top-level upgrades ('<role>+')
    gain a once-only 'reveal' ability."""
    base = role_base(role)
    ab = list(ROLE_ABILITIES[base])
    if role.endswith("+"):
        ab.append(("reveal", "once"))
    return ab


def ability_score(role):
    """Ability score contribution of a good player with this role.

    +1 for one-time or passive ability, +2 for a multiple-use ability,
    0 for no ability.
    """
    ab = role_abilities(role)
    if not ab:
        return 0
    if any(usage == "multiple" for _, usage in ab):
        return 2
    return 1


def ability_for_command(word, phase):
    """Default ability a command word refers to in a given phase
    (used for roles that have no kill/spy ability at all)."""
    if word == "kill":
        return "night kill" if phase == "night" else "day kill"
    if word == "spy":
        return "night spy" if phase == "night" else "day spy"
    return word


COMMAND_ABILITIES = {
    # command word -> candidate abilities, in order of preference
    "hide": ("hide",),
    "guard": ("guard",),
    "kill": ("night kill", "day kill"),
    "spy": ("night spy", "day spy"),
    "reveal": ("reveal",),
    "stalk": ("stalk",),
    "snoop": ("snoop",),
    "upgrade": ("upgrade",),
}

COMMAND_ARITY = {
    "hide": 0,
    "reveal": 0,
    "guard": 1,
    "kill": 1,
    "spy": 1,
    "stalk": 1,
    "snoop": 1,
    "upgrade": 1,
}

# ---------------------------------------------------------------------------
# Upgrades (specs/upgrade.tab)
# ---------------------------------------------------------------------------
UPGRADES = {
    "tsundere": ["civilian", "snoop"],
    "civilian": ["tokokyohi", "janitor", "warrior", "esper", "witness", "snoop", "nurse"],
    "janitor": ["idol"],
    "tokokyohi": ["hikikomori"],
    "warrior": ["shogun", "ronin"],
    "esper": ["day spy", "spy"],
    "witness": ["stalker"],
    "snoop": ["detective"],
    "nurse": ["guardian"],
    "idol": ["ronin", "sensei"],
    "ronin": ["samurai"],
    "sensei": ["shisho"],
    "trap": ["baka ranger", "cloaked yandere"],
    "yandere": ["cloaked yandere", "psychic yandere", "yandere doppelganger",
                "yandere spy", "yandere ronin", "yandere senpai"],
    "cloaked yandere": ["cloaked psychic yandere"],
    "yandere doppelganger": ["cloaked yandere"],
    "psychic yandere": ["cloaked psychic yandere", "yandere spy"],
    "baka ranger": ["psychic idiot", "idiot savant", "myth", "null carrier"],
}

# ---------------------------------------------------------------------------
# Spying special appearances (specs/spying_special.tab)
# ---------------------------------------------------------------------------
SPY_SPECIAL = {
    "tsundere": ["yandere", "psychic yandere", "yandere ronin", "yandere senpai",
                 "yandere doppelganger", "chocolate yandere"],
    "snoop": ["yandere", "psychic yandere", "yandere doppelganger",
              "yandere senpai", "vanilla yandere"],
    "detective": ["yandere", "yandere spy", "yandere doppelganger",
                  "strawberry yandere"],
    "cloaked yandere": ["civilian", "tokokyohi", "hikikomori", "nurse",
                        "guardian", "warrior", "shogun", "witness", "stalker"],
    "cloaked psychic yandere": ["civilian", "tokokyohi", "hikikomori", "nurse",
                                "guardian", "warrior", "shogun", "witness", "stalker"],
    "trap": ["civilian", "tokokyohi", "hikikomori", "nurse",
             "guardian", "warrior", "witness", "snoop", "detective"],
}

# ---------------------------------------------------------------------------
# Reveal special (specs/reveal_special.tab)
#   evil role (with '+') -> role it is revealed as
# ---------------------------------------------------------------------------
REVEAL_SPECIAL = {
    "yandere spy+": "spy",
    "yandere senpai+": "shisho",
    "yandere ronin+": "samurai",
    "cloaked psychic yandere+": "guardian",
}

# ---------------------------------------------------------------------------
# Random message pools
# ---------------------------------------------------------------------------
# (name, gender)
INTRO_NAMES = [
    ("Shin-chan", "female"),
    ("Hanako-chan", "female"),
    ("Taro-kun", "male"),
]

WORK_OF_YANDERE = [
    "This looks like the work of a Yandere!",
    "There's only one explanation: there is a Yandere among us!",
    "This person seems to have been the victim of a Yandere!",
]

MURDER_MESSAGES = [
    "has been brutally murdered by <weapon>",
    "is dead, killed by <weapon>",
    "was taken out by <weapon>",
    "has been killed by <weapon>",
    "has been murdered by <weapon>",
    "is lying on the floor, murdered by <weapon>",
    "has been savagely killed by <weapon>",
    "was assassinated with <weapon>",
    "was eliminated by <weapon>",
    "was knocked off with <weapon>",
    "has been slain by <weapon>",
    "was wasted by <weapon>",
    "was done in by <weapon>",
]

WEAPONS = [
    "a crowbar", "an axe", "a sword", "dynamite", "a wrench", "a fork",
    "a giant plushie", "dihydrogen monoxide", "a machine gun", "a cheese grater",
    "a rolling pin", "a frying pan", "a staple gun", "a sledgehammer",
    "a major papercut", "a pineapple", "a box of gummy worms", "a giant snake",
    "Excalibolg", "a pretzel", "a death note", "a mecha", "a bowling ball",
    "AIDS", "a tentacle monster", "a tennis racket", "an exploding pen",
    "a cannon", "laser beams", "a hot glue gun", "a frisby",
    "a mutant bee sting", "a shark", "a yo-yo", "ESP", "a yak",
    "a box of starving, crazed weasels", "a shuriken", "a banana",
    "a thermal detonator", "a falling house", "a Masamune", "a mouse trap",
    "a walrus with a top hat", "fire", "lolicide", "cancer",
    "a hybrid vehicle", "lolipops", "poison cake", "a sugar overdose",
    "a Vulcan nerve pinch", "a rift in space-time", "the power of the void",
    "a rock", "a chicken gun", "the force", "a large hadron collider",
    "a silver bullet", "a carrier swarm",
]

INTRO_TEMPLATES = [
    "TAIHEN!! The loli village wakes up one morning to a horrible surprise: <intro-name> <murder-message>. <work-of-yandere>",
    "All the little lolis go to school one day and notice that <intro-name> seems to be missing. After school, you go to <his/her> house to check on <him/her>, and find that <intro-name> <murder-message>. <work-of-yandere>",
    "At 3:15 in the morning, the neighborhood lolis wake up to a scream. It sounds like <intro-name>! You all run to <intro-name>'s room and find that <intro-name> <murder-message>. <work-of-yandere>",
    "Today is <intro-name>'s birthday! And <intro-name>'s having ichigo cake! All the town's lolis eagerly come to <his/her> house, but they're met with a surprise: <intro-name> <murder-message>. <work-of-yandere>",
    "<intro-name> is a quiet, moe loli. But <intro-name>'s especially quiet today, because <intro-name> <murder-message>. <work-of-yandere>",
    "It's Christmas morning! <intro-name>'s into the living room and sees a great big present with their name on it. Full of excitement, <he/she> rips open the box and finds some sort of weird alarm clock attached to several red sticks. It proceeds to explode. <work-of-yandere>",
    "<intro-name> is riding merrily on the bus on the way to school. Little does <he/she> know it's rigged with hundreds of explosives. The bus explodes in a mighty inferno, and <intro-name>'s bits go flying everywhere. <work-of-yandere>",
    "All in <his/her> life, <intro-name> had been plagued by an illness that confined <intro-name> to their room. But today, <intro-name> decided to fulfill the dream: to risk it and go to school like all the other lolis. But <intro-name>'s lunch was poisoned and <he/she> died. <work-of-yandere>",
    "Everybody loves <intro-name>, except for whoever set <him/her> on fire last night. Now <intro-name> is charcoal. <work-of-yandere>",
    "<intro-name> is baking cookies! Everyone comes over to <his/her> house to taste the yummy treats. But where is <intro-name>? And what's that funny smell coming from the oven? Uh oh! It looks like it's <intro-name>-flavored cookies now. <work-of-yandere>",
    "<intro-name> is taking a shower. <He/She> begins <his/her> daily ritual of massaging <his/her> chest, hoping to grow breasts soon so <he/she> can finally confess to that special someone. But then <he/she> screams as the water temperature dramatically rises and quickly burns off all <his/her> flesh, leaving behind a loli skeleton. <work-of-yandere>",
    "<intro-name> has always been small, but <he/she> used to be taller than 1cm. At this new size, <he/she> was easily swallowed by the pet kitten <he/she> got for <his/her> birthday last week. What caused <him/her> to shrink anyway? <work-of-yandere>",
    "<intro-name> opens <his/her> shoe locker and finds a love letter! <he/she>'d never received a love letter before! It says <his/her> secret admirer will be waiting on the school rooftop. At the end of the day, <he/she> eagerly rushes to the roof, where <he/she> receives an axe to the face. <work-of-yandere>",
]


def roll_murder_message(rng):
    """A murder message with a random weapon filled in."""
    msg = rng.choice(MURDER_MESSAGES)
    return msg.replace("<weapon>", rng.choice(WEAPONS))


def make_intro_message(rng):
    name, gender = rng.choice(INTRO_NAMES)
    tpl = rng.choice(INTRO_TEMPLATES)
    subs = {
        "<intro-name>": name,
        "<murder-message>": roll_murder_message(rng),
        "<work-of-yandere>": rng.choice(WORK_OF_YANDERE),
        "<his/her>": "her" if gender == "female" else "his",
        "<him/her>": "her" if gender == "female" else "him",
        "<he/she>": "she" if gender == "female" else "he",
        "<He/She>": "She" if gender == "female" else "He",
    }
    for key, value in subs.items():
        tpl = tpl.replace(key, value)
    return tpl


def roll_spy_role(role, rng):
    """The role that spies would see for a player having `role`."""
    if role_base(role) in SPY_SPECIAL:
        return rng.choice(SPY_SPECIAL[role_base(role)])
    return role


def reveal_name(role):
    """The role a player is revealed as when using the reveal ability."""
    if role in REVEAL_SPECIAL:
        return REVEAL_SPECIAL[role]
    return role
