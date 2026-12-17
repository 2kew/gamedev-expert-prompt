# Game systems vocabulary

Baseline suggestions only. Check the fit before building.

## Enemy and companion AI

| Term | What someone might ask for |
| --- | --- |
| Patrol route | Have guards walk the same circuit between alarms. |
| Behavior tree | Let enemies check a list of priorities and do the first that fits. |
| Utility AI | Have each character score its options and pick the most useful one. |
| Goal-oriented action planning | Give enemies a goal and let them work out the steps. |
| Pathfinding | Make characters find their way around walls to reach me. |
| Steering behaviors | Make creatures smoothly chase, avoid and follow things. |
| Flocking | Make the birds move together like a real flock. |
| Blackboard | Let one enemy's systems share notes about what it knows. |
| Squad tactics | Have some soldiers pin me down while others move up. |
| Threat table | Make the monster attack whoever has bothered it most. |
| Aggro radius | Enemies should only attack when I get this close. |
| Leashing | Make monsters give up and go home if I run far enough. |
| Kiting | Let archers back away while they keep shooting at me. |
| Attack token | Only let two enemies attack me at once while others wait. |
| Morale system | Make enemies panic and run when their leader dies. |
| Companion AI | Give me a partner who helps without getting in the way. |
| Influence map | Let the computer see which areas each side controls. |
| Barks | Have enemies shout short lines about what they are doing. |

## Stealth and detection

| Term | What someone might ask for |
| --- | --- |
| Vision cone | Guards should only see what is in front of them. |
| Line of sight | Guards should never see me through walls. |
| Detection meter | Fill a warning bar before a guard fully spots me. |
| Alert states | Guards should go from calm to suspicious to hunting me. |
| Noise propagation | Loud footsteps should reach guards in the next room. |
| Distraction item | Let me throw a bottle to pull a guard away. |
| Disguise system | Let me wear a uniform so most staff ignore me. |
| Social stealth | Let me hide by blending into a crowd. |
| Body discovery | Guards should react when they find someone I knocked out. |
| Search pattern | After losing me, guards should check nearby hiding places. |
| Hiding spot | Let me climb into lockers when someone is coming. |
| Takedown | Let me quietly knock out a guard from behind. |
| Restricted area | Some rooms should get me in trouble just for being there. |

## Encounter design

| Term | What someone might ask for |
| --- | --- |
| Enemy archetype | Give each enemy one clear job, like rushing or blocking. |
| Enemy composition | Mix enemy types so each fight asks something different. |
| Wave spawning | Send enemies in groups with a short break between them. |
| Spawn point | Pick where enemies appear so they never pop up beside me. |
| Spawn trigger | Start the ambush when I step into the room. |
| Boss phase | Change how the boss fights when its health gets low. |
| Enrage timer | Make the boss get brutal if the fight drags on. |
| Miniboss | Put a tougher enemy halfway through the dungeon. |
| Elite enemy | Sometimes give a normal enemy extra powers and better rewards. |
| Adds | Have smaller enemies join in during the boss fight. |
| Arena lock | Shut the doors until everything in the room is beaten. |
| Encounter table | Roll from a list to decide which monsters I meet. |
| Random encounter | Surprise me with fights while I cross the map. |
| Choke point | Give me a narrow doorway where I can hold them off. |
| Environmental hazard | Put fire and spikes in the room for everyone to avoid. |
| Monster closet | Hide enemies behind a wall that opens after I pass. |
| Optional encounter | Let me skip the hard fight if I am not ready. |
| Horde mode | Let me survive endless enemies that keep getting harder. |

## Game loops and pacing

