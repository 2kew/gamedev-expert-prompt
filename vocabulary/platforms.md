# Playing on different setups

Reviewed glossary. Implementation ideas and checks are suggestions for your project.

## Control and display options

| Term | What someone might ask for | Meaning | One way to build it | How to check | Compare |
| --- | --- | --- | --- | --- | --- |
| Mouse-only controls | Let me finish a round without touching the keyboard. | Every required action has a mouse input path. | Provide clickable alternatives for shortcuts, including cancel and pause. | Disconnect the keyboard and start, play, save and exit using only the mouse. | Keyboard accessibility |
| Touch-only controls | Let me play on a tablet without a controller. | Touch input alone can operate the game. | Replace required hover actions with tap targets and provide a visible back control. | Complete the tutorial on a touchscreen with no paired input devices. | Virtual button |
| Full controller support | I want to stay on the sofa after starting the game. | A controller can handle the entire play session, including menus and prompts. | Assign initial focus in every dialog and route text entry to an on-screen keyboard. | From a clean profile, launch, name a character, play and quit with the controller alone. | Controller glyph |
| Adjustable difficulty | Let me change the challenge when a fight gets tough. | Players choose among different levels of challenge. | Apply the chosen enemy reaction delay at the next encounter reset. | Retry the same ambush on two settings and compare time to first shot. | Difficulty curve |
| Separate volume controls | Turn the score down without quieting the footsteps. | Players independently adjust levels for different sound groups. | Give music and effects their own gain controls before the master output. | Mute music and check that a repeated footstep retains its level. | Audio bus |
| Surround sound | Put the approaching car on the speakers behind me. | A multichannel mix can route sounds to speakers around the listener. | Pan the approaching car from rear channels to front channels as it passes. | Monitor each speaker during a pass and verify stereo fallback on headphones. | Spatial audio |
| Commentary track | Let me hear why the designers built this room. | Optional spoken commentary accompanies the game and can explain production decisions. | Bind each recording to a selectable point near its subject and offer a stop action. | Leave halfway through a recording and verify it stops before the next room. | Audio description |

## Ways to play together

| Term | What someone might ask for | Meaning | One way to build it | How to check | Compare |
| --- | --- | --- | --- | --- | --- |
| Online co-op | Let my friend help with this level from home. | Players on separate machines cooperate over the internet toward shared goals. | Have the host validate each switch and synchronize the shared door state. | Activate the switches on separate machines and verify the door opens for both players. | LAN play |
| Shared-screen co-op | Let both of us play together in one view. | Local teammates share a single viewport on one display. | Fit a common camera around both characters and cap their separation before they leave view. | Run in opposite directions and check both characters remain visible without a divider. | Camera zone |
| Cloud synchronization | Keep my preferences when I switch computers. | A remote service reconciles local files between installations. | Upload versioned settings after a change and check the version before restoring them on another machine. | Change subtitle size on one device and verify that the other receives the preference without losing its own display resolution. | Cloud save |
| Remote local multiplayer | Let a friend join my couch game over a stream. | A host streams its local session and takes remote inputs for additional player slots. | Assign the guest's virtual pad a separate local slot and stream the host display. | Disconnect a guest and verify the host keeps control of the original slot. | Controller assignment |
| Online competitive multiplayer | Let me race against people in other countries. | Players compete over internet connections in the same contest. | Have a server validate checkpoint order and publish the finishing order to all entrants. | Introduce different network delays and check that every client shows the same winner. | Player versus player |
| LAN co-op | We want to clear missions together on the school network. | Teammates cooperate from separate devices connected through a local network. | Advertise a local session and replicate objective progress to joined teammates. | Join from a second computer on the same subnet and complete one shared objective. | LAN play |
