# Technology, presentation and multiplayer vocabulary

Baseline suggestions only. Check the fit before building.

## HUD and on-screen information

| Term | What someone might ask for |
| --- | --- |
| Heads-up display | Keep health and ammo visible while I play. |
| Diegetic interface | Show my oxygen on the suit itself instead of the screen edge. |
| Minimap | Put a small map in the corner showing what is nearby. |
| Compass bar | Show which direction I am facing along the top of the screen. |
| Waypoint marker | Put a marker in the world where I need to go. |
| Off-screen indicator | Show an arrow when my teammate is outside my view. |
| Damage direction indicator | Show me which side I am being hit from. |
| Floating damage numbers | Pop up how much damage each hit did above the enemy. |
| Health bar | Show how much life each enemy has left. |
| Boss health bar | Show a big named life bar during major fights. |
| Buff icons | Show small pictures of the effects currently active on me. |
| Objective tracker | Keep my current goals listed at the side of the screen. |
| Kill feed | List who just defeated whom in the corner. |
| Contextual HUD | Hide the health display until I get hurt. |
| HUD customization | Let me move and resize the things on my screen. |
| Safe area | Keep text away from screen edges that some televisions cut off. |

## Menus and interaction

| Term | What someone might ask for |
| --- | --- |
| Radial menu | Let me hold a button and pick an item from a circle. |
| Pause menu | Let me stop the game and change settings or quit. |
| Tooltip | Explain an item when I hover over it. |
| Modal dialog | Make me answer this question before I can do anything else. |
| Confirmation prompt | Ask me before I sell something rare. |
| Hold to confirm | Make me hold the button so I do not delete things accidentally. |
| Breadcrumb navigation | Show the path of menus I took to get here. |
| Tabbed navigation | Let me flip between inventory, map and quests with shoulder buttons. |
| Item comparison | Show how this helmet differs from the one I am wearing. |
| Inventory sorting | Let me arrange my items by type, value or newest. |
| Search filter | Let me type a name to find an item quickly. |
| Drag and drop | Let me pull items into slots with the mouse. |
| Notification badge | Put a dot on menus that have something new. |
| Toast notification | Show a brief message that disappears by itself. |
| Button prompt | Show which button opens the door when I stand near it. |
| Focus state | Make it obvious which menu option I have selected. |
| Progressive disclosure | Show the basic options first and keep advanced ones tucked away. |
| Responsive layout | Make the menus fit phones, monitors and televisions. |

## Onboarding and guidance

| Term | What someone might ask for |
| --- | --- |
| Interactive tutorial | Teach me by letting me try each action myself. |
| Contextual tutorial | Explain swimming the first time I reach deep water. |
| First-time user experience | Make the first few minutes welcoming and clear for newcomers. |
| Skippable tutorial | Let returning players jump past the lessons. |
| Tutorial replay | Let me go back through the lessons whenever I want. |
| Practice mode | Give me a safe place to try moves without losing. |
| Graduated hints | Start with a vague clue and get more specific if needed. |
| Loading screen tips | Show useful advice while I wait for the next area. |
| In-game encyclopedia | Let me look up creatures and rules I have already seen. |
| Move list | Show all my attacks and their buttons in one place. |
| Affordance | Make things I can use look like I can use them. |
| Signifier | Add a clear visual clue that this ledge can be climbed. |
| Cognitive load | Stop asking players to remember so many things at once. |
| Empty state | Tell me what to do when my quest list has nothing. |

## Accessibility

| Term | What someone might ask for |
| --- | --- |
| Colorblind mode | Help me tell teams apart when I cannot distinguish red and green. |
| Redundant coding | Use shapes as well as colors to show item rarity. |
| High contrast mode | Make characters stand out strongly from the background. |
| Text scaling | Let me make all the words bigger. |
| Dyslexia-friendly font | Offer lettering that is easier for me to read. |
| Subtitles | Show the words characters say at the bottom of the screen. |
| Closed captions | Write out important sounds as well as speech. |
| Speaker labels | Show who is talking next to each line of text. |
| Visual sound cues | Show sounds like footsteps as arrows pointing toward their source. |
| Screen reader support | Have the device read the buttons and menus aloud. |
| Audio description | Describe what is happening in story scenes for blind players. |
| One-handed mode | Let me play everything using only one hand. |
| Switch access | Let me play using one or two large buttons. |
| Sticky keys | Let me press button combinations one at a time. |
| Reduced motion | Let me turn off swaying, zooming and sliding effects. |
| Photosensitivity safeguards | Avoid rapid flashing that could trigger a seizure. |
| Mono audio | Play every sound in both ears for my single working ear. |
| Assist mode | Let me slow things down or take less damage if needed. |

