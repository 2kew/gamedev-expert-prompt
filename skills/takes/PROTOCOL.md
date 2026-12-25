# Takes protocol, version 1

Takes puts an agent's playable options inside the developer's running game. The developer switches between them mid-play, keeps the parts they like, and answers from inside the game. The agent hears the answer and sends new takes without a restart.

This file is the contract between the command line tool, the relay and every engine runtime. If code and this file disagree, fix one of them in the same change.

## Words

| Word | Meaning |
| --- | --- |
| **Dial** | One live value the game reads, such as `hitstop_ms`. It has an original value. Setting every dial to its original must make the game behave exactly as it did before Takes was added. |
| **Part** | A piece of the experience a player can name, such as "Freeze on hit". Owns one or more dials. A dial belongs to exactly one part. |
| **Take** | One complete option. Sets some dials. Every dial it leaves out comes from the base. |
| **Base** | What the developer had when they last answered. The takes in a round start from it. Without one, the base is the original. The developer can always go back to it as `yours`. |
| **Original** | The game as it was. Always available, always take `original`. Never listed in the file. |
| **Mix** | For each part, which take it currently comes from. |
| **Amount** | How strongly a part is applied, 1 unless the developer asked for less or more. |
| **Keep** | Lock a part to its current take. Switching takes changes every part that is not kept. `original` shows the game without any of it. This is how parts of different takes get combined. |
| **Round** | One set of takes sent by the agent. A new round replaces the old one while the game runs. |
| **Moment** | An optional restart point supplied by the game, so each take is judged on the same situation. |

## Files

Everything lives in `.takes/` in the game's project root. Writers write a temporary file in the same folder, named after the target and containing `tmp` such as `live.json.4120.tmp`, and rename it over the target. Readers ignore a file that fails to parse and try again. All JSON is UTF-8 without a BOM. The folder is disposable and should be ignored by Git.

| File | Writer | Content |
| --- | --- | --- |
| `round.json` | agent, through the tool | the current round |
| `live.json` | game | what is running and which dials it registered |
| `replies.jsonl` | game, append only | one reply per line |
| `cursor.json` | tool | the last reply the agent has read and the last round number used |

### round.json

```json
{
  "version": 1,
  "id": "r2",
  "ask": "Hits feel weak",
  "from": "r1",
  "parts": [
    { "id": "freeze", "name": "Freeze on hit", "term": "hitstop", "notice": "The game holds still for a blink when a hit lands.", "dials": ["hitstop_ms"] },
    { "id": "shake", "name": "Camera kick", "term": "screen shake", "notice": "The view jolts away from the hit.", "dials": ["shake_px", "shake_ms"] }
  ],
  "takes": [
    { "id": "heavy", "name": "Heavy", "say": "Every hit lands like a door slamming.", "set": { "hitstop_ms": 110, "shake_px": 9, "shake_ms": 180 } },
    { "id": "snappy", "name": "Snappy", "say": "Quick and sharp. You are never waiting.", "set": { "hitstop_ms": 35, "shake_px": 3 } }
  ],
  "base": { "hitstop_ms": 90, "shake_px": 2 },
  "start": "heavy"
}
```

- `version`, `id`, `parts`, `takes` are required. The tool assigns `id` and `from`. An `id` is never reused.
- Every take sets at least one dial. Names are unique among takes and among parts.
- 1 to 4 takes and 1 to 6 parts. More than that cannot be compared by feel.
- Ids match `[a-z0-9][a-z0-9_-]{0,39}`. `original` and `yours` are reserved. Dial names match `[A-Za-z_][A-Za-z0-9_.]{0,63}`.
- `name` is at most 24 characters, `term` 32, `notice` and `say` 120, `ask` 160.
- `term`, `notice`, `say`, `ask`, `from`, `base` and `start` are optional. `start` is the take the first switch goes to, by default the first one.
- `restart` is optional. `true` means the round uses dials that only exist in new code, so the game has to load that code first.
- `base` may name any registered dial, including dials no part mentions. `push` fills it with the `values` of the last answer if that was `more`, and puts whatever the agent wrote in `base` on top. It leaves out a filled value that the dial would refuse, or that equals the original in the same answer, so a boost that was running when they answered does not become permanent. An agent that forgets to repeat something the developer loved must not lose it. To remove something they disliked from every take at once, set it in `base`. `"base": null` starts from the original instead. An empty `base` counts as none, so there is no `yours`.
- Every dial a take sets must belong to a part.

### live.json

Written when the game starts, when the registered dials change, when a round is applied or rejected, and at least every 2 seconds while running. On a clean exit the game writes it once more with `at` set to 0.

