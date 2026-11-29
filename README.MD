# Yandere Bot

This README file is human-written.

Yandere is an IRC game similar to Werewolf. This repo hosts the source code of the IRC game bot.

This is an AI-assisted remake of the [Yandere IRC game bot hosted in Freenode](https://web.archive.org/web/20201112024407/https://freenodeanime.fandom.com/wiki/Yandere_Rules). The original one was written in PHP and was extremely buggy and it had stopped being hosted for years. This remake was created for bringing back the game to fellow ##anime users and for my exploration of AI-assisted programming.

The LLM model I used is Qwen3.8 27B Q6 (kv cache q8) via llama.cpp, with pi harness.

At first I manually wrote the specification in the specs/ folder. It took me hours to manually organize the old gameplay's log and [the old PHP source code](https://launchpad.net/yandere) and put them together into a specification document. Then I asked the LLM to review and revised my manually created specs. After that I asked the LLM to generate the code in Python.

Then I manually tested it and found a few bug and I asked the LLM to fix them.

In the end I figured out that it'd be quicker for me to work on the code on my own so I took over the codebase and modified it to my liking.

After updating the codebase, I didn't backport my updates to the specs/ so the specs is slightly outdated.

# To Play

Join ##anime-yandere on Libera.Chat. It requires at least 4 players. Run `!start` to start the game.

# Rules

There're two phases alternating, day and night. One of the players is Yandere and can kill someone at night. The remaining players need to figure out who's the Yandere and vote to lynch a person at day. To make the game more fun to play, some roles have special abilities.

## Roles

* civilian: good alignment, no ability
* janitor: good alignment, no ability, (can be upgraded to idol)
* tsundere: good alignment, no ability, (looks like a bad role to spies)
* tokokyohi: good alignment, hide once at night
* hikikomori^: good alignment, hide every night
* nurse: good alignment, guard once at night
* guardian^: good alignment, guard every night
* warrior: good alignment, kill once at night
* shogun^: good alignment, kill every night
* ronin: good alignment, kill once at day
* samurai^: good alignment, kill every day
* esper: good alignment, spy once at day
* spy^: good alignment, spy every night
* day spy^: good alignment, spy every day
* idol: good alignment, reveal once
* witness: good alignment, stalk once at night
* stalker^: good alignment, stalk every night
* snoop: good alignment, snoop once at night, (looks like a bad role to spies)
* detective: good alignment, snoop every night, (looks like a bad role to spies)
* sensei: good alignment, upgrade once at day
* shisho^: good alignment, upgrade every day
* trap: evil alignment, guard-safe, cannot kill at night, (looks like a good role to spies)
* yandere: evil alignment, kill every night
* yandere ronin^: evil alignment, kill every night, kill once at day
* psychic yandere: evil alignment, kill every night, spy once at day
* yandere spy^: evil alignment, kill every night, spy every day
* yandere senpai^: evil alignment, kill every night, upgrade once at day
* yandere doppelganger: evil alignment, kill every night, guard-safe
* cloaked yandere: evil alignment, kill every night, (looks like a good role to spies)
* cloaked psychic yandere^: evil alignment, kill every night, spy once at day, (looks like a good role to spies)
* baka ranger: neutral alignment$, no ability
* myth^: neutral alignment$, hide every night
* psychic idiot^: neutral alignment$, spy every day
* idiot savant^: neutral alignment$, upgrade every day
* null carrier^: neutral alignment$, kill every day

* ^ Top level roles. If upgraded, they'd become `<role>+` and gain "reveal" ability. Yandere doesn't reveal as evil role.
* $ neutral roles are also known as baka roles. They have no stake. They win no matter who wins.

## Upgrade

Upon upgrade, the upgraded target gets more powerful and can immediately use their newly gained day ability if they've got any.

Here's what the roles are upgraded to when the upgrade ability is used upon them:

| Role | Upgraded Role |
| ---- | ------------- |
| tsundere | civilian, snoop |
| civilian | tokokyohi, janitor, warrior, esper, witness, snoop, nurse |
| janitor | idol |
| tokokyohi | hikikomori |
| warrior | shogun, ronin |
| esper | day spy, spy |
| witness | stalker |
| snoop | detective |
| nurse | guardian |
| idol | ronin, sensei |
| ronin | samurai |
| sensei | shisho |
| trap | baka ranger^, cloaked yandere |
| yandere | cloaked yandere, psychic yandere, yandere doppelganger, yandere spy, yandere ronin, yandere senpai |
| cloaked yandere | cloaked psychic yandere |
| yandere doppelganger | cloaked yandere |
| psychic yandere | cloaked psychic yandere, yandere spy |
| baka ranger | psychic idiot, idiot savant, myth, null carrier |
 
^ If the trap got upgraded into baka ranger, the trap is no longer evil, so every one wins!

## Spying

There's night spy and day spy ability.

Spying can report correct information for most of the roles, except for the followings:

| Role | Spied Role |
| ---- | ---------- |
| tsundere | yandere, psychic yandere, yandere ronin, yandere senpai, yandere doppelganger, chocolate yandere^ |
| snoop | yandere, psychic yandere, yandere doppelganger, yandere senpai, vanilla yandere^ |
| detective | yandere, yandere spy, yandere doppelganger, strawberry yandere^ |
| cloaked yandere | civilian, tokokyohi, hikikomori, nurse, guardian, warrior, shogun, witness, stalker |
| cloaked psychic yandere | civilian, tokokyohi, hikikomori, nurse, guardian, warrior, shogun, witness, stalker |
| trap | civilian, tokokyohi, hikikomori, nurse, guardian, warrior, witness, snoop, detective |

^ chocolate/vanilla/strawberry yanderes aren't playable characters. If a spy had found one of these roles, those players are guaranteed to be safe

Safe roles of spying: idol, janitor, ronin, samurai, sensei, shisho, chocolate/vanilla/strawberry yanderes, baka roles

## Revealing

Reveal is a day ability to get the bot to announce your role. Both idol and upgraded top level roles have this ability.

However, upgraded top level yandere roles won't be revealed as such, including the following:

| Role | Revealed Role |
| ---- | ------------- |
| yandere spy+ | spy+ ^ |
| yandere senpai+ | shisho+ ^ |
| yandere ronin+ | samurai+ ^ |
| cloaked psychic yandere+ | guardian+ $ |

* ^ Unlike an actual spy, yandere spy can only spy once. Same goes for yandere senpai and yandere ronin. So don't get caught if you happened to be such a Yandere! :D
* $ Inconsistency in revealed role and its actual ability. Don't get caught! :D

Safe roles of revealing: idol, hikikomori, shogun, day spy, stalker, baka roles

## Other Abilities

* hide: prevents itself from getting killed at night
* guard: prevents the target from being killed at the night. However the player would die if he had guarded a yandere (except for guard-safe yanderes)
* night kill: single-handedly kill a player at night
* day kill: single-handedly kill a player at day
* stalk: check where certain player went to at night. However, it cannot tell what the player had done that night.
* snoop: check if the player is evil. Cannot tell between good and baka roles.
* guard-safe: For roles of bad alignment, this ability would prevents whoever guarding you from being killed

## Etiquette

* Dead player are not allowed to reveal any information related to the game
* Avoid copy-pasting bot log for sharing in-game information
* For sending PM, prefers using /notice over /msg so that the chat log wouldn't get everywhere

## Changes Made in the Remake

This remake is mostly the same as original. However, there's still some difference as listed here:

* In this remake, there's always just one Yandere in the game, regardless how many players there are. In practice it won't matter much because big games aren't common
* Some role had been slightly adjusted in the phase of ability use. For example, esper can now only spy once at day instead of being able to spy once either at day or at night
* Some yandere roles have been nerfed. Now that except for night kill, none of them can use their ability multiple times (except for yandere spy)
* Yandere now has night kill ability instead of having to vote to kill someone at night
* The role assignment mechanism had been revamped. New algorithm: 
	* There's always just one Yandere. The role get chosen for the yandere is random (even chance for all kind of yandere roles)
	* If there're 5+ players, there 50% chance that a neutral (baka) role would be generated. The baka role got chosen's 50% chance for baka ranger, another 50% chance for other baka roles.
	* For the remaining roles, they're of good alignment:
		* For each player, there's 50% chance that they'd have no ability (civilian, janitor or tsundere)
		* Another 50% chance that they'd get assigned to a random good role
		* After rolling, a total "ability score" is calculated among the good roles. Each one-time ability scores 1, multi-use scores 2. The total score among the good alignment players must be between `total_players*0.5` and `total_players` inclusive. Otherwise, a reroll would happen.
* Some minor changes in wordings and messages

# Technical Documentation

See `README-AI-GENERATED.MD`

# License

The copyright status of LLM-generated content is currently a massive legal gray area. Despite that I've taken over the codebase for maintenance via manual coding, this codebase started off with LLM-generated code. Therefore, I do not claim the ownership of this codebase.

While not likely, it's possible that this the LLM-generated code had copied source code from its training dataset word-to-word.

I also grabbed the message texts from the original Yandere Bot. I know its author and he probably wouldn't mind me using it. However, I have no clue on if he'd be with OK with you using it.

This repo is meant to be used for personal, non-commercial purpose only. I assume no liability on your usage of this repo.