## Rendering

| Term | What someone might ask for |
| --- | --- |
| Forward rendering | Draw each object with its lights in one go. |
| Deferred rendering | Handle many lights by storing surface details before lighting them. |
| Ray tracing | Follow light paths so reflections and shadows look realistic. |
| Path tracing | Simulate light bouncing naturally around the whole scene. |
| Screen space reflections | Reflect what is already visible on screen in wet floors. |
| Planar reflection | Make the bathroom mirror show an accurate reflection. |
| Reflection probe | Capture the room so shiny objects reflect their surroundings. |
| Anti-aliasing | Smooth out the jagged edges on objects. |
| Temporal anti-aliasing | Use earlier frames to stop thin edges from shimmering. |
| Temporal upscaling | Draw fewer pixels but keep the picture looking sharp. |
| Frame generation | Create extra in-between images so motion looks smoother. |
| Tone mapping | Keep very bright and dark areas looking good on normal screens. |
| High dynamic range | Show brighter highlights and deeper darks on screens that support it. |
| Depth prepass | Work out what is in front before doing expensive drawing. |
| Transparency sorting | Stop glass and smoke from appearing in the wrong order. |
| Z-fighting | Stop two overlapping surfaces from flickering through each other. |

## Art direction and materials

| Term | What someone might ask for |
| --- | --- |
| Physically based rendering | Make metal, wood and cloth react to light believably. |
| Cel shading | Make the game look like a hand-drawn cartoon. |
| Outline shader | Draw dark lines around the characters like a comic. |
| Pixel art | Make everything from small visible squares like old games. |
| Low-poly style | Use simple faceted shapes as a deliberate look. |
| Style guide | Write down the visual rules so every artist matches. |
| Color palette | Pick a small set of colors for each area. |
| Silhouette readability | Make each enemy recognizable from its outline alone. |
| Visual hierarchy | Make the most important thing catch the eye first. |
| Texture atlas | Pack many small pictures into one large image. |
| Trim sheet | Reuse one strip of edges and details across many buildings. |
| Tileable texture | Repeat this brick picture without visible seams. |
| Triplanar mapping | Wrap rock texture over cliffs without stretching it. |
| Normal map | Fake small bumps and dents without adding more geometry. |
| Parallax occlusion mapping | Make flat cobblestones look like they have real depth. |
| Texel density | Keep surface detail equally sharp across all objects. |
| Vertex painting | Brush moss and dirt directly onto parts of a wall. |

## Lighting and atmosphere

| Term | What someone might ask for |
| --- | --- |
| Three-point lighting | Light the character with a main, fill and back light. |
| Rim lighting | Add a bright edge so characters stand out from the background. |
| Key light | Choose one main light that shapes the scene. |
| Baked lighting | Calculate the light in advance because this room never changes. |
| Dynamic lighting | Let moving torches light up the walls in real time. |
| Global illumination | Let sunlight bounce off the floor and brighten the ceiling. |
| Ambient occlusion | Darken corners and creases where less light reaches. |
| Light probe | Make moving characters pick up the light around them. |
| Shadow mapping | Make objects cast shadows from the sun onto the ground. |
| Cascaded shadow maps | Keep nearby shadows sharp while still covering distant areas. |
| Contact shadows | Add tiny shadows where small objects touch the ground. |
| Volumetric lighting | Show beams of light coming through dusty windows. |
| Volumetric fog | Make mist drift through the valley and catch the light. |
| Subsurface scattering | Let light glow softly through skin, wax and leaves. |
| Emissive material | Make the neon sign look like it glows. |
| Light cookie | Shape the lamp light like shadows from window blinds. |
| Image-based lighting | Use a photo of the sky to light the whole scene. |

## Visual effects

