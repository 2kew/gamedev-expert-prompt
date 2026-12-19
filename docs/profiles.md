# Game profiles

Open [Games](../profiles/index.html) offline. Search by title, system or genre. Open a decision and inspect the sources behind each observation. Include only the examples you want to carry into System designer.

The directory includes 505 profiles and 5,054 observations. Each observation links to a suggested exercise in Labs. The guide matches the subject to an exercise and falls back to the observation area. These are examples for practicing a design decision. They provide no evidence about a particular game’s renderer or code. Open an exercise in its own tab and close it to resume the original search.

For the same records in a terminal, try

```sh
python profiles.py "What makes combat in Sekiro responsive?"
python profiles.py 814380 --json
```

A profile has a unique AppID, a player decision, at least ten distinct sourced observations covering four or more areas, and three separate pieces of analysis. The interpretation connects the observations. The adaptation suggests an original design change. The playtest describes a way to check that change. No test outcome or engine implementation is implied. An unknown area means the selected sources leave that question open.

For example, the [Sekiro mechanics guide](https://support.activision.com/sekiro/articles/sekiro-shadows-die-twice-game-mechanics) describes the timing of a deflection and its effect on posture. The [prosthetic guide](https://support.activision.com/sekiro/articles/using-the-shinobi-prosthetic-in-sekiro-shadows-die-twice) adds another set of combat choices. Those instructions help explain how a player can respond to pressure. They supply no input latency measurement.

## How to check the sources

The public records in [games.json](../profiles/games.json) contain authored paraphrases. Steam citations describe publisher claims at the [pinned revision](storefront.md). A listing can describe one mode, platform or release. It cannot establish present availability or measured runtime behavior.

To audit the profile and gameplay pattern locators against the original CSV, use

```sh
python research/features.py /path/to/steam.csv
```

The checker verifies the input digest, AppIDs, titles, listing URLs and nonempty character ranges. Each range indexes the decoded About the game field, starting at zero and excluding the end offset. Read the surrounding text to check the actor, action, mode and any qualifications. The checker reports support article citations separately for manual inspection.

After editing records, run `python build_guide.py` and then `python build_guide.py --check`. Both offline catalogs are generated from the validated public data. The project installer includes both catalogs.
