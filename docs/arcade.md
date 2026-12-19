# Arcade machine observations

[The extractor](../research/arcade.py) produces private research candidates from
the [official MAME 0.289 release](https://github.com/mamedev/mame/releases/tag/mame0289).
The observations describe the **emulated machine configuration**. They establish
neither original cabinet wiring nor behavior observed in a running game.

## Reproduce the files

Run from the repository root with Python 3.10 or later. The first command downloads
each missing metadata file once. The second regenerates both outputs offline.
The third runs only the arcade tests, including the complete extraction when
the inputs are cached.

```sh
python -B research/arcade.py --fetch
python -B research/arcade.py
python -B -m unittest discover -s tests -p test_arcade.py -v
```

The script checks both source hashes on every run and stops on a mismatch.
It reads one named XML member directly from the archive. It downloads no ROMs
or executables, runs no downloaded code and makes no catalog changes.
Inputs and outputs stay in the ignored directory `.local/runs/arcade/`.

| File | SHA-256 |
| --- | --- |
| [mame0289lx.zip](https://github.com/mamedev/mame/releases/download/mame0289/mame0289lx.zip) | `d5d8f40223aef8afddbb846c003402d4e348d07d3a867e6686267895ddbd2817` |
| [catver.ini](https://raw.githubusercontent.com/AntoPISA/MAME_SupportFiles/5901a1f3347c49d59a992033c07fb3bb8a42d98c/catver.ini/catver.ini) | `c58afd8236cb5fd5d2fd924c9801554459b8d07564e8b43b810d3d55b37e0463` |
| observations.tsv | `8f98c162ef5ccb58b99b6b934e4505035437acdd4dafda297d3798c7d4724116` |
| terms.tsv | `e321300ddcb7caf37cf0d97df67d2e1ef65440ca9340752ecda6deda89b86ef3` |

Both outputs are headerless UTF-8 with tabs and LF line endings.

* `observations.tsv` contains 14,964 rows across 1,236 distinct game labels.
  Fields are term, game, URL, locator, kind and observation. Each game contributes
  9–17 distinct fields or settings, with one row at most per term.
* `terms.tsv` contains 18 proposed glossary entries. Fields are term, topic,
  request, definition, implementation, check and related term. Every term has
  evidence. Implementation ideas and checks are suggestions.

These files carry no review verdict or date. Follow the [evidence procedure](evidence.md)
for independent review before publication.

## Selection

MAME's [listxml](https://docs.mamedev.org/commandline/commandline-all.html#mame-commandline-listxml)
includes computers, devices and many other systems. The extractor joins the
machine short name to the Category section of [AntoPISA's matching CatVer 0.289
revision](https://github.com/AntoPISA/MAME_SupportFiles/commit/5901a1f3347c49d59a992033c07fb3bb8a42d98c).
CatVer only selects candidates. All reported fields come from MAME.

* Include shooting, fighting, platform, puzzle, driving, sports, maze,
  ball and paddle, and climbing games. Exclude flagged categories, cards,
  horse racing, multiplay, suspect descriptions, gambling controls and payout
  indicators. Omit six further IDs with ambiguous releases or alternate editions
  (`b2b`, `pkscram`, `puckpkmn`, `pdriftl`, `r2dx_v33`, `rbislande`).
* Require a runnable parent machine, a named maker, a four-digit year, good
  driver and emulation status, and good ROM and disk metadata. Exclude clones,
  BIOS, devices, mechanical systems, software lists, incomplete or unofficial
  drivers, and titles marked as bootlegs, prototypes or location tests. XML
  defaults apply when flags are omitted. A shared BIOS dependency can appear
  on a parent as `romof`. MAME's clone marker is `cloneof`.
* Require one raster display, positive speaker, player and coin fields,
  recognized controls and at least two unambiguous operator settings.
  Keep the first qualifying machine in archive order per case-folded,
  punctuation-insensitive title before the first parenthetical suffix.
  Preserve the full XML description, including edition, in the game column.

This is a conservative subset. Parent status and genre are metadata checks.
Alternate releases under different names may still exist. No game has been
booted or checked against an original board in this process.

## Check an observation

Open `mame0289.xml` in the cached ZIP. Check the internal DTD and build
`0.289 (mame0289)`, find the machine named in the locator and read the
indicated attributes. For example, `dkong` identifies Donkey Kong (US set 1).
Its display specifies 256 × 224 visible pixels, rotation 270° and refresh
60.606061 Hz. The Bonus Life switch marks 7000 as the default. The separate
player 1 joystick entry has four directions and a buttons field of 1.

The release's [XML exporter](https://github.com/mamedev/mame/blob/mame0289/src/frontend/mame/infoxml.cpp)
explains several field conventions.

* `output_input` uses the highest player and coin indices. These do not establish
  simultaneous play or a physical chute count. A one-player control omits
  `player`. Control descriptions cover player 1 only. `joy` denotes a joystick,
  `doublejoy` a pair and `stick` an analog stick. The buttons field can represent
  a maximum button index. Its value is reported per control without adding
  across devices or guessing what the buttons do.
* `output_display` gives the visible area before rotation and the refresh
  frequency in Hz. Actual gameplay frame rate and host presentation timing
  remain unknown. `output_sound` counts modeled speaker devices. This alone
  cannot establish stereo separation or the mix heard by a player.
* A DIP switch must have a unique name within the machine, distinct labeled
  options, exactly one default and no conditions. Skip ambiguous labels.
  Each setting contributes one observation covering the default and choices.
  For more than five alternatives, give their count and the first three in XML
  order. Labels describe the configuration exposed by MAME. No gameplay effect
  is inferred from them.

Control strings such as `vertical2` and `5 (half8)` reproduce MAME export values. They do not establish how the physical stick was gated. The 1,236 title records share 1,037 distinct reported profiles. These observations come from one machine listing and cannot corroborate one another.

## Attribution

The [0.289 COPYING file](https://github.com/mamedev/mame/blob/mame0289/COPYING)
credits MAMEdev and contributors, copyright 1997–2026, and identifies GPL
version 2 for the program, with individual source file notices. The XML archive
contains the machine listing without a separate license file.
[CatVer](https://www.progettosnaps.net/catver/) is copyright AntoPISA,
2015–2026. Its distribution readme gives no separate redistribution grant.
Keep the source files in the local cache. These notices do not confer rights
to any game software, artwork or trademarks.