```json
{
  "version": 1, "engine": "web", "game": "Arena", "at": 1766600000000, "round": "r2",
  "moment": true,
  "take": "heavy", "mix": { "freeze": "heavy", "shake": "original" }, "kept": ["freeze"], "amount": { "freeze": 0.7 },
  "dials": { "hitstop_ms": { "type": "number", "original": 0, "min": 0, "max": 250 } },
  "needs_restart": null,
  "error": null
}
```

- `at` is Unix milliseconds. A game is running when `at` is under 6 seconds old.
- Dial types are `number`, `boolean`, `choice` (with `choices`, an array of strings) and `color` (`#rrggbb`). `min` and `max` are optional for numbers.
- `held` is an optional map of dial values. It is there only while a new round has landed on something the developer was still trying out, and it keeps that feel across a restart. It lists every dial whose held value differs from its original or from the version they landed on. A dial it leaves out has the value the landed version gives it.
- `take`, `mix`, `kept` and `amount` are where the developer is right now. When a game starts and `live.json` names the round it is about to load, it restores them, so a restart or a script reload does not lose their place. A web page uses `sessionStorage` for this.
- `resume` is an optional copy of the saved `round`, `take`, `mix`, `kept`, `amount` and `held`. A game that starts but has not loaded that round yet, such as one sitting at a main menu, writes it so that stopping there does not lose their place.
- `round` is the round currently applied, or null. If a round is refused, `error` is `{ "round": "r3", "reason": "..." }` and the previous round keeps running.

### replies.jsonl

```json
{ "version": 1, "seq": 4, "session": "k3f9", "at": 1766600000000, "round": "r2", "action": "more",
  "mix": { "freeze": "heavy", "shake": "original" }, "kept": ["freeze"], "amount": { "freeze": 0.7 },
  "values": { "hitstop_ms": 77, "shake_px": 0, "shake_ms": 0 },
  "originals": { "hitstop_ms": 0, "shake_px": 0, "shake_ms": 0 },
  "note": "less shake but I love the freeze", "seconds": { "original": 4, "yours": 0, "heavy": 31, "snappy": 12 },
  "blind": false }
```

- `action` is `use` (build this), `more` (send another round from here), or `none` (put it back as it was). For `none` every part is `original` and nothing is kept. There is no `use` while `original` is showing. That answer is `none`. With no round loaded the developer can still describe a problem. That is a `more` with `round` null, empty maps and a note.
- `seq` is one more than the last valid line in the file, starting at 1.
- `values` holds the exact value of every dial named by a part or the base of the round. It is what the developer felt when they answered, so the agent never has to work out what "that one" meant.
- `originals` holds the original value of the same dials, so an answer still makes sense after the game has closed. When several objects share a dial and their originals differ, it holds the first one still there.
- If the file ends in the middle of a line, start a new line before appending. A torn line must never swallow the next answer.
- `amount` lists only parts whose amount is not 1.
- A `more` sent while `original` is showing still carries the kept parts. The answer is the original plus whatever they kept, so nothing they loved is lost. The cases call this `answer`.
- `kept` lists the parts the developer kept on purpose. `note` is their own words, at most 500 characters, possibly empty. If the developer answers before switching at all, after a round landed on something they were still trying out, `values` differs from what `mix` says. `values` is always right.
- `seconds` is play time per take, attributed to the take last switched to. Time in a hidden window, while the panel has the keyboard or after 20 seconds without input does not count. Playing on with the panel still visible does count. `blind` is true when the answer was given with names hidden.

## How a value is worked out

While `original` is showing, every dial has its original value. Otherwise, for a dial in a part whose source is a take, `yours` or `original`:

1. `original` gives the original value.
2. `yours` gives the base value, or the original when the base does not name the dial.
3. A take gives its own value, then falls back as `yours` does.
4. If the part has an amount and the dial is a number, the result is `original + (value - original) * amount`, held inside `min` and `max`. The steps are 0.4, 0.7, 1, 1.4 and 1.8.

A dial that is in the base but in no part keeps its base value. Every other dial is original. [cases.json](cases.json) has worked cases that every runtime must pass.

## What a runtime must do

1. Register dials with their originals. Apply a round only if every dial it names is registered with the right type, inside `min` and `max`, and every id is consistent. Otherwise keep the current round and report the reason. Never apply half a round.
   A dial can be bound to a property the game owns. While Takes is not changing that property, whatever the game does to it is the original. Read it again at the moment a take first moves it away, so going back never undoes a power-up. A reported value must be the value the game was really using, even when the game itself has gone outside `min` or `max`.
   Only write dials that the current take moves, or moved a moment ago. A dial no take has moved belongs to the game, in a blind test and right after a round lands too. A base value equal to the original the round was built on moves nothing, so it follows the game.
   Objects can share what is behind a dial, such as one settings asset used by every enemy. Its original is the value from before any take, and it goes back when its last object goes away. An object that gets its value just after it was bound keeps that value as its original.
   A bound property should be one the game does not write during play. If the game writes it while a take is on it, a value back at the original gets the take again, and any other value is left alone and reported as it is. `original` still goes back to the recorded original. Log one warning that names the dial and says to make it a dial the game reads instead.