| Term | What someone might ask for |
| --- | --- |
| Particle system | Create sparks and smoke from many small moving pieces. |
| Flipbook animation | Play a series of explosion pictures on a flat surface. |
| Trail effect | Leave a glowing streak behind the moving sword. |
| Decal projection | Leave scorch marks and muddy footprints on walls. |
| Heat haze | Make the air ripple above the hot road. |
| Dissolve effect | Make defeated enemies burn away from the edges. |
| Vertex displacement | Make the flag and grass sway in the wind. |
| Soft particles | Stop smoke from showing hard lines where it meets walls. |
| Fluid simulation | Make water swirl and splash like the real thing. |
| Bloom | Make bright lights glow softly around their edges. |
| Color grading | Give the desert a warm look and the cave a cold one. |
| Vignette | Darken the screen edges when I am nearly dead. |
| Film grain | Add a subtle speckled look like old movies. |
| Chromatic aberration | Split the colors slightly at the edges when reality breaks. |
| Muzzle flash | Show a quick burst of light when the cannon fires. |
| Impact effect | Throw up wood chips or sparks depending on what was hit. |
| Weather effects | Add rain, snow and lightning to the outdoor areas. |

## Sound design

| Term | What someone might ask for |
| --- | --- |
| Spatial audio | Let me hear exactly where the monster is. |
| Distance attenuation | Make sounds get quieter as I walk away. |
| Audio occlusion | Muffle voices when there is a wall between us. |
| Reverb zone | Make footsteps echo in the cathedral but not outside. |
| Foley | Record everyday sounds like cloth, footsteps and doors. |
| Ambient soundscape | Fill the forest with birds, wind and distant water. |
| Sound variation | Stop the same footstep from sounding identical every time. |
| Round-robin playback | Rotate through several recordings so shots never repeat immediately. |
| Sound layering | Combine a thump, crack and rumble into one big explosion. |
| Low-pass filter | Make everything sound muffled when I go underwater. |
| Doppler effect | Change the engine pitch as the car races past me. |
| Voice limiting | Stop hundreds of overlapping sounds from turning into noise. |
| Audio bus | Give music, speech and effects separate volume controls. |
| Loudness normalization | Keep every part of the game at a similar volume. |
| Dynamic range compression | Make quiet sounds audible without loud ones blasting me at night. |
| Earcon | Use a short distinct sound for each type of alert. |
| Binaural audio | Make the two ears hear different cues for direction through headphones. |

## Adaptive music

| Term | What someone might ask for |
| --- | --- |
| Vertical layering | Add drums and strings as the danger grows. |
| Horizontal resequencing | Rearrange sections of the song to match what is happening. |
| Music stinger | Play a short musical hit when a secret is found. |
| Beat synchronization | Wait for the next beat before changing the music. |
| Transition segment | Play a short bridge between the calm and battle songs. |
| Crossfade | Fade one song out while the next fades in. |
| Seamless loop | Repeat the background song without an obvious gap. |
| Leitmotif | Give the villain a melody that returns through the story. |
| Diegetic music | Have the song come from a radio inside the world. |
| Music stems | Keep drums, bass and melody as separate tracks. |
| Generative music | Let the game compose new background music as I play. |
| Tempo map | Mark where beats land so events can match the song. |

## Multiplayer modes

| Term | What someone might ask for |
| --- | --- |
| Player versus player | Let players fight each other. |
| Player versus environment | Let players team up against computer-controlled enemies. |
| Asymmetric multiplayer | Let one powerful player hunt four weaker ones. |
| Free-for-all | Put everyone against everyone with no teams. |
| Team deathmatch | Let the team that defeats the most opponents win. |
| Friendly fire | Let stray shots hurt my teammates too. |
| Capture the flag | Make teams steal an item and carry it home. |
| King of the hill | Score points by holding one spot longer than others. |
| Domination | Make teams fight over several locations to earn points. |
| Payload escort | Have one team push a cart while the other stops it. |
| Battle royale | Drop many players in a shrinking area until one remains. |
| Extraction mode | Let me keep the loot only if I escape alive. |
| Social deduction | Have players work out who is secretly the traitor. |
| Asynchronous multiplayer | Let friends take turns without being online together. |
| Hotseat multiplayer | Let us pass one computer around and take turns. |
| Shared world | Let strangers wander through the same town as me. |
| Drop-in drop-out | Let friends join or leave without restarting the game. |

## Matchmaking and fair play

| Term | What someone might ask for |
| --- | --- |
| Skill-based matchmaking | Put me against people about as good as I am. |
| Elo rating | Raise or lower my score depending on who I beat. |
| Matchmaking rating | Track my skill privately so matches stay even. |
| Placement matches | Use my first few games to work out my level. |
| Ranked mode | Give competitive players a ladder to climb. |
| Casual queue | Let me play without risking my competitive standing. |
| Role queue | Let me choose healer or tank before finding a match. |
| Map voting | Let players pick the next arena together. |
| Connection-based matchmaking | Match nearby players so online play feels responsive even in busy fights. |
| Backfill | Find a replacement when someone leaves in the middle. |
| Reconnection window | Let me return to the same match after my internet drops. |
| Leaver penalty | Discourage people from quitting matches early. |
| Smurfing | Stop experts from using new accounts to beat beginners. |
| Anti-cheat | Catch people who use hacks to see through walls. |

