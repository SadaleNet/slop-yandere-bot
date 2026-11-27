# Introduction

This is an IRC game bot project called "Yandere". It's a multiplayer game similar to werewolf.

The game is divided into two phases, DAY and NIGHT.

There're three kinds of role alignments, good, evil and neutral.
Most players are of good alignment.
A few of the players are of evil alignment.

For the good players, their objective is to eliminate all evil players.
For the evil players, their objective is to eliminate all good players.
For the neutral players, they have no stakes and they win regardless which side wins.

During the day, all living players would discuss and vote to lynch one of the living players.

During the night, roles with night abilities can also use them and the ability is executed at the end of the night. If all roles with usable night ability had performed their action, the night ends. The timeout of the phase is 5 minutes.

The game always starts with day phase.

# Configuration

The following configurations are available:

* server: The IRC server to join
* channel: The IRC channel to join
* nick: The username of the bot
* password: The password of the bot for logging in with NickServ. Optional.
* command-prefix: A single-character prefix used for detecting command in public channel

They're to be supplied in an INI format file. It's passed into the program as an argument.

# Game State

* idle: No game has been running
* joining-window: The users can join the game but the game hasn't been started
* in-progress: The game is in-progress.

# Commands

There are two kinds of commands. Public commands and private commands.
For public commands, it's used in the public channel. the command is only taken if the command-prefix is specified.
For private commands, it's used with /notice.

## Command list:

Public commands (command prefix required):

* nicks: Highlight all users in the channel except the bot itself, to tell the users that a game is starting
* start: Switch to joining-window state if the game is in idle state. Allows 60 seconds for players to join. If other players use the start command during the joining-window, they join the game. If there aren't enough players, it'll wait for another 60 seconds. If there still aren't enough players, announce that there aren't enough players to start the game and in that case, the game won't be started and the game state returns to idle. When a player joins the game during the joining-window, the message "<nick> has joined the game! (<number of players> players so far)" would be sent to the public channel. If the player has already joined the game, the message "You have already joined the game." would be shown.
* join: Alias of start
* y: Alias of start
* hurry: Can only be used while the game state is in-progress. If 50% or more of the living players had run this command during the phase, the phase would end in 1 minute. If it happens during the day, the message "People are getting impatient! You all have 1 minute to cast your vote before the day ends. We're still waiting on <list of undecided players>" would be sent to the public channel. If it happens during the night, the message "People are getting impatient! The night roles have 1 minute to make their decisions before the night ends." would be sent to the public channel, and for the roles that have unspent ability for the night the bot would send "I need a decision from you." along with all of the <ability-notice> of the role via /notice. If the threshold of 50% has not been reached, the message "<nick> has hurried. (<number> more living players need to hurry to end the phase in 1 minute.)" would be sent to the public channel (using "player" instead of "players" when <number> is 1). If the player has already hurried, or the 1-minute countdown has already started, the message "You have already hurried." would be shown.
* vote <nick>: vote the username. When the player has cast their vote, this message would be shown: "<nick> has voted for <nick2>. <stats of the vote against each player, abstain and undecided>". The player can change their vote by re-issuing this command. The player can also vote for himself.
* abstain: The player chose to abstain from voting. This message would be shown: "<nick> had voted to abstain. <stats of the vote against each player, abstain and undecided>"
* terminate: If the yandere game is in-progress, force-stops the Yandere game. Anyone can use it.
* help: List the available public commands (command names only, no descriptions).

The format of "stats of the vote against each player, abstain and undecided" is as follows: "AliceX: 1, bobby_69: 2, Abstain: 3, Undecided: 1"

Private commands (command prefix not required):