| Term | What someone might ask for |
| --- | --- |
| Core loop | Work out the few actions players repeat the whole game. |
| Compulsion loop | Make each reward lead straight into wanting the next one. |
| Positive feedback loop | Let a small lead grow so matches end quickly. |
| Negative feedback loop | Help whoever is behind so matches stay close. |
| Session length | Make one round fit into a ten minute break. |
| Difficulty curve | Make the game get harder steadily without sudden jumps. |
| Difficulty spike | Find the level where everyone suddenly gets stuck. |
| Flow state | Keep it hard enough to absorb me but not frustrate me. |
| Intensity curve | Follow big exciting moments with quiet ones. |
| Onboarding | Teach new players the basics in the first few minutes. |
| Risk and reward | Offer better prizes for taking the dangerous way. |
| Meaningful choice | Make every option worth picking for a real reason. |
| Dominant strategy | One tactic beats everything, so please fix that. |
| Press your luck | Let me keep going for more or stop and keep it. |
| Fail state | Decide exactly what makes the player lose. |
| Win condition | Tell me clearly what I need to do to win. |
| New game plus | Let me start over with my gear against tougher enemies. |

## Level design

| Term | What someone might ask for |
| --- | --- |
| Greybox | Build the level from plain blocks so we can test it. |
| Critical path | Mark the main way through without any side trips. |
| Breadcrumbing | Lead me forward with a trail of coins or lights. |
| Leading lines | Use pipes and roads to point my eyes at the exit. |
| Landmark | Put a tall tower somewhere so I always know where I am. |
| Lock and key | Make me find the right item to open each door. |
| Shortcut | Open a door back to the start once I get through. |
| Soft lock | Make sure I can never get trapped with no way out. |
| Point of no return | Warn me before I enter somewhere I cannot leave. |
| Safe room | Give me a quiet place to rest where nothing attacks. |
| Vista | Show me the castle from a cliff before I travel there. |
| Verticality | Let me use rooftops and basements as well as the street. |
| Sightline | Control how far players can see down each hallway. |
| Set piece | Build one huge memorable scene like a collapsing bridge. |
| Hub and spoke | Use one central area that leads out to each level. |
| Kishotenketsu structure | Introduce a platform, complicate the jumps, twist the rule, then combine everything. |

## World design and exploration

| Term | What someone might ask for |
| --- | --- |
| Open world | Let me go anywhere from the start in any order. |
| Biome | Split the world into deserts, forests and snowy areas. |
| Points of interest | Scatter interesting places so there is always something nearby. |
| Fast travel | Let me jump back to places I already visited. |
| Day and night cycle | Make the sun set and change what happens after dark. |
| Dynamic weather | Let storms roll in and affect how I play. |
| Level scaling | Make enemies everywhere match how strong I am. |
| Backtracking | Give me good reasons to return to older areas. |
| Sequence breaking | Let clever players reach places earlier than planned. |
| Secret area | Hide rooms behind walls for curious players to find. |
| Collectible | Hide little trinkets around the map for me to gather. |
| Environmental storytelling | Show what happened here through objects instead of words. |
| World event | Make something big happen in the world now and then. |
| Safe zone | Keep the town free from any fighting. |
| Faction territory | Let different groups own parts of the map. |
| Map reveal | Let me climb a tower to fill in the local map. |
| Overworld | Give me a big map that connects towns and dungeons. |

## Procedural generation

| Term | What someone might ask for |
| --- | --- |
| World seed | Let friends type a code to get the same world. |
| Noise function | Make hills look natural instead of randomly bumpy. |
| Heightmap | Use a picture where brighter spots become taller ground. |
| Cellular automata | Grow caves that look rough and natural from random dots. |
| Binary space partitioning | Keep splitting the map into smaller boxes to place rooms. |
| Wave function collapse | Fill the map with tiles that always match their neighbors. |
| Random walk | Carve a cave by wandering around and digging as it goes. |
| Voronoi diagram | Divide the land into uneven regions around scattered points. |
| Poisson disk sampling | Scatter trees randomly but never too close together. |
| Prefab room | Shuffle rooms we built by hand into a new layout. |
| Generation constraint | Make sure every random level has a way to the exit. |
| Shape grammar | Use simple rules that keep adding parts to make buildings. |
| Graph grammar | Grow dungeons by repeatedly replacing simple room connections with more complex patterns. |
| Shuffle bag | Deal out random results without long unlucky streaks. |
| Weighted random | Make some results come up more often than others. |
| Chunk-based world | Create the world piece by piece as I explore. |
| Daily seed | Give everyone the same random challenge each day. |

