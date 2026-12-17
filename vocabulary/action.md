# Action vocabulary

Baseline suggestions only. Check the fit before building.

## Ground movement

| Term | What someone might ask for |
| --- | --- |
| Analog movement | Let me walk slowly when I push the stick gently. |
| Sprint | Let me hold a button to run much faster. |
| Crouch | Let me duck down to fit under low pipes. |
| Prone | Let me lie flat on the ground to stay hidden. |
| Sneaking | Let me move slowly so my steps stay quiet. |
| Strafing | Let me step sideways while still facing the enemy. |
| Camera-relative movement | Pushing up should always move me away from the screen. |
| Tank controls | Left and right should turn my character instead of moving sideways. |
| Eight-way movement | Only let me move straight or diagonally, nothing in between. |
| Grid-based movement | Move my character exactly one square with each press. |
| Click-to-move | Walk my character to wherever I click on the ground. |
| Auto-run | Keep me running forward without holding the button down. |
| Momentum-based movement | Make me build up speed and carry it through turns. |
| Bunny hopping | Let skilled players keep gaining speed by chaining hops. |

## Traversal

| Term | What someone might ask for |
| --- | --- |
| Vaulting | Let me hop over a low wall without stopping. |
| Mantling | Let me pull myself up onto a chest-high ledge. |
| Ledge grab | Catch the edge with my hands when I barely miss. |
| Ledge shimmy | Let me move sideways while hanging from an edge. |
| Free climbing | Let me climb almost any cliff I can reach. |
| Wall run | Let me sprint along a wall for a few steps. |
| Wall slide | Make me slip down slowly when I press against a wall. |
| Grappling hook | Let me fire a line and pull myself to a rooftop. |
| Rope swinging | Let me swing across a gap and let go midair. |
| Zipline | Let me ride a cable quickly down to the next area. |
| Gliding | Let me open a cape and float down slowly. |
| Swimming | Let me paddle on the surface and dive below it. |
| Jetpack | Let me push myself upward until the fuel runs out. |
| Rail grinding | Let me slide along metal rails on my shoes. |
| Air dash | Give me a quick burst sideways while I am off the ground. |

## Contact and collision

| Term | What someone might ask for |
| --- | --- |
| Depenetration | Push my character out when they get stuck inside a wall. |
| Continuous collision detection | Stop fast bullets from passing straight through thin walls. |
| Collide and slide | Let me slide along a wall when I run into it diagonally. |
| Capsule collider | Use a simple rounded shape so my character stops catching corners. |
| Collision layers | Let teammates walk through each other but not through walls. |
| Trigger volume | Open the door when I walk into this area. |
| Raycast | Check whether a straight line from me reaches the target. |
| Shape cast | Check whether my whole body fits before I move there. |
| Ground snapping | Keep me on the floor when I run over small bumps. |
| Step offset | Let me walk up a curb without needing to jump. |
| Kinematic character controller | Move my character by exact rules instead of loose physics. |
| Rigid body | Let this crate fall, tumble and get knocked around. |
| Velocity inheritance | Carry the train's speed into my jump when I leap off. |
| One-way platform | Let me jump up through a ledge and land on top. |

## Slopes and surface physics

| Term | What someone might ask for |
| --- | --- |
| Slope limit | Stop me from walking up hills that are too steep. |
| Slope sliding | Make me slip downhill when the ground is too steep. |
| Surface alignment | Tilt the creature's body to match the hill beneath it. |
| Velocity projection | Make my running follow the hill instead of launching me off. |
| Static friction | Keep a resting crate still until it is pushed hard enough. |
| Kinetic friction | Make a sliding box gradually slow down and stop. |
| Restitution | Make the rubber ball bounce higher than the stone. |
| Physics material | Let me set how slippery and bouncy each surface is. |
| Terminal velocity | Stop my falling speed from growing forever. |
| Drag | Make thick water slow everything that moves through it. |
| Gravity scale | Make this one character fall more lightly than the others. |
| Impulse | Give the barrel one sudden shove when the bomb goes off. |
| Center of mass | Put the weight low so the truck does not tip easily. |

## Jumps and landings

