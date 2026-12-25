---
name: takes
description: Put two to four playable options inside the developer's running game so they can switch between them mid-play, keep the parts they like and answer without leaving the game. Use when a game developer says something feels, looks or sounds wrong, weak, boring, cheap or off and the fix is a matter of taste, or asks to try, compare or tune options.
---

# Takes

The developer knows what they like when they play it. Give them something to play. They switch between options in their own game, keep the parts they like and type a reaction. You get the exact values they felt and answer with new options while the game keeps running.

The tool is `takes.mjs` in the same folder as this file. Run it from there by its full path, written below as `<takes>`. It needs Node 18 or newer. If the folder holds only this file, clone https://github.com/2kew/gamedev-expert-prompt outside the game and use its `skills/takes` folder.

**Skip this for a settled request.** "Set coyote time to 120 ms" means set it to 120 ms. Skip it for bugs too. If a hit does not register, fix the hit.

## 1. Find out why it feels that way

Read the code for the moment they are describing. Run it if you can. Write down what happens now on every beat, in order, with numbers. For a weak sword hit that might be: the enemy loses health on frame 6, nothing moves, no sound, the next swing is ready 0.5 s later. The gaps in that list are your material.

If a bug is the real cause, say so and fix that first.

## 2. Add dials that change nothing

A dial is one live value the game reads. Connect Takes with `node <takes>/takes.mjs add <web|unity|godot> --game <project>` and follow what it prints.

- Expose values that already exist, using their current value as the original.
- When an effect does not exist yet, build it with an original that turns it off, such as `hitstop_ms` at 0.
- With every dial at its original the game must behave exactly as before. Check this before you go on.
- Give numbers a `min` and `max` you have thought about.
- **Build a few more dials than the first round needs.** A new round of values lands while they play. A new dial means new code, and that usually means a restart. If their next note could be about sound or timing, have those dials ready. When a round does need new code, finish the code first, then `push --restart`. The game offers the reload and brings them back to their own mix.
- Rules the player competes under, such as damage, health, hit timing and detection, stay out unless the request is about them. If a dial touches one, say so in the part's `notice`.
- Add a **moment** if the situation takes more than a few seconds to reach. Put the player back in front of the enemy with the same health and the same random seed. Comparing two takes in two different fights compares the fights. If the round is about one weapon, move or place, the moment puts it in their hands. Never make them remember to pick it. It must also work from a game over screen.

## 3. Make takes that disagree

Each take is a different answer to "what should this feel like?" Light, medium and heavy is one answer at three volumes, and it teaches the developer nothing about their own taste. For a weak hit, one take might make the game react, one might make the enemy react and one might make the player faster.

- Two or three takes. Four only when there really are four ideas.
- Make the difference obvious within one try. They can ask for subtle afterwards.
- Split each take into parts a player could name: "Freeze on hit", "Enemy knockback". Parts are what they keep and combine, so each one has to make sense without the others.
- Put one real term in `term`, the single most useful one. It is how they will ask for this next time.
- Say what it is like to play, not why it is good. The developer is the judge.

Write the round as JSON in the format shown in [PROTOCOL.md](PROTOCOL.md#roundjson), then:

```sh
node <takes>/takes.mjs push round.json --game <project>
```

If a developer opens the panel with no round loaded, they can type what feels wrong there. `wait` returns it, and you start at step 1.

## 4. Hand over and wait

Tell them one thing to try and how to switch, in two sentences. Do not describe the takes. They should find out by playing. Then run:

```sh
node <takes>/takes.mjs wait --game <project>
```

It returns when they answer inside the game. If it times out, run it again. Nothing is lost. If your shell cannot wait, ask them to say "done" in chat and run it then.

## 5. Answer with what they felt

The reply has the exact value of every dial at the moment they answered. Use those numbers. "A bit less" is less than what they were playing, not less than the take you had in mind.

| They answered | You do |
| --- | --- |
| **More** with a note | The next round already starts from exactly what they had, kept or not, so set only what should move. If they disliked something, turn it off once in `base` and every take loses it. Then leave that part out of the round. Make each new take a different reading of the note. |
| **More** without a note | Look at what they kept and where they spent time. Offer new ideas for the parts they left at original. |
| **Use this** | Go to step 6. |
| **None** | Leave the game as it was. Ask what they were hoping would happen. Your idea of the problem was probably wrong, so do not send another round until you know why. |

If original won, or won blind, that is a real result. It means these changes were not worth making. Say so.

Two or three rounds is normal. If the third one is not closer, stop and talk.

## 6. Build it properly

Make the chosen values the ordinary code. Delete the parts that lost, the dials, the overlay and the connection. Then:

```sh
node <takes>/takes.mjs clean --game <project>
```

It lists anything left over. Run the game's own checks. Finish by telling them what changed, in their words with the real term once: "Hits now freeze for 80 ms (that is hitstop) and the enemy slides back. You left the camera alone." Mention anything you saw affect another system.

## Limits

- The Unity version has not been run inside the Unity Editor yet. Tell the developer before you connect it, and check with them that the first switch and `original` work.
- Takes changes a running development build. It does not replace playtesting with other people.
- Work on a branch or a clean tree so all of this can be undone.
- Notes typed in the game are feedback on the takes. Bigger requests belong in chat.