## Narrative structure

| Term | What someone might ask for |
| --- | --- |
| Three-act structure | Give the story a setup, a struggle and an ending. |
| Inciting incident | Start with an event that forces the hero to act. |
| Character arc | Make the hero change because of what happens to them. |
| Foreshadowing | Drop small hints about the betrayal before it happens. |
| Plot twist | Surprise players with a reveal that changes everything. |
| Multiple endings | Finish the story differently depending on what I did. |
| Narrative foldback | Let choices split the story, then bring it back together. |
| Illusion of choice | Make choices feel big even if the plot stays the same. |
| Player agency | Make me feel my decisions really steer the story. |
| Ludonarrative dissonance | The hero acts kind in scenes but hurts everyone in play. |
| Silent protagonist | Keep the hero quiet so players can imagine themselves. |
| Unreliable narrator | Have the storyteller lie so players start to doubt them. |
| Frame story | Tell the adventure as someone remembering it years later. |
| Codex | Keep a book of background facts I unlock by exploring. |
| Audio log | Leave recordings around that tell me what happened. |
| Cold open | Start in the middle of the action before explaining anything. |
| Epilogue | Show what happened to everyone after the final battle. |
| Story beat | List the key moments each chapter has to hit. |

## Quests and dialogue

| Term | What someone might ask for |
| --- | --- |
| Main quest | Give me one big story goal to follow throughout. |
| Side quest | Add smaller optional jobs for people I meet. |
| Fetch quest | Have someone ask me to bring back an item. |
| Escort quest | Make me protect a traveler until they arrive safely. |
| Quest chain | Link several jobs so each one leads to the next. |
| Quest giver | Let villagers offer me jobs when I talk to them. |
| Bounty board | Put up a board with small paid jobs to choose from. |
| Timed quest | Make me finish this job before sunset or it fails. |
| Quest prerequisite | Only offer this job after I finish an earlier one. |
| Dialogue tree | Let me pick replies that lead to different answers. |
| Hub dialogue | Let me ask questions in any order and come back for more. |
| Skill check | Roll against my charm to see if my lie works. |
| Karma system | Track whether I act good or evil. |
| Reputation system | Make towns treat me better after I help them. |
| Interrogation | Let me question a suspect and catch them lying. |
| Evidence board | Let me connect clues to work out who did it. |

## Progression and unlocks

| Term | What someone might ask for |
| --- | --- |
| Experience points | Give me points for winning that help me grow stronger. |
| Level cap | Set a highest level that nobody can go past. |
| Skill tree | Let me choose new abilities along branching paths. |
| Tech tree | Make me research basic tools before advanced ones. |
| Milestone leveling | Level me up at story moments instead of for kills. |
| Unlockable | Give me new characters as I keep playing. |
| Achievement | Give me a badge for doing something special. |
| Prestige system | Let me reset my progress for a permanent bonus. |
| Catch-up mechanic | Help people who started late reach the others faster. |
| Diminishing returns | Make each extra point help a little less than before. |
| Power creep | Newer items keep making the old ones useless. |
| Respec | Let me undo my skill choices and pick again. |
| Soft cap | Slow my gains a lot after a certain point. |
| Grind | Players have to repeat the same fight too many times. |
| Star rating | Give me up to three stars for how well I did. |

## RPG stats and builds

