# Research quality cycle

Run from a source checkout with Python and the standard library.

```sh
python quality.py
python quality.py --limit 5 --save
python quality.py --include-gaps --save
```

The default run validates and reads the published catalog and glossary, including evidence and notes. It prints a JSON summary and the top 20 leads. It does no networking, reads no private feedback and writes no queue. Spell out each option in full. Use `--limit 0` for summary and check results alone. Findings are normal (exit 0). A load, file or option validation failure returns 1, and argparse usage errors return 2. Existing loader errors such as malformed records or exact duplicate glossary citations must be corrected before triage.

1. Review the highest priority leads. Follow the subject back to the mechanic ID, game ID or exact glossary name. Glossary example numbers start at 1 in loaded order and can change after edits.
2. Check the cited passage, game edition and conditions. Collect independent evidence and a reproducible check. Follow [contribution guidance](../CONTRIBUTING.md) and the [proposal review process](proposals.md).
3. Repeat the same command after reviewed changes. Each `--save` atomically replaces the full snapshot in `.local/quality/queue.json`, including counts and checks, regardless of the display limit. Resolved items disappear. There is no history, automatic scheduling, publication or change to the source records. A later offline snapshot drops earlier online results.

## Interpreting the queue

Higher scores come first. Ties sort by subject and detail. Scores express editorial priority. They are not confidence estimates.

| Score | Lead | Review |
| --- | --- | --- |
| 100 | possible_conflict | Same concept and game title, with matching words after simple negation removal but opposite polarity. Check context manually. |
| 95 | search_gap | A consented failed search has no normalized exact match among names, IDs, aliases, example requests or phrases. Consider a synonym first. |
| 90, 85 | invalid_source, source_review | A source fails offline URL validation or a sampled HEAD check lacked a 2xx result. |
| 80 | duplicate_claim | Repeated normalized wording for the same game and concept. Distinct citations can be useful corroboration. |
| 75 | weak_plan | Mechanics plan structure, repeated triggers, inconsistent outcomes, placeholder results or tests copied from steps. Glossary checks look for missing, placeholder or identical change and check text. |
| 70, 65 | duplicate_definition, name_overlap | Matching definitions or overlapping normalized names and aliases. |
| 60 | missing_example | No examples or only general game descriptions without a scoped mechanics observation. |
| 40 | missing_plan | No optional mechanics plan yet. |

Promoted terms with matching names and definitions and mirrored claims on the same URL are counted separately. Game-wide descriptions contribute source links only. The checks cannot resolve paraphrases, infer numeric disagreements, verify truth or judge the play experience. These are leads for human review. Indexes group records by keys in one pass, then findings are sorted. Memory grows with the observations and queue.

## Private feedback

Use [the existing gap workflow](research.md) only after consent. Record a sanitized failed search with `python research.py gap "enemies wait their turn to attack" --consent`. No searches are captured automatically. Only `--include-gaps` reads local gap records and rechecks consent, phrase and filename. The output contains IDs for unresolved searches, never their phrases. Treat IDs as private. After `python research.py forget GAP_ID`, rerun with `--save` to remove stale IDs from the snapshot. Keep feedback and snapshots local.

Online probes finish before feedback is read. Each save holds `.local/quality/.queue.lock` from before the feedback read through snapshot replacement. If another writer holds the lock, the save exits with code 1. Retry after that writer finishes. If an interrupted save leaves the lock behind, confirm no save is running before removing it. The last successful write determines which checks appear in the snapshot.

## Optional source availability

Offline runs count distinct valid document links (ignoring fragments) and those requiring manual checks. Offline validation cannot establish reachability. For a host whose public citation paths you have reviewed, opt in explicitly.

```sh
python quality.py --online-host store.steampowered.com --sample 3
python quality.py --online-host store.steampowered.com --sample 3 --offset 3
```

