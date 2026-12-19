# Reading store feature examples

A **Steam snapshot** locator records what a game's listing advertised. Use it to find games whose developers list particular controls, multiplayer modes or accessibility options. A developer can change a listing. A listed feature does not establish its quality, technical implementation, availability on every platform or presence in every mode. For example, cross-platform multiplayer alone does not identify which systems can connect. Cloud synchronization may cover settings, saves or both.

These observations draw from one [Fronkon Games Steam Games Dataset snapshot](https://huggingface.co/datasets/FronkonGames/steam-games-dataset/tree/6acd6844251afcc943146b3c8d482c9e571062fd), attributed to Fronkon Games and marked MIT on its [dataset card](https://huggingface.co/datasets/FronkonGames/steam-games-dataset/blob/6acd6844251afcc943146b3c8d482c9e571062fd/README.md). The links in individual entries open the Steam page for the named AppID. Use the locator and pinned CSV to check the original feature if the page has changed. Valve describes the [accessibility options](https://partner.steamgames.com/doc/accessibility_features) publishers can select. Counts of different store pages measure titles, not independent research sources.

## Reproduce the selection

Download [games.csv](https://huggingface.co/datasets/FronkonGames/steam-games-dataset/resolve/6acd6844251afcc943146b3c8d482c9e571062fd/games.csv) to a private directory. It is about 535 MB and the extractor reads the file into memory. Run this offline command in the translator folder, substituting the path to that file.

```sh
python research/storefront.py /path/to/games.csv
```

The [extractor](../research/storefront.py) checks the exact file before parsing it. Its SHA-256 is `b1e863f73ed8ee8380811b785128f27ce19e139ac7583da8d014800e36546d44`. It emits UTF-8 rows with the term, game, page, locator, evidence kind and observation. It never writes to the catalog. The published records add the date of review.

Only exact values from the Categories field qualify. Achievement examples also require a positive count. The extractor ignores user tags and promotional prose. It selects titles with a release date, description, single-player or multiplayer classification and at least 50 positive reviews. To limit noise, it filters names, omits entries with content descriptors and prefers higher review counts within a category. Its name filter favors Latin-script titles. The sample is capped at three features per title and 260 titles per feature, choosing smaller categories first. These counts cannot estimate how frequently a feature occurs across games.

The expected 5,723 rows cover 27 features and 2,997 AppIDs. The SHA-256 of the UTF-8 output with LF endings is `783db25701adaa1ab0360caff1930deebcdb7134834151e82e58cdb0f9123a3f`. A separate review checked each row against the snapshot.

The three-feature cap applies to the extraction. Two additional examples use the descriptions of [Death Road to Canada](https://store.steampowered.com/app/252610/Death_Road_to_Canada/) and [Guacamelee! Super Turbo Championship Edition](https://store.steampowered.com/app/275390/). Both descriptions specify same-screen cooperation. A shared or split screen category alone cannot establish a shared camera.

## December supplement

Run the same command with `--supplement` to reproduce the additional 83,880 observations across 25 features and 36,539 AppIDs. The UTF-8 JSON with LF endings has SHA-256 `6dfa78e11b299df1d21249be579614c2c8d1b90af3536d1742eade3f8ea8231c`. The date in the file records the original review on 2026-12-18. Replaying the extraction leaves this date unchanged.

The broader selection requires ten positive reviews and allows six categories per title, with no category cap. It additionally screens for benchmark and preview names. These rules cannot guarantee the release status of every listing. The `--expanded` flag prints the full broader selection in TSV format. The supplement removes pairs of feature and normalized game title already present in the five earlier evidence files identified by the extractor. The category method supports only advertised features. Separate gameplay descriptions have their own passage locators.
