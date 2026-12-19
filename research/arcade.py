"""Extract review candidates from the official MAME 0.289 -listxml archive."""

import argparse
import hashlib
import io
import os
import stat
import tempfile
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile


RUN = Path(__file__).resolve().parents[1] / ".local" / "runs" / "arcade"
XML = "mame0289.xml"
MAME = "https://github.com/mamedev/mame/releases/download/mame0289/mame0289lx.zip"
CATVER = ("https://raw.githubusercontent.com/AntoPISA/MAME_SupportFiles/"
          "5901a1f3347c49d59a992033c07fb3bb8a42d98c/catver.ini/catver.ini")
PINS = {
    MAME: "d5d8f40223aef8afddbb846c003402d4e348d07d3a867e6686267895ddbd2817",
    CATVER: "c58afd8236cb5fd5d2fd924c9801554459b8d07564e8b43b810d3d55b37e0463",
}

# Name, player request, definition, proposed implementation, check, comparison.
TERMS = [
    ("Arcade control layout", "Let me use a four-way stick for this maze.",
     "A control layout specifies which devices and directions a cabinet accepts.",
     "Map each stick to its allowed directions and resolve diagonal input before play.",
     "Roll between two directions and check which inputs reach the game.",
     "Arcade button inputs"),
    ("Arcade button inputs", "Show me which numbered buttons I need to bind.",
     "Arcade button inputs represent the numbered switches associated with a player's controls.",
     "Store button numbers per control and bind each to a separate action.",
     "Press each button alone and check its number in the input monitor.",
     "Arcade control layout"),
    ("Player input slots", "Give each player a separate set of bindings.",
     "Player slots identify the owner of each input in a control configuration.",
     "Route each binding to a player index before processing actions.",
     "Remap the second stick and check that player one keeps the original bindings.",
     "Arcade control layout"),
    ("Coin inputs", "Tell which coin chute received the token.",
     "Numbered coin inputs identify separate signals for adding credit.",
     "Detect a pulse on each chute and pass its index to the credit counter.",
     "Pulse each line once and check the source index in the event log.",
     "Arcade coinage"),
    ("Visible raster size", "Crop the game picture to its active pixels.",
     "The visible raster gives the width and height of the active image before rotation.",
     "Allocate the image from the visible bounds and omit blanking intervals.",
     "Draw a one-pixel border and verify all four edges before scaling.",
     "Display rotation"),
    ("Display rotation", "Turn the game picture to fit a vertical monitor.",
     "Display rotation sets the angle used to present the rendered image.",
     "Rotate the output rectangle and swap its dimensions for quarter turns.",
     "Mark each corner and inspect its position at all four orientations.",
     "Cabinet screen flip"),
    ("Display refresh rate", "Keep the original screen timing even when it differs from 60 Hz.",
     "Refresh rate measures how often a display cycles through an image each second.",
     "Schedule refreshes with a fractional time accumulator to preserve noninteger rates.",
     "Count refresh events over a minute and compare with the configured frequency.",
     "Visible raster size"),
    ("Emulated speaker configuration", "Preserve the speaker setup of an emulated cabinet.",
     "An emulated speaker configuration describes the sound outputs modeled for a machine.",
     "Route each modeled speaker to its own bus before mixing for the host.",
     "Send a tone to one speaker at a time and inspect the bus meters.",
     "Attract mode audio"),
    ("Starting lives setting", "Let the operator change how many lives I start with.",
     "A starting lives setting selects the initial life allowance for a new game.",
     "Read the configured allowance when creating a new player state.",
     "Change the setting between games and count lives before the first loss.",
     "Bonus life setting"),
    ("Bonus life setting", "Let the operator choose when to award extra lives.",
     "A bonus life setting selects the rule for granting additional lives during play.",
     "Track the next award threshold separately for each player.",
     "Cross the threshold twice after a score rollback and check for duplicate awards.",
     "Starting lives setting"),
    ("Arcade difficulty setting", "Let staff select an easier challenge for the cabinet.",
     "An operator difficulty setting selects a challenge preset for the game.",
     "Read the selected preset into encounter parameters at the start of play.",
     "Replay a fixed opening under two presets and compare enemy timing.",
     "Starting lives setting"),
    ("Attract mode audio", "Mute the demo while the cabinet waits for players.",
     "Attract mode audio controls which sounds play during an unattended demonstration.",
     "Gate the demo mix separately from the mix used for active play.",
     "Mute the demo and verify that starting a game restores gameplay audio.",
     "Emulated speaker configuration"),
    ("Cabinet type setting", "Let the same game work in different cabinet layouts.",
     "A cabinet type setting selects the cabinet arrangement the game should use.",
     "Associate each cabinet choice with a control and display profile.",
     "Switch profiles between games and verify the assigned controls at each position.",
     "Cabinet screen flip"),
    ("Cabinet screen flip", "Flip the display with an operator switch.",
     "A screen flip setting lets the operator invert the game image for alternate mounting.",
     "Apply the selected flip to the final picture after drawing the interface.",
     "Toggle the switch twice and check that the original corners return.",
     "Display rotation"),
    ("Arcade coinage", "Set how many coins buy a credit.",
     "Coinage specifies how coin deposits convert into game credits.",
     "Accumulate deposits until the selected price grants its credit bundle.",
     "Insert one coin below the price and then add the final coin.",
     "Coin inputs"),
    ("Free play setting", "Let visitors start a game without inserting coins.",
     "Free play allows starts without charging credits while the setting is active.",
     "Check the free play flag before debiting credits on start.",
     "Try starting with zero credits before and after enabling free play.",
     "Arcade coinage"),
    ("Continue setting", "Let staff limit how often players can continue.",
     "A continue setting controls eligibility to resume a run after losing.",
     "Evaluate the selected policy before offering a continue or accepting payment.",
     "Exhaust the configured allowance and check that another continue is blocked.",
     "Starting lives setting"),
    ("Arcade service mode", "Give technicians a way to test the cabinet.",
     "Service mode selects maintenance or diagnostic functions outside ordinary play.",
     "Route boot to a diagnostic menu when the service switch is enabled.",
     "Disable the switch and confirm the next boot returns to ordinary play.",
     "Cabinet type setting"),
]