The exact lowercase DNS host receives HEAD requests for sorted eligible paths. DNS and the destination can observe the lookup or request and your IP. Use only public, non-sensitive sources. No feedback, headers with credentials, cookies or proxy settings are forwarded. Requests use HTTPS port 443, ASCII paths with a limited character set, a 2048-character address limit, no queries or percent escapes and no fragments. IPv4 only. The worker rejects nonpublic or mixed IPv4 answers and pins the connection to a validated IP while verifying TLS against the hostname. It reads up to 512 bytes of status line, follows no redirects and downloads no response body. Each subprocess has an eight-second timeout. The sample defaults to five and is capped at twenty per invocation. A redirect, HEAD refusal, network error or blocked target needs manual review. A success only indicates that the server answered. Shared documents show the first associated record.

## Python API

```python
import quality

report = quality.run_cycle(save=False, include_gaps=False)
for lead in report["queue"][:5]:
    print(lead["kind"], lead["subject"], lead["detail"])
```

`run_cycle(root=ROOT, *, save=False, include_gaps=False, **options)` reloads both layers. For already loaded data use `audit(terms, games, rows, *, root=ROOT, include_gaps=False, online_host=None, sample=5, offset=0)`. Both return a dictionary with `stats`, per-kind `counts`, sampled `checks` and the complete ranked `queue`. Use `plan_issues(plan)` for an individual candidate mechanics plan. Run focused tests with `python -m unittest discover -s tests -p test_quality.py`.

## Evaluate retrieval and system design

Run `python evaluate.py --strict` from the translator folder. Use `--limit 100` for a quick sample in file order, `--topics` for a topic breakdown or `--failures` for missed results. The inputs come from the published glossary and [design queries](../research/design-queries.json). No private logs are used.

* **Requests** counts distinct normalized player requests. If two concepts share a request, either is accepted.
* **Replay** checks that the first result still matches a published request when the lookup can use that request. It catches broken indexes and collisions.
* **Blind first** and **blind top five** repeat the queries without the player phrases, exact request routes or game lookup. The ranker can still see names, aliases, meanings, checks, implementation suggestions and words from up to four observations with title words removed. This measures text overlap on the catalog itself. It cannot predict accuracy on new player language.
* **Designs** checks separate compound requests against expected decisions, required and forbidden mechanisms, specified event connections and prerequisite order. Each mechanism must appear in exactly one phase. The fixtures check selected contracts and leave other design details open.
* **Routing** checks separate questions through the mechanic resolver and complete answer path. These include explicit exclusions, competing choices, multiple games, unsupported editions, standalone game questions and requests for code. Unexpected choices and code fail when the case specifies an exact set.

Strict mode returns a failure for a missed replay, a routing error or a broken design contract. Review the blind scores separately, especially after adding ambiguous terms. Compare runs on the same set of requests before attributing changes to the ranking algorithm.


### Results for the 10,919-term glossary

The offline run used 10,919 distinct player requests and one expected concept per request. It also exercised 26 system designs and 21 integrated routing decisions. These sets are part of the repository, so the results describe this version of the catalog.

| Check | Passed or retrieved | Total |
| --- | ---: | ---: |
| Published request replay, first result | 10,919 | 10,919 |
| Request text hidden from the index, first result | 1,981 | 10,919 |
| Request text hidden from the index, first five | 3,659 | 10,919 |
| System design contracts | 26 | 26 |
| Integrated routing contracts | 21 | 21 |

The gap between replay and blind retrieval matters when the player uses unfamiliar words. If the top result misses the intended behavior, try an observable action and a specific condition, then inspect the alternatives. Optional local embedding search is separate from this evaluation.

The offline quality scan found 4,403 mechanics without a worked plan and 56 that rely on general game observations for all their examples. All 7,062 mechanics have an implementation idea, a graph link and a test. Only the 2,659 records with worked plans count toward plan coverage. The [evidence totals](evidence.md) use the glossary alone to avoid counting the same observation again through the mechanics graph.