| Term | What someone might ask for |
| --- | --- |
| Attribute | Give characters strength, speed and wisdom numbers. |
| Derived stat | Work out my health from my toughness automatically. |
| Character class | Let me pick between a knight, a thief and a wizard. |
| Multiclassing | Let me mix two jobs on the same character. |
| Perk | Let me pick a small permanent bonus when I level up. |
| Trait | Give each character a quirk that helps and hurts them. |
| Passive ability | Give me a bonus that always works without pressing anything. |
| Status effect | Let attacks leave enemies poisoned, asleep or frozen. |
| Buff | Let me drink something that makes me stronger for a while. |
| Debuff | Let me curse an enemy so it gets weaker. |
| Elemental affinity | Give my fire mage a bonus when casting fire spells. |
| Damage resistance | Make some armor better against heat or poison. |
| Saving throw | Give me a lucky roll to avoid the worst of a spell. |
| Dice pool | Roll more dice the better I am at something. |
| Point buy | Give me points to spend on my starting abilities. |
| Min-maxing | Players dump everything into one strength and ignore the rest. |
| Glass cannon | Let me play someone who hits hard but breaks easily. |
| Party composition | Make me build a team that covers each other's weak spots. |

## Game economies

| Term | What someone might ask for |
| --- | --- |
| Resource faucet | List every way new money comes into the game. |
| Soft currency | Give me common coins I earn just by playing. |
| Hard currency | Let me buy premium gems with real money. |
| Inflation | Everyone is rich now and prices mean nothing. |
| Supply and demand | Make prices rise when lots of people want something. |
| Vendor | Let me sell junk to a shopkeeper for a fair price. |
| Buyback | Let me get back something I sold by mistake. |
| Bartering | Let me trade goods directly without using money. |
| Upkeep cost | Make me pay a little every day to keep my army. |
| Opportunity cost | Make buying one thing mean giving up another. |
| Price scaling | Make each extra copy cost more than the last. |
| Interest | Pay me a bonus for saving my money each round. |
| Debt | Let me borrow money now and pay back more later. |
| Wallet cap | Limit how much money I can carry at once. |
| Trade route | Let me earn money by carrying goods between towns. |

## Loot and items

| Term | What someone might ask for |
| --- | --- |
| Loot table | Decide what each monster can drop and how often. |
| Drop rate | Make the rare sword show up less often. |
| Rarity tier | Color items so I can tell common from legendary. |
| Pity timer | Promise me a good drop after enough bad luck. |
| Random affix | Give found weapons random bonuses so each is different. |
| Item set bonus | Reward me for wearing matching pieces together. |
| Unique item | Make one special ring with a power nothing else has. |
| Item level | Give gear a number that shows how strong it is. |
| Smart loot | Mostly drop things my character can actually use. |
| Treasure chest | Put a box of goodies at the end of the cave. |
| Boss key | Make me find a special key before the last room. |
| Consumable | Give me potions that are used up when I drink them. |
| Socketing | Let me put gems into my sword for extra powers. |
| Item identification | Keep found items a mystery until I check them. |
| Cursed item | Give me a strong item that comes with a nasty catch. |
| Salvage | Let me break old gear into useful parts. |

## Crafting and gathering

| Term | What someone might ask for |
| --- | --- |
| Crafting recipe | Tell me which ingredients make a healing potion. |
| Recipe discovery | Let me mix things and learn what they make. |
| Crafting station | Make me use a forge to build metal tools. |
| Crafting queue | Let me line up several items to be made in order. |
| Resource node | Put rocks around the map that I can mine. |
| Node respawn | Make chopped trees grow back after a few days. |
| Tool tier | Make me need a better pickaxe for harder rock. |
| Refining | Turn raw ore into bars before I can use it. |
| Blueprint | Let me find plans that teach me new things to build. |
| Enchanting | Let me add magic powers to gear I already own. |
| Item upgrade | Let me spend materials to make my favorite sword stronger. |
| Alchemy | Let me brew herbs together to get strange effects. |
| Cooking system | Let me combine ingredients into meals that help me. |
| Fishing minigame | Make catching a fish a small test of skill. |
| Foraging | Let me pick berries and mushrooms as I walk around. |

## Survival

