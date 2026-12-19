# Use the offline field guide

Keep the extracted repository together and open [index.html](../index.html) locally. You can disconnect from the internet. Following a source link opens the original public page online.

1. Search a moment, game or mechanic. Try *Land heavily without losing speed*. Press `/` to focus search or Enter to open the first result. Switch sections to keep the same query. On narrow screens choose a row and use **Back to results**.
2. **Reviewed mechanics** give a rule, tradeoff and tests. **Glossary** entries explain the term, suggest a change and test, and link to a related concept. **Games** collects observations and links to the mechanics each game illustrates. Following a game to a glossary entry with many examples keeps that game’s citation in view and in your saved brief. On a mechanic page, **Also related** shows comparisons and **Referenced by** lets you follow incoming links. Search uses shared words and can miss synonyms. Check the definition.
3. Choose **Add to brief**. A glossary term brings its own game examples and citations. Add a **Games** entry separately to include that page's observation. Add other mechanics, then open **Brief** to set the player goal and exceptions. For landing recovery, confirm the landing behavior after editing the wording. Compare the preview with your constraints before copying or downloading.
4. Follow **Open Land in Motion Lab** to adjust the matching controls. The link opens a tuning tab and leaves both profiles unchanged. For visual weight, set both braking rates to zero and vary Knee bend. The lab's **Build brief** exports the measured profile separately. Send the relevant settings along with your guide brief.

For technical requests, try **God rays**, **visible flashlight beam** or **low-pass filter**. In entries with notes, follow **Compare** to see what changes between options. Only the terms you add are selected. The brief includes each selected note and its engine reference. The notes work offline. Opening external references requires internet access.

When browser storage is available, the guide keeps your selections and draft in that tab's session. Browsers can restrict storage for local files. Download a copy before closing the tab. Ordinary searches do not enter the research queue. The browser cannot inspect the game folder. Use [compose](compose.md) for project-aware output.

## Compare approaches

Follow the [atlas](atlas.md) links to understand how two concepts interact. Use **Visual Labs** to [compare two settings](labs.md) with identical timing. **Reference finder** can [compare local frames](references.md) or search observations by title. For entries with many game examples, an exact title search keeps the selected game with the term in the brief when you search again. Remove and re-add a term to switch its example.

## Find game examples and gaps

Search for a game title and choose **Glossary**. Look for the title beneath a result, then open the term. Each **Game examples** entry identifies the game, the kind of evidence (behavior, implementation or production), the observation and the date it was checked. The source link names the section or other location to inspect. **Try this** and **How to check** are suggestions for your project. A game can appear here even if it has no separate **Games** page.

When a glossary term also has a mechanic, choose **Worked plan** or **Gameplay details** to open it. For example, **Behavior tree** has a glossary trial about cover and a gameplay plan about priority. Adding the mechanic to a brief includes both options, the worked steps, interruption rules and checks. Treat the proposed numbers as playtest values.

The coverage bar counts each glossary term with at least one verified example once. It also shows how many terms still need examples, how many examples there are and how many normalized game labels they cover, including editions and mods. These totals reflect the whole glossary in the loaded catalog. Candidate names, engine references and reviewed mechanics don't count toward coverage.

Choose **With examples** or **Missing examples** to narrow the results. The number on the **Glossary** tab reflects the current search and filter. Clear the search to see all terms in that group. Choose **All glossary terms** to remove the filter.

## Maintain the guide

Run the browser tests with `node --test tests/guide.test.js` in a development checkout. They require `playwright-core` available to Node and `GUIDE_CHROME` set to the absolute path of a Chrome executable. Without that variable Node reports a skip. The tests open local files offline and use a temporary catalog to simulate different levels of coverage. The simulation tests run separately with `node --test tests/playground.test.js`.

In a source checkout run `python build_guide.py` after changing public data or vocabulary. Run `python build_guide.py --check` to verify the generated [catalog](../web/catalog.js). The builder packages the catalog, graph information, example values and glossary for local file access. It reads no project, model or private proposal folders. Keep the generated file with the change. When adding a new topic file, update the public file list in `install.py` too.