DIPS = {
    "Lives": "Starting lives setting", "Bonus Life": "Bonus life setting",
    "Difficulty": "Arcade difficulty setting", "Demo Sounds": "Attract mode audio",
    "Cabinet": "Cabinet type setting", "Flip Screen": "Cabinet screen flip",
    "Coinage": "Arcade coinage", "Free Play": "Free play setting",
    "Allow Continue": "Continue setting", "Service Mode": "Arcade service mode",
}
GENRES = {"Shooter", "Fighter", "Platform", "Puzzle", "Driving", "Sports",
          "Maze", "Ball & Paddle", "Climbing"}
CONTROLS = {
    "joy": "joystick", "doublejoy": "dual joystick", "lightgun": "light gun",
    "stick": "analog stick", "trackball": "trackball", "dial": "dial",
    "paddle": "paddle", "only_buttons": "buttons only", "positional": "positional control",
    "pedal": "pedal",
}
EXCLUDE = re.compile(
    r"bootleg|hack|proto(?:type)?\b|unlicensed|unofficial|homebrew|multi.game|location test|"
    r"test (?:program|rom)|gambl|casino|mahjong|poker|pachinko|bingo|medal|roulette|"
    r"redemption|betting|lottery|payout|slot machine|unknown|\?", re.I)
PAYOUT = re.compile(
    r"payout|pay out|medal|bet|ticket|hopper|redemption|gambling|lottery|prize|"
    r"credit limit|winner paid|dispenser|jackpot|coupon|return rate", re.I)


def _safe_path(path):
    """Reject redirections in the research directory or the output itself."""
    path = path.absolute()
    for ancestor in reversed(path.parents):
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_reparse_tag", 0):
            raise ValueError("Linked or invalid research directory")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_reparse_tag", 0)):
        raise ValueError("Unsafe research file")