| Term | What someone might ask for |
| --- | --- |
| Jump arc | Adjust the curved path I follow through the air. |
| Fall gravity multiplier | Make me drop faster than I rise so jumping feels crisp. |
| Short hop | Give me a tiny jump when I just tap the button. |
| Long jump | Let me leap much farther after a running start. |
| Charged jump | Let me hold the button to jump higher. |
| Committed jump | Lock my direction once I leave the ground. |
| Jump squat | Show my knees bending briefly before I leave the ground. |
| Bounce pad | Launch me high when I step on the springy mushroom. |
| Stomp attack | Let me defeat enemies by landing on their heads. |
| Ground pound | Let me slam straight down and shake the floor. |
| Fast fall | Let me press down to drop quicker from a jump. |
| Rocket jump | Let an explosion at my feet throw me upward. |
| Drop-through platform | Let me press down to fall through a thin ledge. |
| Fall damage | Hurt me when I drop from too high up. |
| Landing roll | Let me tumble forward to soften a big drop. |
| Hard landing | Make my character stumble heavily after a very long fall. |

## Landing measurements and movement rules

| Term | What someone might ask for |
| --- | --- |
| Takeoff velocity | Remember how fast and in which direction I left the floor. |
| Impact speed | Make the landing heavier the faster I hit the ground. |
| Jump apex | Mark the highest point of each jump. |
| Fall distance | Measure the drop from my highest point to the ground. |
| Airtime | Give me more points the longer my bike stays airborne. |
| Ground normal | Find which way the floor faces under my feet. |
| Relative velocity | Measure my landing speed against the moving elevator underneath me. |
| Braking distance | Let me tune how far I slide before stopping. |

## Animation transitions and state changes

| Term | What someone might ask for |
| --- | --- |
| Blend duration | Ease into the landing pose more slowly after big drops. |
| Blend curve | Start changing poses gently, then speed up midway through. |
| Exit time | Wait until the roll is nearly finished before returning to running. |
| Normalized time | Trigger a sound halfway through any clip regardless of length. |
| Transition interruption | Let a new jump cut off the switch into landing. |
| Transition priority | If landing and taking damage coincide, play the hurt pose first. |
| State entry action | Start the recovery timer once when I enter the landing state. |
| State exit action | Clear the braking effect whenever I leave the landing state. |

## Animation playback and principles

| Term | What someone might ask for |
| --- | --- |
| Blend tree | Mix walking and running smoothly as my speed changes. |
| Blend space | Mix movement poses based on both my speed and direction. |
| Inertialization | Carry the old motion into the new one without a jolt. |
| Motion matching | Keep picking the recorded movement that best fits my steering. |
| Motion warping | Stretch the climbing move so my hands reach the real ledge. |
| Distance matching | Time the stopping steps to finish exactly where I stop. |
| Animation layers | Let me wave with my arm while my legs keep running. |
| Additive animation | Add breathing on top of whatever my character is doing. |
| Animation events | Throw the rock exactly when the hand opens. |
| Sync markers | Keep the same foot forward when walking turns into running. |
| Idle break | Make my character stretch or look around when standing still. |
| Turn in place | Shuffle my feet when I rotate without walking anywhere. |
| Aim offset | Bend my upper body to point wherever I am aiming. |
| Anticipation | Pull the arm back a little before the big throw. |
| Follow-through | Let the arm keep swinging a little after the throw. |
| Squash and stretch | Flatten the blob when it lands and lengthen it when it leaps. |
| Secondary motion | Make the tail and hair move after the body does. |

## Rigging and procedural motion

| Term | What someone might ask for |
| --- | --- |
| Foot IK | Keep both feet planted on uneven stairs. |
| Inverse kinematics | Bend the whole arm so the hand reaches the door handle. |
| Pole vector | Let me choose which way the knee points when it bends. |
| Foot locking | Stop my feet sliding across the ground during a standing pose. |
| Look-at constraint | Turn the character's head toward whoever is speaking. |
| Animation retargeting | Use the same walk on a short dwarf and tall elf. |
| Skinning | Make the character's surface bend along with its bones. |
| Skin weights | Fix the shoulder that pinches when the arm goes up. |
| Control rig | Give animators simple handles for posing the character. |
| Attachment socket | Keep the sword fixed in the character's hand. |
| Blend shapes | Change the face smoothly from a frown to a smile. |
| Ragdoll | Make the body go limp and tumble down the stairs. |
| Active ragdoll | Make a floppy body keep trying to stand and balance. |
| Ragdoll recovery | Let a knocked down body blend smoothly into getting up. |
| Cloth simulation | Make the cape flow and fold as I run. |
| Motion capture | Record a real actor moving and put it on my character. |
| Procedural animation | Let the spider place each leg by itself as it walks. |

## Player controls