| Term | What someone might ask for |
| --- | --- |
| Hunger meter | Make me eat regularly or start getting weak. |
| Fatigue | Make me slower and clumsier if I never sleep. |
| Exposure | Make me freeze in the snow without warm clothes. |
| Sanity meter | Make my character see strange things when scared too long. |
| Item durability | Make tools wear out and break after lots of use. |
| Food spoilage | Make meat go bad if I leave it too long. |
| Encumbrance | Slow me down when I carry too much. |
| Inventory management | Make me choose what to keep in a small bag. |
| Resource scarcity | Keep supplies low so every bullet matters. |
| Base building | Let me build a shelter piece by piece. |
| Structural integrity | Make buildings collapse if nothing holds them up. |
| Infection | Make an untreated bite slowly make me sicker. |
| Injury system | Make a broken leg need a splint, not just food. |

## Management and automation

| Term | What someone might ask for |
| --- | --- |
| Production chain | Turn wheat into flour and flour into bread. |
| Bottleneck | Show me which machine is holding everything up. |
| Conveyor belt | Let me move items between machines on moving tracks. |
| Logistics network | Let robots carry supplies wherever they are needed. |
| Power grid | Make machines need electricity from connected generators. |
| Worker assignment | Let me choose who farms and who builds. |
| Job priority | Have my people put out fires before they clean. |
| Storage capacity | Make me build more warehouses when stock fills up. |
| Stockpile | Let me mark an area where workers drop materials. |
| Maintenance | Make old machines break unless someone looks after them. |
| Research queue | Let me line up the next few things to study. |
| Zoning (city building) | Let me mark land for homes, shops or factories. |
| Adjacency bonus | Make a bakery do better next to a mill. |
| Idle progression | Keep producing resources while the game runs without my input. |
| Offline earnings | Show what I made since I last played. |

## Simulation and life sims

| Term | What someone might ask for |
| --- | --- |
| Needs system | Make people get hungry, lonely and tired over time. |
| Mood system | Make workers slow down when they are unhappy. |
| Agent-based simulation | Give every citizen their own home, job and plans. |
| Time controls | Let me pause or speed up the days. |
| Crop growth | Make plants grow through stages if I water them. |
| Seasons | Change which crops grow in spring, summer and autumn. |
| Animal husbandry | Let me raise chickens and collect their eggs. |
| Breeding system | Let me pair creatures and pass on their best features. |
| Genetic inheritance | Make babies take looks and talents from both parents. |
| Gift giving | Let me win people over with presents they like. |
| Romance option | Let me date and marry someone in town. |
| Rumor system | Make news of what I did spread between villagers. |
| Ecosystem simulation | Make wolves hunt rabbits and rabbits eat the grass. |
| Population dynamics | Make the town grow when life is good. |
| Pet care | Make me feed and play with my dog each day. |
| Generational play | Let me continue as my child when I grow old. |

## Strategy and tactics

| Term | What someone might ask for |
| --- | --- |
| Turn-based | Let each side move one after the other. |
| Simultaneous turns | Let everyone plan in secret and then move together. |
| Initiative order | Let faster characters take their turns first. |
| Build order | Plan the best first few things to build. |
| Unit counter | Make spears beat horses and horses beat archers. |
| Army supply limit | Limit how many soldiers I can have at once. |
| Rally point | Send new soldiers to a spot I choose. |
| Territory control | Reward me for holding areas of the map. |
| Zone of control | Stop units from slipping past nearby enemies. |
| Terrain modifier | Make forests safer and swamps slower to cross. |
| High ground advantage | Give my archers a bonus for standing on a hill. |
| Cover bonus | Make walls and crates lower the chance I get hit. |
| Hit chance | Show how likely my shot is to land. |
| Overwatch | Let a soldier wait and shoot whoever moves next. |
| Opportunity attack | Punish anyone who walks away from a close fight. |
| Diplomacy | Let me make deals, threats and treaties with rivals. |
| Attrition | Wear armies down when they march without supplies. |
| Tower placement | Let me set up defenses along the path enemies take. |
| Siege | Let me surround a city until it gives up. |