def _write(path, payload):
    _safe_path(path)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".arcade-")
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(payload)
        _safe_path(path)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def source(url, folder, fetch):
    """Verify the same bytes on a cold fetch and on every offline read."""
    path = folder / url.rsplit("/", 1)[1]
    _safe_path(path)
    if path.exists():
        data = path.read_bytes()
    elif fetch:
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read(24 * 1024 * 1024)
    else:
        raise FileNotFoundError(f"Missing {path}. Use --fetch to cache both sources.")
    if hashlib.sha256(data).hexdigest() != PINS[url]:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    if not path.exists():
        _write(path, data)
    return data


def categories(text):
    result = {}
    section = None
    for line in text.splitlines():
        if line.startswith("["):
            section = line
        elif section == "[Category]" and "=" in line:
            name, genre = line.split("=", 1)
            if name in result:
                raise ValueError(f"Duplicate category for {name}")
            result[name] = genre
    return result


def eligible(m, genre):
    # Omit ambiguous releases and alternate editions that have separate parent IDs.
    if m.get("name") in {"b2b", "pkscram", "puckpkmn", "pdriftl", "r2dx_v33", "rbislande"}:
        return False
    if (genre.partition(" / ")[0] not in GENRES or "*" in genre
            or re.search("Cards|Horse Racing|Multiplay", genre)):
        return False
    if (m.get("cloneof") is not None or m.get("runnable", "yes") != "yes"
            or any(m.get(k, "no") != "no" for k in ("isbios", "isdevice", "ismechanical"))
            or m.find("softwarelist") is not None):
        return False
    driver = m.find("driver")
    if (driver is None or driver.get("status") != "good" or driver.get("emulation") != "good"
            or any(driver.get(k, "no") != "no" for k in ("unofficial", "incomplete", "nosoundhardware"))
            or m.find("rom") is None or any(r.get("status", "good") != "good"
                                           for tag in ("rom", "disk") for r in m.findall(tag))):
        return False
    title, maker = m.findtext("description"), m.findtext("manufacturer")
    if (not title or not maker or not re.fullmatch(r"\d{4}", m.findtext("year", ""))
            or EXCLUDE.search(f"{title} {maker} {genre}")
            or any(PAYOUT.search(s.get("name", "")) for s in m.iter("dipswitch"))
            or any(PAYOUT.search(v.get("name", "")) for v in m.iter("dipvalue"))):
        return False
    displays = m.findall("display")
    inputs, sound = m.find("input"), m.find("sound")
    return (len(displays) == 1 and displays[0].get("type") == "raster"
            and all(displays[0].get(k) for k in ("rotate", "width", "height", "refresh"))
            and sound is not None and int(sound.get("channels", 0)) > 0
            and inputs is not None and int(inputs.get("coins", 0)) > 0
            and int(inputs.get("players", 0)) > 0 and inputs.find("control") is not None
            and all(c.get("type") in CONTROLS for c in inputs.findall("control")))


def settings(m):
    """Skip ambiguous switches and values dependent on other settings."""
    for label, term in DIPS.items():
        matches = m.findall(f"dipswitch[@name='{label}']")
        if len(matches) != 1 or matches[0].find(".//condition") is not None:
            continue
        values = matches[0].findall("dipvalue")
        names = [v.get("name", "") for v in values]
        defaults = [v.get("name") for v in values if v.get("default") == "yes"]
        if (len(defaults) != 1 or len(names) < 2 or len(set(names)) != len(names)
                or any(not n or re.search(r"\?|cheat|unused|unknown|invalid|duplicate|not working", n, re.I)
                       for n in names)):
            continue
        others = [f"‘{n}’" for n in names if n != defaults[0]]
        if len(others) == 1:
            choices = f"The other choice is {others[0]}."
        elif len(others) <= 5:
            choices = f"The alternatives are {', '.join(others[:-1])} and {others[-1]}."
        else:
            choices = f"The {len(others)} alternatives include {', '.join(others[:2])} and {others[2]}."
        yield (term, f"dipswitch[@name='{label}']/dipvalue (@name, @default)",
               f"sets the ‘{label}’ DIP switch to ‘{defaults[0]}’ by default. {choices}")