2. Pick up a new `round.json` within one second, without restarting the game. Tell the player quietly. **The feel does not change until they switch.** If they kept experimenting after answering, hold exactly what they have now until the first switch. All parts are released. A game that was restarted for the new round starts on `yours` when there is a base, because that is what they had.
   A round that only lacks dials may be waiting for something to spawn. Wait 3 seconds after the first look, or 1 second after the last dial was registered, before refusing it. Keep it pending after that and apply it if the dials appear. Refuse any other fault at once.
3. Switching is instant and happens between frames. A kept part stays the same on every take and on `yours`. **`original` is always the untouched game.** Keeps and amounts are set aside while it is showing and return on the next switch. The order is the takes, `original`, then `yours` when there is a base.
   When a round has `restart` and names dials the game does not have, it is waiting for new code and not refused. Say "New versions are ready" and "They need a reload. You come back to your own mix." Leave out the second sentence when the round has no base. A web page reloads when the developer presses the switch key or the button. Other engines ask them to stop and start the game. Until then everything keeps working on the current round. `live.json` reports `"needs_restart": "r3"`. After the restart the ordinary rules apply.
4. **Blind** hides every name and shuffles in `original`. Keeping parts is unavailable while blind. Picking reveals which one it was. Sending the answer is a second step.
5. **Less and more** change a part's amount and keep it. They apply at once and are unavailable while `original` is showing.
6. **Replay** calls the moment's restart hook when one exists. Without one the control is absent. The hook may reset or recreate objects, so write bound values again after it. If the hook itself changed a bound property, that value is the new original.
7. Show whether the agent has read the last answer, from `seq` in `cursor.json`.
8. Removing or disabling Takes at any time (hiding its overlay is not disabling it) leaves the originals and gives back the pause state, the mouse and the keyboard. While the game is paused for the panel, a pause hook may save and restore the same values, so write bound values after it has resumed. Do nothing in release builds by default.
9. Never take a key the game needs without a way to change it. While the panel has the keyboard, the game must not react to it. The press that closes the panel belongs to the panel until it is released. A round that lands while the developer is typing leaves their text and the keyboard where they are.
10. Never make a network request except to the relay on this machine. If an answer cannot be delivered, keep it and send it when the connection returns.

## Relay

A web page cannot read files, so `takes.mjs serve` bridges the same files over `http://127.0.0.1:4747`.

| Request | Result |
| --- | --- |
| `GET /takes/round` | `round.json`, or 204 when there is none. Supports `ETag` and `If-None-Match`. The `Takes-Read` header has the `seq` of the last answer the agent has read, or 0, on 200, 204 and 304. |
| `POST /takes/live` | writes `live.json` |
| `POST /takes/reply` | assigns `seq`, appends the reply and returns `{ "seq": 4 }` |
| anything else under `GET` | a file from the folder given to `--game`, if given. Never anything inside a dot folder. |

The relay listens on the loopback address only, checks `Host`, accepts cross-origin requests only from `localhost`, names ending in `.localhost`, `127.0.0.1` and `[::1]`, requires `application/json` on posts and limits a body to 64 KiB. A page opened as a `file://` address cannot connect, so serve the game with `--game` instead. Every response carries a `Takes-Relay` header. A repeated reply with the same `session`, `at` and `round` is stored once.

## Tool

`node takes.mjs <command> --game <project folder>`

| Command | Purpose |
| --- | --- |
| `push <file or ->` | Validate a round, check it against `live.json` when the game is running, write it, and wait up to 5 seconds to report whether the game applied it. With `--restart` the round may use dials that the running game does not have yet. |
| `wait [--timeout seconds]` | Block until the developer answers inside the game, then print the answer in plain language followed by the JSON. Exit 0 on an answer, 3 on timeout. |
| `status` | Is a game running, which dials exist, which round is applied, any unread answer. |
| `serve [--port 4747]` | Relay for web games. |
| `clean` | Delete `.takes/` and list every leftover reference to Takes in the project, plus anything it did not search. Refuses while the game is running or an answer is unread or damaged. Exit 1 while anything remains. |
| `add <web, unity or godot>` | Copy the runtime into the project and print the three lines that connect it. |

`--json` prints machine-readable output for every command. The tool has no dependencies and needs Node 18 or later.