| Term | What someone might ask for |
| --- | --- |
| Input remapping | Let me change which button does what. |
| Look sensitivity | Let me choose how fast the view turns. |
| Response curve | Make small stick pushes gentle and big pushes fast. |
| Radial dead zone | Ignore tiny stick wobble equally in every direction. |
| Inverted look | Let me push up to look down. |
| Button chord | Do a special move when I press two buttons together. |
| Double tap | Make me dart sideways when I press a direction twice. |
| Button mashing | Let me press rapidly to break out of a grab. |
| Contextual action | Let one button open doors, climb or talk when nearby. |
| Input priority | Decide which action wins when I press two at once. |
| Input latency | Make my character react sooner after I press a button. |
| Gyro aiming | Let me tilt the controller to make small aim changes. |
| Virtual joystick | Let me move with my thumb on the phone screen. |
| Twin-stick controls | Let me move with one stick and shoot with the other. |
| Haptic feedback | Make the controller vibrate when I shoot or take a hit. |
| Adaptive triggers | Make the trigger push back as I draw the bow. |
| Quick time event | Make me press the shown button quickly during the scene. |

## Camera views and framing

| Term | What someone might ask for |
| --- | --- |
| First-person camera | Let me see the world through my character's eyes. |
| Third-person camera | Let me see my character from behind while I play. |
| Over-the-shoulder camera | Put the view close behind one shoulder when I aim. |
| Shoulder swap | Let me switch the view to my character's other side. |
| Top-down camera | Look straight down at the whole room from above. |
| Isometric camera | Show my city diagonally from above with equal scale along all three axes. |
| Side-scrolling camera | Follow me from the side as I run right. |
| Fixed camera | Keep the view still in one corner of the room. |
| Orbit camera | Let me swing the view all the way around my character. |
| Chase camera | Keep the view behind my car as it speeds along. |
| Free camera | Let me fly the view anywhere without moving my character. |
| Split screen | Give two players on one couch their own view. |
| Field of view | Let me see more of the world at the edges. |
| Dynamic field of view | Widen the view a little when I sprint. |
| Orthographic projection | Draw far objects the same size as near ones. |

## Camera behavior

| Term | What someone might ask for |
| --- | --- |
| Spring arm | Pull the view closer when there is no room behind me. |
| Camera bounds | Stop the view from showing past the edge of the level. |
| Camera rail | Move the view along a set path as I walk. |
| Camera recentering | Swing the view back behind me when I press a button. |
| Group framing | Zoom out so every fighter stays visible. |
| Room-based camera | Slide the view over when I enter the next room. |
| Auto-scrolling | Keep the screen moving so I have to keep up. |
| Camera blend | Glide smoothly from one view to the next. |
| Camera cut | Jump instantly to a different angle. |
| Camera zone | Change the angle when I walk into the courtyard. |
| Occlusion fading | Make walls see-through when they hide my character. |
| Pitch clamp | Stop me from looking so far up that the view flips. |
| Head bob | Make the view move gently up and down as I walk. |
| Dolly zoom | Stretch the background while the hero stays the same size. |
| Kill cam | Replay how I was taken out from the enemy's side. |

## Fighting game fundamentals

| Term | What someone might ask for |
| --- | --- |
| Frame data | List exactly how fast and how safe each move is. |
| Startup frames | Make this punch take longer before it can hit. |
| Frame advantage | Let me act first after my attack is blocked. |
| Blockstun | Keep the defender stuck briefly after blocking a hit. |
| Neutral game | Make both fighters look for an opening before committing. |
| Footsies | Let players step in and out to bait mistakes. |
| Poke | Give me a quick long jab that is low risk. |
| Whiff punish | Let me hit someone who swings and misses. |
| Anti-air | Give me a move that knocks jumping attackers down. |
| Zoning (fighting games) | Let me keep opponents far away with ranged attacks. |
| Mixup | Make the defender guess between several different attacks. |
| Overhead attack | Make this hit land on anyone who blocks while crouching. |
| Cross-up | Let me jump over them so they must block backwards. |
| Command grab | Give the wrestler a special throw that beats blocking. |
| Throw tech | Let me escape a grab by reacting quickly. |
| Frame trap | After they block my punch, catch their counterattack before it connects. |
| Knockdown | Put the opponent on the floor after a heavy hit. |
| Okizeme | Let me keep attacking as the opponent gets up. |
| Reversal | Let me strike back the instant I can move again. |
| Chip damage | Make blocking special attacks still cost a little health. |

## Fighting game combos and inputs