def hardware(m):
    inputs, display = m.find("input"), m.find("display")
    yield ("Player input slots", "input/@players",
           f"numbers player inputs up to player {inputs.get('players')}.")
    yield ("Coin inputs", "input/@coins",
           f"lists {inputs.get('coins')} as the highest coin input number.")
    player = "" if inputs.get("players") == "1" else "[@player='1']"
    path = f"input/control{player}"
    controls = m.findall(path)
    layouts, buttons = [], []
    fields = ["@type"]
    for c in controls:
        device = c.attrib["type"]
        directions = []
        for key in ("ways", "ways2", "ways3"):
            if ways := c.get(key):
                fields.append("@" + key)
                directions.append(f"{ways}-way" if ways.isdigit() else ways)
        layout = CONTROLS[device]
        if directions:
            layout += " (" + " / ".join(directions) + ")"
        layouts.append(layout)
        if c.get("buttons"):
            buttons.append(f"{c.get('buttons')} on the ‘{device}’ control")
    if layouts:
        yield ("Arcade control layout", f"{path} ({', '.join(fields)})",
               f"lists the player 1 controls as {', '.join(layouts)}.")
    if buttons:
        yield ("Arcade button inputs", f"{path} (@type, @buttons)",
               f"sets the player 1 buttons field to {' and '.join(buttons)}.")
    yield ("Visible raster size", "display (@type, @width, @height)",
           f"models a visible raster of {display.get('width')} × {display.get('height')} pixels before rotation.")
    yield ("Display rotation", "display/@rotate",
           f"specifies {display.get('rotate')}° of display rotation.")
    yield ("Display refresh rate", "display/@refresh",
           f"sets the emulated display refresh rate to {display.get('refresh')} Hz.")
    yield ("Emulated speaker configuration", "sound/@channels",
           f"reports a modeled speaker count of {m.find('sound').get('channels')}.")


def observations(stream, genres):
    seen = set()
    for _, m in ET.iterparse(stream):
        if m.tag == "mame" and m.get("build") != "0.289 (mame0289)":
            raise ValueError("Expected the MAME 0.289 release XML")
        if m.tag != "machine":
            continue
        name = m.attrib["name"]
        if eligible(m, genres.get(name, "")):
            game = m.findtext("description")
            title = game.partition(" (")[0]
            key = re.sub(r"[\W_]", "", unicodedata.normalize("NFKD", title.casefold()))
            dips = list(settings(m))
            if key and key not in seen and len(dips) >= 2:
                seen.add(key)
                for term, field, fact in [*hardware(m), *dips]:
                    locator = f"MAME 0.289 emulation, {XML}, machine[@name='{name}']/{field}"
                    yield term, game, MAME, locator, "implementation", f"For {title}, MAME {fact}"
        m.clear()


def write_tsv(path, rows):
    with io.StringIO() as out:
        for row in rows:
            if not all(s and s.isprintable() and s == s.strip() for s in row):
                raise ValueError(f"Invalid TSV row {row!r}")
            out.write("\t".join(row) + "\n")
        _write(path, out.getvalue().encode("utf-8"))


def extract(folder=RUN, *, fetch=False):
    _safe_path(folder / "observations.tsv")
    _safe_path(folder / "terms.tsv")
    folder.mkdir(parents=True, exist_ok=True)
    genres = categories(source(CATVER, folder, fetch).decode('utf-8-sig'))
    with ZipFile(io.BytesIO(source(MAME, folder, fetch))) as archive, archive.open(XML) as stream:
        rows = list(observations(stream, genres))
    terms = [(name, "Arcade cabinets", *fields) for name, *fields in TERMS]
    pairs = {(r[0], r[1]) for r in rows}
    games = {r[1] for r in rows}
    if len(games) < 1000 or len(rows) < 9000 or len(rows) != len(pairs):
        raise ValueError("Insufficient coverage or repeated game and term")
    if {r[0] for r in rows} != {r[0] for r in terms}:
        raise ValueError("Term and observation coverage differ")
    write_tsv(folder / "terms.tsv", terms)
    write_tsv(folder / "observations.tsv", rows)
    return len(games), len(rows), len(terms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing pinned metadata")
    count, facts, glossary = extract(fetch=parser.parse_args().fetch)
    print(f"{count} games, {facts} observations, {glossary} terms in {RUN}")
