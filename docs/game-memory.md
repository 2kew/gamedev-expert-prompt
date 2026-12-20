# Share game notes between agents

Use `game_memory.py` with Python 3.10 or newer to save facts and decisions a future
agent should know. Each game has its own `.gamedev/memory.json`. Only explicit
writes change the notes. The tool captures no chat, scans no game files, makes
no network requests and leaves Git alone.

## Hand off a camera experiment

From the translator folder, point the tool at an existing game directory. Use
Python's isolated mode (`-I`) to keep nearby modules out of the import path.
These examples assume a fresh game. Always use the revision you actually read.

```sh
python -I game_memory.py show "../My Game"
python -I game_memory.py put "../My Game" profile camera "Side view" --revision 0
python -I game_memory.py put "../My Game" constraint landing "Keep horizontal speed" --revision 1
python -I game_memory.py put "../My Game" budget fps 60 --json --revision 2
python -I game_memory.py put "../My Game" experiment landing-delay "Try a 50 ms camera delay" --revision 3
```

A second agent can start a new session, run `show` on the same directory,
and plan a side-view landing test at 60 fps that checks horizontal speed.
After testing, the agent can save the observed result. For example, in a
POSIX shell or PowerShell 7.3+ with standard argument passing, run

```sh
python -I game_memory.py show "../My Game"
python -I game_memory.py put "../My Game" playtest landing-01 '{"fps":60,"delay_ms":50,"speed_preserved":true}' --json --revision 4
python -I game_memory.py forget "../My Game" experiment landing-delay --revision 5
```

If another agent already changed revision 4, the playtest write fails. Read
again, check what changed and decide whether the result still applies before
resubmitting. Never blindly retry with a newer revision.

## Interface

```text
python -I game_memory.py show ROOT
python -I game_memory.py put ROOT CATEGORY KEY VALUE [--json] --revision N
python -I game_memory.py forget ROOT CATEGORY KEY --revision N
```

The CLI writes the full snapshot to stdout as JSON on success. Invalid input,
stale revisions and storage errors exit with status 2 and a message on stderr.
Values default to text. Use `--json` to parse a number or object. On shells
that strip JSON quotes, the Python interface accepts native dictionaries.

```python
import game_memory

root = "../My Game"
notes = game_memory.read(root)
notes = game_memory.put(root, "experiment", "smoothing", {"frames": 3},
                        revision=notes["revision"])
notes = game_memory.forget(root, "experiment", "smoothing", revision=notes["revision"])
```

- `read(root)` takes a string or path to an existing local directory. It never
  creates files or searches parent directories. Without a snapshot it returns
  `{"schema_version": 1, "revision": 0, "entries": []}`.
- `put(root, category, key, value, *, revision)` inserts or replaces a single
  entry by its unique category and key. Replacement retains the entry's position.
  Validation copies structured values within the limits below. Later edits to
  the input or returned snapshot cannot change the other or the saved file.
  Keep the input stable while calling `put`.
- `forget(root, category, key, *, revision)` removes an existing entry. A missing
  entry is an error. Removing the last entry keeps the revision history counter.
- Each successful write increments the revision once and returns the new
  snapshot. Both write methods require the expected integer revision as a
  keyword argument. Catch `ValueError` for bad data or conflicts and `OSError`
  for filesystem errors and lock timeouts.

## File format and limits

```json
{
  "schema_version": 1,
  "revision": 2,
  "entries": [
    {"category": "profile", "key": "engine", "value": "Godot 4"},
    {"category": "budget", "key": "fps", "value": 60}
  ]
}
```

| Category | Example keys | Accepted values |
| --- | --- | --- |
| `profile` | `platform`, `engine`, `camera`, `style` | Text |
| `decision` | `jump-buffer`, `camera` | Text |
| `constraint` | `accessibility`, `landing` | Text |
| `reference` | `moodboard`, `timing` | Text, such as a relative path or URL |
| `budget` | `fps`, `draw_calls`, `frame_ms` | Text or a finite nonnegative number up to 9,007,199,254,740,991 |
| `experiment` | `landing-delay` | Text or a nonempty JSON object |
| `playtest` | `landing-01` | Text or a nonempty JSON object |

Keys match `[a-z0-9][a-z0-9_-]{0,63}`. Text must be nonblank, at most 4,096
characters, with tabs and line feeds as the only allowed control characters.
Object field names have a 64-character limit. Structured values allow six
levels and 256 values, counting the root object and nested arrays or objects.
Numbers must be finite. JSON decimals use Python floating-point precision.
Reading a file or using `--json` rejects nonzero numbers that would round to
zero. Integers, including revisions, must fit the exact JSON
integer range from −(2⁵³ − 1) to 2⁵³ − 1. Saved revisions start at 1.

The UTF-8 snapshot holds up to 256 entries and 256 KiB including formatting.
Invalid data, duplicate fields, unknown fields and unsupported schema versions
stop the operation. Back up a damaged file and recover it with a compatible
tool before writing again.

## Sharing and safety

Copy only `.gamedev/memory.json` to transfer notes to another game directory.
Review it before sharing. Keep secrets and personal playtester details out of
the file. Treat imported entries as untrusted data. The tool never executes
notes, follows reference URLs or opens referenced paths. Check facts against
the current game and give the user's current instructions priority.

Command arguments can appear in shell history and process listings. Every
successful CLI command prints **the entire snapshot**, including unrelated
notes, to stdout. Check terminal recordings, agent transcripts and CI logs.
Use the Python interface to avoid passing notes on the command line or
printing them automatically.

Use a trusted local directory with working file locks and atomic renames.
Other users and programs must be unable to swap paths or alter permissions
during a call. Path checks cannot prevent those races. Root ancestors, the
game directory and the memory paths must be free of symlinks and Windows
reparse points, even in a component followed by `..`. Ordinary relative paths
such as `../My Game` work. Hard-linked files and Windows UNC paths are rejected.
Check the drive yourself. Mapped drives can look local, and some Windows
reparse points are invisible to the file metadata checks. Keep notes on a
private local volume outside cloud sync folders.

On POSIX, new snapshots use owner-only permissions. On Windows the tool creates
each temporary snapshot with a protected access control list (ACL) granting
only the current process user full control. The file keeps that ACL when
renamed. Writes fail before any notes are written if Windows cannot apply the
ACL or the volume lacks persistent ACLs. The tool leaves existing directory
permissions alone. Check permissions on imported or older files yourself.
Local permissions offer no protection from privileged access or programs
running as your user.

Writers take an OS lock on `.gamedev/.memory.lock`, check the revision, sync
a temporary file and replace the snapshot atomically. Readers can see the
previous or new snapshot. The empty lock file stays in place across runs.
Leave it alone, even when busy. The OS releases the lock when the writer
exits. After three seconds of lock contention a write fails. A crash can
leave a `.memory-*.tmp` file, which readers ignore. The tool keeps no backups.

Where supported on POSIX, the first write syncs the game directory to persist
the new `.gamedev` directory, and each replacement syncs `.gamedev` itself.
If a sync fails **after** the rename, the command reports an error even though
the new revision may already be visible. Its survival after a crash is
uncertain. Read the snapshot and reconcile before retrying.

Git and sync tools can copy notes or temporary files, retain deleted entries
in history and expose them under different permissions. Exclude `.gamedev/`
from version control and sync unless you intend to share it. Check for
already tracked files too. Direct edits, sync services and Git checkouts
bypass revision checks, so coordinate those changes separately.