| Term | What someone might ask for |
| --- | --- |
| Combo | Let several hits connect before the opponent can respond. |
| Link | Let me time a second hit after the first one ends. |
| Chain combo | Let light hits flow into heavier ones by pressing buttons. |
| Special cancel | Let me cut a punch short to throw a fireball. |
| Jump cancel | Let me leap out of an attack before it finishes. |
| Juggle | Let me keep hitting someone while they are in the air. |
| Juggle limit | Stop players from keeping someone in the air forever. |
| Launcher | Give me an uppercut that sends the enemy skyward. |
| Wall bounce | Make a heavy hit bounce them off the edge toward me. |
| Damage scaling | Make each later hit in a long string hurt less. |
| Motion input | Make me roll the stick and punch to throw a fireball. |
| Charge input | Make me hold back before pushing forward to attack. |
| Negative edge | Let releasing a button count as pressing it. |
| Counter hit | Reward me extra for hitting someone during their own attack. |
| Super meter | Fill a bar as we fight so I can use a big move. |
| Stance change | Switch my whole set of moves when I change pose. |
| Combo breaker | Let me spend something to escape a long beating. |
| Clash | Make both swords bounce off when swings meet. |

## Combat timing and hit response

| Term | What someone might ask for |
| --- | --- |
| Hit confirm | Let me see my hit land before I commit to more. |
| Combo window | Give me a short moment to press attack again. |
| Charged attack | Let me hold the button for a stronger swing. |
| Attack commitment | Make me finish a heavy swing once I start it. |
| Attack tracking | Make the swing turn to follow me until it lands. |
| Soft targeting | Aim my punch at the nearest enemy without locking my view. |
| Perfect dodge | Reward me for dodging at the very last moment. |
| Perfect block | Let me take no damage if I guard at the right instant. |
| Riposte | Let me strike hard right after knocking an attack aside. |
| Backstab | Make attacks from behind do a lot more damage. |
| Finisher | Let me end a weakened enemy with a special move. |
| Poise | Make heavy armor help me shrug off small hits. |
| Super armor | Let me keep swinging even while I am being hit. |
| Stagger | Make an enemy stumble after taking enough hits. |
| Guard break | Let a strong hit knock the shield out of the way. |
| Unblockable attack | Force me to dodge this move instead of guarding. |
| Hit reaction | Make enemies flinch in a way that matches the blow. |
| Lingering hitbox | Let the spinning blade keep hurting things for a while. |
| Sweet spot | Make the tip of the sword hurt the most. |
| Interrupt | Let me stop an enemy's big spell by hitting them. |

## Action RPG combat

| Term | What someone might ask for |
| --- | --- |
| Critical hit | Give every swing a small chance to hurt much more. |
| Damage types | Make fire, ice and blades hurt enemies differently. |
| Elemental weakness | Make ice monsters take extra damage from fire. |
| Armor penetration | Let this spear ignore some of the enemy's protection. |
| Status buildup | Fill a hidden amount with each hit until they freeze. |
| Damage over time | Keep hurting the enemy a little every second. |
| Crowd control | Let me briefly stop a whole group from acting. |
| Stun | Make the enemy unable to do anything for a moment. |
| Root (crowd control) | Make the enemy unable to move but still able to attack. |
| Crowd control diminishing returns | Make each repeated freeze last less time than the last. |
| Area of effect | Make the spell hurt everyone inside a circle. |
| Chaining attack | Make the lightning jump from one enemy to the next. |
| Life steal | Heal me a little whenever I hurt something. |
| Absorb shield | Give me a bubble that soaks damage before my health. |
| Cast time | Make big spells take a moment to get ready. |
| Channeled ability | Keep the beam going for as long as I stand still. |
| Aura | Make allies stronger just by standing near me. |
| Proc | Give my hits a chance to set off a bonus effect. |

## Shooting and ballistics

| Term | What someone might ask for |
| --- | --- |
| Hitscan | Make bullets hit the instant I pull the trigger. |
| Projectile weapon | Make arrows fly through the air so people can dodge. |
| Bullet drop | Make me aim higher for very distant targets. |
| Target leading | Make me aim ahead of someone who is running. |
| Bullet spread | Make shots land slightly off from where I aim. |
| Weapon bloom | Make my shots less accurate the longer I keep firing. |
| Recoil | Make the gun kick upward each time I fire. |
| Recoil pattern | Make the kick the same every time so I can learn it. |
| Recoil recovery | Bring my aim back down after I stop shooting. |
| Damage falloff | Make the shotgun weaker against distant enemies. |
| Headshot multiplier | Make shots to the head do far more damage. |
| Bullet penetration | Let strong rounds go through thin wood and hit behind it. |
| Ricochet | Let shots bounce off metal and hit around corners. |
| Aim punch | Knock my aim off a little when I get shot. |
| Suppression | Make heavy fire nearby shake the aim of people hiding. |
| Time to kill | Make gunfights last a little longer before someone drops. |
| Rate of fire | Make this gun shoot faster than the others. |
| Burst fire | Fire three quick shots every time I pull the trigger. |
| Semi-automatic fire | Fire just one shot for each trigger pull. |
| Automatic fire | Keep shooting for as long as I hold the trigger. |
| Homing projectile | Make the missile curve toward its target. |
| Splash damage | Hurt people standing near where the rocket lands. |