## Social and community

| Term | What someone might ask for |
| --- | --- |
| Friends list | Show me which friends are online right now. |
| Party system | Let me group up with friends before starting a match. |
| Invite link | Let me send friends something they can click to join. |
| Lobby | Give players a place to gather before the match starts. |
| Guild | Let players form lasting groups with a shared name. |
| Voice chat | Let me talk to teammates with my microphone. |
| Proximity chat | Let me only hear players who are standing near me. |
| Text chat | Let players type messages to each other. |
| Profanity filter | Hide offensive words in messages and names. |
| Player reporting | Let me flag someone who is being abusive. |
| Block list | Make sure I never see messages from this person again. |
| Emote | Let my character wave, dance or bow to others. |
| Spectator mode | Let me watch my friends play after I am out. |
| Player profile | Show my favorite characters and achievements to others. |
| Leaderboard | Show how my score compares with everyone else. |

## Networking and netcode

| Term | What someone might ask for |
| --- | --- |
| Dedicated server | Run matches on our own machines instead of a player's computer. |
| Listen server | Let one player host the match from their own computer. |
| Peer-to-peer networking | Connect players directly without a machine in the middle. |
| Server authority | Let our machine decide what really happened, not the player's. |
| Client-side prediction | Make my actions respond instantly despite a slow connection. |
| Server reconciliation | Correct my position smoothly when the host disagrees. |
| Entity interpolation | Make other players move smoothly between updates. |
| Extrapolation | Guess where a player is heading until news arrives. |
| Lag compensation | Count my shot if the target was there on my screen. |
| Rollback netcode | Guess the opponent's input, then fix it if wrong. |
| Delay-based netcode | Wait briefly so both players see the same thing together. |
| Deterministic lockstep | Send only commands and have every computer calculate identical results. |
| Delta compression | Send only what changed since the last update. |
| Interest management | Only send players information about things near them. |
| Jitter buffer | Smooth out updates that arrive at uneven times. |
| Rubber-banding (networking) | Stop players from snapping back to where they were. |
| Host migration | Keep the match going when the host leaves. |
| NAT traversal | Help players connect even when their home router blocks it. |

## Performance

| Term | What someone might ask for |
| --- | --- |
| Frame budget | Set how much time each part of the game may take. |
| Frame pacing | Make motion feel even, not just fast on average. |
| Level of detail | Use simpler versions of objects when they are far away. |
| Frustum culling | Skip drawing things outside the player's view. |
| Occlusion culling | Skip drawing things hidden behind walls. |
| Draw call batching | Combine similar objects so they draw faster. |
| GPU instancing | Draw thousands of identical trees cheaply. |
| Object pooling | Reuse old bullets instead of creating new ones each shot. |
| Billboard impostor | Replace distant trees with flat pictures facing the player. |
| Dynamic resolution scaling | Lower the sharpness briefly when the action gets heavy. |
| Asset streaming | Load nearby parts of the world while I travel. |
| Mipmapping | Use smaller versions of pictures for distant surfaces. |
| Texture compression | Make the pictures take up less graphics memory. |
| Shader precompilation | Prepare effects up front so they do not cause stutters. |
| Garbage collection spike | Fix the little freezes when the game cleans up memory. |
| Memory leak | Stop the game from using more and more memory over time. |
| Fill rate | Find out if too many overlapping smoke layers slow things down. |

## Game architecture

| Term | What someone might ask for |
| --- | --- |
| Game loop | Keep reading input, updating the world and drawing it. |
| Fixed timestep | Run physics at a steady pace whatever the frame rate. |
| Delta time | Keep movement speed the same on fast and slow computers. |
| Entity component system | Build objects from small pieces of data and shared behavior. |
| Composition over inheritance | Let me mix abilities freely instead of nesting object types. |
| Data-driven design | Let designers change enemy stats without touching code. |
| Event bus | Let the door, sound and quest react without knowing each other. |
| Observer pattern | Update the score display whenever the score changes. |
| Command pattern | Store each action so we can undo or replay it. |
| Service locator | Give every system one known place to find shared tools. |
| Dependency injection | Hand each system what it needs so parts are easily swapped. |
| Prefab | Make one reusable lamp and place copies everywhere. |
| Scene management | Control which areas load, unload and stay active. |
| Plugin architecture | Let us add features without changing the main game. |
| Mod support | Let players add their own items and maps. |
| Scripting language | Let designers write game behavior without rebuilding everything. |
| Seeded randomness | Give everyone the same random results from the same starting number. |