## Puzzle design

| Term | What someone might ask for |
| --- | --- |
| Match-three | Let me line up three of the same gem to clear them. |
| Block pushing | Let me shove crates onto the right floor tiles. |
| Pressure plate | Open the door while something heavy sits on the switch. |
| Sliding puzzle | Let me slide tiles around until the picture is right. |
| Logic grid | Let me work out who owns what from a few clues. |
| Sequence puzzle | Make me press the stones in the correct order. |
| Pattern recognition | Make me spot the rule behind a row of symbols. |
| Cipher | Hide a message in a secret code I can crack. |
| Light beam puzzle | Let me turn mirrors to bounce a beam to a target. |
| Pipe puzzle | Let me rotate pieces until water reaches the end. |
| Physics puzzle | Let me use weight and balance to solve the room. |
| Inventory puzzle | Make me use the right item on the right object. |
| Hidden object | Make me find small things in a messy picture. |
| Escape room | Lock me in a room full of connected clues. |
| Red herring | Add a false clue that sends people the wrong way. |
| Aha moment | Make the answer click and feel obvious afterward. |
| Hint system | Offer a small nudge when I have been stuck too long. |
| Undo button | Let me take back my last move without restarting. |

## Board and card game rules

| Term | What someone might ask for |
| --- | --- |
| Card draw | Let me take new cards at the start of my turn. |
| Hand limit | Make me throw away extra cards when I hold too many. |
| Mulligan | Let me swap a bad starting hand for a new one. |
| Discard pile | Keep used cards in a stack I can look through. |
| Mana curve | Balance cheap and expensive cards so early turns work. |
| Card drafting | Let players pick one card and pass the rest along. |
| Trick-taking | Have everyone play a card and the highest wins the round. |
| Trump suit | Let one suit beat all the others. |
| Set collection | Give more points for gathering matching cards. |
| Worker placement | Let players claim spots on the board with their pieces. |
| Engine building | Let my cards feed each other until I earn loads. |
| Area majority | Give points to whoever has the most pieces in a region. |
| Tile placement | Let players build the map by laying down matching pieces. |
| Auction | Let players bid against each other for the best card. |
| Roll and move | Throw a die and go that many spaces. |
| Hidden role | Secretly make one player the traitor. |
| Bluffing | Let players lie about their cards and risk being caught. |
| Victory points | Count up points at the end to see who won. |
| Kingmaking | A losing player can decide who wins, and that feels unfair. |

## Rhythm game rules

| Term | What someone might ask for |
| --- | --- |
| Note chart | Lay out which buttons to press for this song. |
| Timing window | Decide how early or late a press still counts. |
| Judgment tier | Show perfect, good or miss for every press. |
| Hold note | Make me keep the button down for the long notes. |
| Note density | Add more notes to make the harder version busier. |
| Syncopation | Put some presses between the main beats. |
| Combo counter | Count how many notes I hit without missing. |
| Score multiplier | Give me more points while my streak keeps going. |
| Full combo | Celebrate when I finish a song with no misses. |
| Life gauge | End the song early if I miss too many notes. |
| Call and response | Play a pattern and have me copy it back. |

## Genre-specific mechanics

| Term | What someone might ask for |
| --- | --- |
| Lap system | Make racers go around the track three times. |
| Qualifying round | Use a timed lap to decide who starts in front. |
| Salary cap | Limit how much my team can spend on players. |
| Player scouting | Let me search for young talent to join my team. |
| Season mode | Play a full year of matches with a final at the end. |
| Stalker enemy | Have one monster hunt me that I can never kill. |
| Jump scare | Make something burst out when players least expect it. |
| Lane defense | Send enemies down set rows that I have to protect. |
| Auto-battler | Let me set up a team and watch it fight alone. |
| Monster collecting | Let me catch creatures and build a team with them. |
| Endless runner | Keep me running forever until I hit something. |
| Time trial | Let me try to finish the course as fast as possible. |