* All commands related to ability are private. See `ability_description.tab` for the commands
* At the beginning of a phase in which an ability is available for use, or upon upgrade to a role with an unspent ability, the player is notified via /notice with the instruction of usage of the ability, including the command for using it and its effect.
* If the player had attempted to perform an ability that he couldn't do, he'd be informed of the reason (e.g. his role doesn't have such an ability, his ability had been consumed and cannot be used anymore, his ability has been used for the day and cannot be used until the next day)
* done: Can be used for choosing not to perform any further action at night so that the bot would not wait for the night action. Upon a successful done, the bot would reply "Understood, you will do nothing else this night."
* help: List the available private commands (command names only, no descriptions).
* vote or abstain: These commands are public only. If sent via /notice, the bot would reply "Voting is only available in the public channel: use <command-prefix>vote <nick> or <command-prefix>abstain."
* Unknown command: The bot would reply "Unknown command. Send 'help' to see the private commands."

Error messages:

* Private ability command sent in the wrong phase: "You cannot use your <ability> ability at <day/night>"
* start while the game state is in-progress: "There's already an on-going game."
* vote or abstain at night: "You cannot vote at night."
* vote or abstain coming from a non-living player: "You are not a living player."
* vote or abstain against a non-living player: "The <nick> you've specified is not a living player."
* Game command sent while no game is in progress: "There's no game going on right now."
* Commands sent by users who are not players in the game: "You are not in the game"
* Commands with missing/invalid arguments: "Invalid command format."
* Unknown public command: "Unknown command. Use <command-prefix>help."
* Invalid ability targets: Either "<nick> is not a living player" or "You cannot use an ability on yourself"
* For error message of public commands, prepend the message with "<nick>: "
* For `done` being used at day: "The done command can only be used at night."

# Roles and Abilities

* The list of roles and their alignment is available in `roles.tab`
* Their list of abilities is available in `role_ability_list.tab`. As for the "USAGE", once means that the ability can be used once per game. Multiple means once per phase. Passive means it's automatically applied. Please notice that some roles have no ability and are not listed in the file.
* The description and usage of each ability is available in `ability_description.tab`

# Start of Game

Upon the game starts, each player would be informed of its role, its ability and their usage.

The following messages are sent to the public channel:

* <introduction-message>
* "This game has <num-of-evil-players> yandere(s). It's your job to determine the yanderes."
* "This game starts at DAY. Discuss."
* Shows the list of current players in the game

introduction-message takes the following format: "<intro-message-prefix>"

intro-message-prefix is one of the followings chosen at random:

* TAIHEN!! The loli village wakes up one morning to a horrible surprise: <intro-name> <murder-message>. <work-of-yandere>
* All the little lolis go to school one day and notice that <intro-name> seems to be missing. After school, you go to <his/her> house to check on <him/her>, and find that <intro-name> <murder-message>. <work-of-yandere>
* At 3:15 in the morning, the neighborhood lolis wake up to a scream. It sounds like <intro-name>! You all run to <intro-name>'s room and find that <intro-name> <murder-message>. <work-of-yandere>
* Today is <intro-name>'s birthday! And <intro-name>'s having ichigo cake! All the town's lolis eagerly come to <his/her> house, but they're met with a surprise: <intro-name> <murder-message>. <work-of-yandere>
* <intro-name> is a quiet, moe loli. But <intro-name>'s especially quiet today, because <intro-name> <murder-message>. <work-of-yandere>
* It's Christmas morning! <intro-name>'s into the living room and sees a great big present with their name on it. Full of excitement, <he/she> rips open the box and finds some sort of weird alarm clock attached to several red sticks. It proceeds to explode. <work-of-yandere>
* <intro-name> is riding merrily on the bus on the way to school. Little does <he/she> know it's rigged with hundreds of explosives. The bus explodes in a mighty inferno, and <intro-name>'s bits go flying everywhere. <work-of-yandere>
* All in <his/her> life, <intro-name> had been plagued by an illness that confined <intro-name> to their room. But today, <intro-name> decided to fulfill the dream: to risk it and go to school like all the other lolis. But <intro-name>'s lunch was poisoned and <he/she> died. <work-of-yandere>
* Everybody loves <intro-name>, except for whoever set <him/her> on fire last night. Now <intro-name> is charcoal. <work-of-yandere>
* <intro-name> is baking cookies! Everyone comes over to <his/her> house to taste the yummy treats. But where is <intro-name>? And what's that funny smell coming from the oven? Uh oh! It looks like it's <intro-name>-flavored cookies now. <work-of-yandere>
* <intro-name> is taking a shower. <He/She> begins <his/her> daily ritual of massaging <his/her> chest, hoping to grow breasts soon so <he/she> can finally confess to that special someone. But then <he/she> screams as the water temperature dramatically rises and quickly burns off all <his/her> flesh, leaving behind a loli skeleton. <work-of-yandere>
* <intro-name> has always been small, but <he/she> used to be taller than 1cm. At this new size, <he/she> was easily swallowed by the pet kitten <he/she> got for <his/her> birthday last week. What caused <him/her> to shrink anyway? <work-of-yandere>
* <intro-name> opens <his/her> shoe locker and finds a love letter! <he/she>'d never received a love letter before! It says <his/her> secret admirer will be waiting on the school rooftop. At the end of the day, <he/she> eagerly rushes to the roof, where <he/she> receives an axe to the face. <work-of-yandere>

intro-name is one of the followings chosen at random: Shin-chan, Hanako-chan, Taro-kun (Remarks: Shin and Hanako are female, Taro is male)

work-of-yandere is one of the followings chosen at random:

* This looks like the work of a Yandere!
* There's only one explanation: there is a Yandere among us!
* This person seems to have been the victim of a Yandere!

In addition, the game also sends /notice to each of the players for telling them their role, the role's feature and the usage of the abilities if any. Here's the format:

* First /notice: "You are <role>. <MESSAGE as shown in roles.tab> <usage-information (if the player has any abilities)>"
* Additional /notice for each non-passive ability: "<ability-notice>"

Here's the format of ability-notice: "To use your <ability-name> ability, run /notice <bot-nick> <command mentioned in ability_description.tab>"

# End of Game

The game ends either when all evil players had been eliminated, or when the number of evil players is greater than or equal to the non-evil players, or when the terminate command is used. This condition can happen at any time during the day, or at the end of the night.

When the game's ended, it shows one of the following messages:

* Good or neutral wins: "Congratulations! The last yandere has been defeated!"
* Evil wins: "Game over! The yandere wins!"
* Terminated: "Game over! The game has been forcefully terminated!"

Finally it shows the role of all of the players (regardless if dead or not) in the following format:

* If there's only one player having the role: "<role>: <nick>"
* If there's multiple players having the role: "<role>: <nick1>, <nick2>, <nick3>..."

# Role Assignment

The minimum amount of players of the game required is 4.

At the beginning of the game, the roles are assigned by the following method:

* There's only one evil role. One of the evil roles is randomly chosen with even chance. Evil roles with a day kill (yandere ronin) would not be assigned in games with fewer than 5 players
* For games with 5 or more players, there's 50% of chance to have one neutral role. The chance of which neutral role being chosen is random with even chance. The neutral role is chosen with 50% chance of a role with no ability, and 50% chance of a role with at least one ability
* For the remaining players, they're of good roles. They'd be assigned random roles (each with 50% chance of a role with no ability, and 50% chance of a role with at least one ability) but the bot would calculate a score of "total ability score". The score is +1 for each good player having an one-time-use ability or passive ability, and +2 for each good player having a multiple use ability. The total ability score of the good players must be between <number of players>*0.5 and <number of players>, inclusive. The <number of players> includes all players (good, neutral and evil). Multiple players can have the same role.

# Death message

Here's the death message's format:

* For good and neutral roles: "<nick>, who is NOT a yandere, <murder-message>."
* For evil roles: "<nick>, who is a yandere, <murder-message>."

murder-message is one of the following chosen at random:

* has been brutally murdered by <weapon>
* is dead, killed by <weapon>
* was taken out by <weapon>
* has been killed by <weapon>
* has been murdered by <weapon>
* is lying on the floor, murdered by <weapon>
* has been savagely killed by <weapon>
* was assassinated with <weapon>
* was eliminated by <weapon>
* was knocked off with <weapon>
* has been slain by <weapon>
* was wasted by <weapon>
* was done in by <weapon>

weapon is one of the followings chosen at random: a crowbar, an axe, a sword, dynamite, a wrench, a fork, a giant plushie, dihydrogen monoxide, a machine gun, a cheese grater, a rolling pin, a frying pan, a staple gun, a sledgehammer, a major papercut, a pineapple, a box of gummy worms, a giant snake, Excalibolg, a pretzel, a death note, a mecha, a bowling ball, AIDS, a tentacle monster, a tennis racket, an exploding pen, a cannon, laser beams, a hot glue gun, a frisby, a mutant bee sting, a shark, a yo-yo, ESP, a yak, a box of starving, crazed weasels, a shuriken, a banana, a thermal detonator, a falling house, a Masamune, a mouse trap, a walrus with a top hat, fire, lolicide, cancer, a hybrid vehicle, lolipops, poison cake, a sugar overdose, a Vulcan nerve pinch, a rift in space-time, the power of the void, a rock, a chicken gun, the force, a large hadron collider, a silver bullet, a carrier swarm

(Remarks: The typo Excalibolg is intentional. It's a reference to a weapon in an anime.)

# Day phase

At the beginning of the day, it shows the list of current players in the game.

Except for the start of the game, one of the following messages would also be shown:

* No one's dead:
	* "The dawn comes, and it seems everyone survived the night."
* Someone's dead:
	* "Morning comes with the stench of death."
	* Also show the death messages. If multiple players had been killed, show multiple death messages

If the game ended at the end of the night (no day follows), these death messages would still be shown, after the game-over announcement and the role reveal.

During the day, all players would discuss and vote to lynch one of the living players. At first, all players are voting for "undecided". The player can choose to either vote for a living player or vote to abstain.
At the end of the day, if 50% or more of the living players have voted a certain player, that player would be lynched. If it's a tie, no one would be lynched. One of the following messages would be shown:

* No one got lynched "No one was lynched."
* Someone evil got lynched "You lynch <nick>, and it turns out <nick> was a yandere!"
* Someone good or neutral got lynched "You lynch <nick>, and it turns out <nick> was NOT a yandere!"

If a day kill happened, a death message would be shown immediately and whoever had voted for the killed player would become voting for "undecided".

Roles with day abilities can also use them and the ability has immediate effect. The day ends after all living players had voted. The timeout of the phase is 15 minutes.

# Night phase

At the beginning of the night, it shows the list of current players in the game.

It also shows the following message: "Night time falls. If you have a night role, send this bot your action or say done via /notice"

Night actions are queued and resolved simultaneously at end of the night.

When a night action is accepted, the bot would confirm it via /notice: "Your <ability> on <nick> will be executed at the end of the night." For the target-less hide ability, the confirmation is "You will be hidden from night killers this night." This confirmation is separate from the Night Kill Failure rule: it only confirms that the action was queued, and no feedback is given if the kill later fails.

# Upgrading

See `upgrade.tab` for the upgrade mapping. If there're multiple choices, the choice would be random.

Upon upgrade, the bot would announce that the player had been upgraded in the public channel. The ability and usage of the role would be sent to the player via /notice. If the upgraded player has an ability usable at day, it can be used immediately.

If the upgrade had got rid of all evil roles (e.g. the only trap in the game upgraded into baka ranger), the game ends.

Some roles are top-level as specified in `roles.tab`. Upgrading a top level role would grant the role a "reveal" ability (that can be used once only) and the role would become <role_name>+. The upgraded top level role cannot be further upgraded.

# Spying

Most of the roles would report accurate role information upon being spied. However, there're some exceptions. See `spying_special.tab` for a full listing.

When a role is assigned, the player's spy-role is assigned at the same time. That'd be the role that the spy would see. Upon upgrade of the role, the spy-role would be rerolled.

For day spying ability, the result is reported immediately. For night spying, the result is reported at the end of the night if the player using the ability survives the night. Here's the reported message via /notice: "<nick> is a <role>"

chocolate yandere, vanilla yandere and strawberry yandere aren't a playable role. If spying reveals a player as such, the spy knows that the player must be of good alignment. No need to explicitly mention that in the /notice message because the player would know about that by reading the documentations.

# Snooping

The result is reported at the end of the night if the player using the ability survives the night. Here's the reported message via /notice: "<nick> <is/is not> evil."

# Stalking

The result is reported at the end of the night if the player using the ability survives the night. Here's the reported message via /notice: "<nick> had visited <nick2> last night" or "<nick> did not visit anyone."

# Night Kill Failure

In case of failure of night kill (guard or hide used), no feedback message would be given via /notice. The victim would not be told that someone attempted to kill him either.

# Revealing

For roles with reveal ability, when used, the bot would say "<nick> is revealed as <role>!". If the role has a "+" on it, the "+" would be shown as a part of the role.

The evil roles with reveal ability are revealed as good roles as shown in `reveal_special.tab`. If the role with reveal ability hasn't been mentioned in `reveal_special.tab`, it'd be revealed as the actual role.

# Player leaving mid-game

For simplicity, the bot can assume that no player would ever leave mid-game. In case the player actually leave, the bot can still assume that the player is still in the game.