## Saving and loading

| Term | What someone might ask for |
| --- | --- |
| Autosave | Save my progress without me having to remember. |
| Manual save | Let me save whenever I choose. |
| Quicksave | Let me save instantly with one button. |
| Save slot | Let me keep several separate playthroughs. |
| Suspend save | Let me quit mid-run and continue once later. |
| Rolling backup | Keep a few older saves in case one goes bad. |
| Cloud save | Let me continue on another device where I left off. |
| Cross-progression | Keep my unlocks when I switch from console to computer. |
| Save migration | Make old saves still work after an update. |
| Corruption detection | Notice a damaged save before trying to load it. |
| Atomic write | Never leave half a save if the power goes out. |
| Save conflict resolution | Ask me which progress to keep when two devices disagree. |
| Serialization | Turn the world into data that can be stored on disk. |
| World persistence | Remember which chests I opened and which trees I cut down. |
| Save indicator | Show a small symbol so I know not to switch off. |
| Background loading | Bring in the next area while I keep playing. |

## Testing and quality

| Term | What someone might ask for |
| --- | --- |
| Playtesting | Watch real people play and see where they struggle. |
| Usability testing | Check whether newcomers can find and use the menus. |
| Smoke test | Quickly check that the game starts and basic things work. |
| Regression testing | Make sure the update did not break things that worked. |
| Unit test | Check that the damage calculation gives the right number. |
| Integration test | Check that the shop, inventory and save work together. |
| Soak test | Leave the game running overnight and see if it breaks. |
| Load testing | See what happens when thousands of players join at once. |
| Compatibility testing | Try the game on many phones, computers and controllers. |
| Certification testing | Check that we meet the console maker's release rules. |
| Balance testing | Find out whether one character wins far too often. |
| A/B testing | Show two versions to different players and compare the results. |
| Bug triage | Decide which problems to fix first before release. |
| Reproduction steps | Write down exactly how to make the problem happen again. |
| Crash reporting | Send us details automatically when the game closes unexpectedly. |
| Telemetry | Record where players quit so we can improve those parts. |
| Network condition simulation | Pretend the connection is bad so we can test it. |

## Development tools

| Term | What someone might ask for |
| --- | --- |
| Debug console | Let me type commands to spawn items while testing. |
| Debug overlay | Show speed and hidden values on screen during testing. |
| Cheat menu | Let testers skip ahead or become unbeatable. |
| Debug drawing | Draw lines and shapes so I can see invisible areas. |
| Profiler | Show me which part of the game takes the most time. |
| Frame debugger | Step through how one picture was drawn. |
| Hot reload | Let me change values and see results without restarting. |
| Version control | Keep a history of changes so we can go back. |
| Continuous integration | Build and check the game automatically after every change. |
| Build pipeline | Turn the project into finished versions for each platform. |
| Feature flag | Let us switch new content off without another update. |
| Asset validation | Warn us when a picture is too large or badly named. |
| Replay system | Record a match so we can watch it again later. |
| Visual scripting | Let me connect boxes to build behavior without typing code. |
| Level editor | Give me a tool for building and editing maps. |
| Issue tracker | Keep every known problem and its status in one place. |

## Localization

| Term | What someone might ask for |
| --- | --- |
| Internationalization | Prepare the game now so other languages are easy later. |
| String table | Keep all the game text in one place for translators. |
| Text expansion | Leave room because German words may be much longer. |
| Pseudolocalization | Fill menus with fake long text to find layout problems. |
| Right-to-left layout | Flip the menus so they feel natural in Arabic. |
| Font fallback | Use another font when a letter is missing. |
| Plural rules | Say one coin but two coins correctly in every language. |
| Grammatical gender | Change the wording to match the character in each language. |
| String interpolation | Put the player's name into a sentence wherever each language needs it. |
| Locale formatting | Show dates, numbers and prices the way my country does. |
| Translation context | Tell translators where each line appears and who says it. |
| Localization glossary | Keep item names translated the same way everywhere. |
| Dubbing | Record the characters' voices in other languages. |
| Culturalization | Check that symbols and jokes suit players in other countries. |
| Language selector | Let me choose the language before the game begins. |
| Linguistic testing | Have native speakers check the text while playing. |