## Weapon handling

| Term | What someone might ask for |
| --- | --- |
| Aim down sights | Raise the gun to my eye for a steadier shot. |
| Hip fire | Let me shoot quickly without raising the gun first. |
| Weapon sway | Make the gun drift slightly while I try to aim. |
| Hold breath | Let me steady the scope for a few seconds. |
| Sprint-to-fire time | Make me wait briefly before shooting after I stop running. |
| Weapon swap speed | Shorten the time it takes to switch to my pistol. |
| Tactical reload | Let me swap magazines faster while a round is still loaded. |
| Active reload | Let me press at the right moment to load faster. |
| Reload canceling | Let me stop loading and run if someone attacks. |
| Shell-by-shell reload | Load one shotgun round at a time and fire anytime. |
| Bolt action | Make me work the rifle by hand between shots. |
| Spin-up time | Make the big gun whirl for a moment before firing. |
| Weapon overheating | Make the laser need rest if I fire too long. |
| Weapon jamming | Make a worn gun sometimes get stuck and need clearing. |
| Snap to cover | Let me press against a wall and shoot from behind it. |
| Leaning | Let me tilt around a corner without stepping out. |
| Blind fire | Let me shoot over a wall without showing my head. |
| Quick melee | Let me punch without putting my gun away. |
| Dual wielding | Let me hold and fire a pistol in each hand. |
| Grenade cooking | Let me hold the grenade so it bursts sooner after throwing. |
| Throw arc | Let me lob a bottle over a wall in a curve. |

## Vehicle handling

| Term | What someone might ask for |
| --- | --- |
| Understeer | Make the car run wide when I turn too fast. |
| Oversteer | Make the back of the car slide out in corners. |
| Countersteering | Let me turn into a slide to catch the car. |
| Handbrake turn | Let me pull a lever to whip the car around. |
| Tire grip | Make the car hold the road better on dry pavement. |
| Slip angle | Let tires slide slightly from where they point in turns. |
| Weight transfer | Make the nose dip forward when I hit the brakes. |
| Downforce | Press the car harder onto the road as it speeds up. |
| Vehicle suspension | Make the wheels soak up bumps instead of shaking the car. |
| Speed-sensitive steering | Make steering gentler when I am driving very fast. |
| Steering assist | Nudge new drivers back toward the middle of the road. |
| Traction control | Stop my wheels from spinning when I speed away. |
| Anti-lock brakes | Let me still steer while braking as hard as I can. |
| Torque curve | Make the engine pull hardest at medium speed. |
| Gear ratio | Trade top speed for a quicker getaway. |
| Manual transmission | Let me shift gears myself while driving. |
| Differential | Let the left and right wheels turn at different speeds. |
| Engine braking | Slow the car gradually when I let off the gas. |
| Hydroplaning | Make cars lose their hold when they cross deep puddles. |

## Racing and other vehicles

| Term | What someone might ask for |
| --- | --- |
| Racing line | Show me the fastest path around each bend. |
| Slipstreaming | Let me go faster by driving close behind another car. |
| Nitrous boost | Give me a short burst of speed from a limited tank. |
| Boost start | Reward me for hitting the gas just as the race begins. |
| Rubber-banding (racing) | Help drivers who fall behind catch up to the pack. |
| Ghost car | Let me race a see-through copy of my best lap. |
| Track limits | Punish drivers who cut across the grass to save time. |
| Vehicle reset | Put my car back on the road when it flips over. |
| Vehicle damage model | Make crashes dent the car and hurt how it drives. |
| Tire wear | Make the car slide more as the tires get old. |
| Pit stop | Let me pull in for fresh tires and fuel. |
| Banked turn (flight) | Make the plane tilt to one side as it turns. |
| Aerodynamic stall | Make the plane drop if it flies too slowly. |
| Flight assist | Keep the ship level when I let go of the controls. |
| Six degrees of freedom | Let my spaceship move and spin in every direction. |
| Hover physics | Make the bike float just above the ground and bob slightly. |
