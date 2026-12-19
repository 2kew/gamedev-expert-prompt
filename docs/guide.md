# Use the offline field guide

Keep the extracted repository together and open [index.html](../index.html) locally. You can disconnect from the internet. Following a source link opens the original public page online.

1. Search a moment, game or mechanic. Try *Land heavily without losing speed*. Press `/` to focus search or Enter to open the first result. Switch sections to keep the same query. On narrow screens choose a row and use **Back to results**.
2. **Reviewed mechanics** give a rule, tradeoff and tests. **Glossary** entries explain the term, suggest a change and test, and link to a related concept. **Games** collects observations and links to the mechanics each game illustrates. Search uses shared words and can miss synonyms. Check the definition.
3. Choose **Add to brief**. Include a game separately if you want its observation in the brief. Add other mechanics, then open **Brief** to set the player goal and exceptions. For landing recovery, confirm the landing behavior after editing the wording. Compare the preview with your constraints before copying or downloading.
4. Follow **Open Land in Motion Lab** to adjust the matching controls. The link opens a tuning tab and leaves both profiles unchanged. For visual weight, set both braking rates to zero and vary Knee bend. The lab's **Build brief** exports the measured profile separately. Send the relevant settings along with your guide brief.

For technical requests, try **God rays**, **visible flashlight beam** or **low-pass filter**. In entries with notes, follow **Compare** to see what changes between options. Only the terms you add are selected. The brief includes each selected note and its engine reference. The notes work offline. Opening external references requires internet access.

When browser storage is available, the guide keeps your selections and draft in that tab's session. Browsers can restrict storage for local files. Download a copy before closing the tab. Ordinary searches do not enter the research queue. The browser cannot inspect the game folder. Use [compose](compose.md) for project-aware output.

## Maintain the guide

Run the browser test with `node --test tests/guide.test.js` in a development checkout. It requires `playwright-core` available to Node and `GUIDE_CHROME` set to the absolute path of a Chrome executable. Without that variable Node reports a skip. The test opens local files offline. The simulation tests run separately with `node --test tests/playground.test.js`.

In a source checkout run `python build_guide.py` after changing public data or vocabulary. Run `python build_guide.py --check` to verify the generated [catalog](../web/catalog.js). The builder packages the catalog, graph information, example values and glossary for local file access. It reads no project, model or private proposal folders. Keep the generated file with the change. When adding a new topic file, update the public file list in `install.py` too.
