# Forever Data Bridge — alpha 1.0.3-alpha.1

[Download the alpha ZIP and checksum](https://github.com/deathscytheh64/forever-data-bridge/releases/tag/v1.0.3-alpha.1). This repository is private; testers need repository access to download assets. Select `ForeverDataBridge-1.0.3-alpha.1.zip` under Assets.

Turn your WoW Forever character's saved addon data into a local companion you can ask about in Codex or ChatGPT. This package includes addon **1.0.3** and a Python command line companion. It requires Python **3.9 or newer**; it is not a standalone desktop app.

The flow is: **install addon → play and save → refresh export → ask questions**. No API key or game account link is required. The bridge does not upload anything automatically. See [CONNECT.md](CONNECT.md) for the two connection options.

## 1. Unzip and prepare

Extract the entire ZIP into a folder you can write to, such as Documents. Keep its folders together. Do not run tools inside the ZIP or put the companion inside the game AddOns folder.

Check Python in Terminal (macOS) with `python3 --version`, or PowerShell (Windows) with `py -3 --version`. If missing, install Python from [python.org](https://www.python.org/downloads/) and reopen your terminal. No pip packages are needed. If Windows has `python` instead of `py -3`, substitute that command throughout.

Open your terminal in the extracted `ForeverDataBridge-1.0.3-alpha.1` folder. Use `cd` followed by its quoted path; for example:

```bash
cd "$HOME/Documents/ForeverDataBridge-1.0.3-alpha.1"
```

Windows PowerShell example:

```powershell
cd "$HOME\Documents\ForeverDataBridge-1.0.3-alpha.1"
```

Find your actual game folder: the `_forever_` folder containing `Interface/AddOns` and `WTF`. The paths below are examples. Close the game before installing or updating the addon.

## 2. Configure and install

macOS example, for US Eastern scans:

```bash
python3 tools/companion.py setup --install "/Applications/World of Warcraft/_forever_" --region US --scan-timezone America/New_York
python3 tools/companion.py install --dry-run
python3 tools/companion.py install
python3 tools/companion.py status
```

Windows PowerShell example, for US Eastern scans:

```powershell
py -3 tools/companion.py setup --install "C:\Games\World of Warcraft\_forever_" --region US --scan-timezone UTC-05:00
py -3 tools/companion.py install --dry-run
py -3 tools/companion.py install
py -3 tools/companion.py status
```

**Use your own region and scan timezone.** Auctionator day windows use a January 1, 2020 baseline. IANA names such as `America/New_York` work when the system provides timezone data. Windows often does not, so this alpha also accepts an explicit baseline offset: `UTC-05:00` for US Eastern, `UTC-08:00` for US Pacific, `UTC+01:00` for Central Europe, or `UTC` for UTC. Use the offset in effect in your scan location on January 1, 2020, not today's daylight-saving offset. The offset is an assumption used to interpret saved prices, not an exact scan timestamp.

`setup` only saves local `config.json`. `install` replaces only `Interface/AddOns/ForeverDataBridge`, backing up a prior copy in this package's `data/backups/` and printing the backup path. It preserves SavedVariables and other addons. Keep that backup for rollback. If installation fails due to permissions, check access to the selected game folder.

## 3. Capture your character

1. Start the game and enable **Forever Data Bridge** in the addon list.
2. Log into the character you want to use.
3. Open each of that character's own profession windows to capture recipes.
4. Open the personal bank if you want bank inventory included.
5. Run `/fdb scan`, then `/fdb status`.
6. Run `/reload` or log out normally so the game writes its saved data.

Repeat for other characters. The bridge observes information; it does not buy, craft, move, fight or complete quests.

Auctionator is optional for saved market asking prices. RecipeRadar and ForeverRecipes are optional for broader recipe references. Install Forever-compatible versions separately if desired; they are not bundled. Without those sources, character observations still work, while market and reference reports may be unavailable.

## 4. Refresh and connect

macOS:

```bash
python3 tools/companion.py refresh
python3 tools/analyze.py characters
```

Windows:

```powershell
py -3 tools/companion.py refresh
py -3 tools/analyze.py characters
```

Success means `data/latest.json` exists and the character list contains your character. Then follow [CONNECT.md](CONNECT.md). Refresh again after each `/reload` or logout when you want updated answers. Nothing refreshes in the background.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Game folder missing `Interface/AddOns` | Run setup again pointing at the actual `_forever_` folder, not its parent or the AddOns folder. |
| Addon absent from list | Check `Interface/AddOns/ForeverDataBridge/ForeverDataBridge.toc` exists, without an extra nested folder; restart the client. |
| Zero characters | Enable the addon, log in, `/fdb scan`, `/reload`, then refresh. Confirm you configured the client you actually play. |
| Missing bank or recipes | Open your personal bank or own profession window, save and refresh again. Closed windows retain earlier observations. |
| Missing prices | Perform your usual Auctionator scan, `/reload`, refresh; verify its database version is supported. |
| Timezone unavailable | Run setup again with your explicit January 1, 2020 UTC offset. Do not choose UTC merely to suppress an error. |
| Old answers | Check per-dataset times. A new export does not make an old bank or price scan current. Upload the new file again if using ChatGPT. |

## Update, rollback and remove

Extract each new alpha into a new folder. Configure it, close the game, then install; the installer saves the old addon under the new companion's `data/backups/`. Keep the old companion folder if you want its exports or manual references. Refresh creates new exports from the game's persisted data.

To roll back, close the game and replace only the installed `ForeverDataBridge` folder with the backed-up `ForeverDataBridge` folder reported by the installer. To uninstall, close the game and remove only `Interface/AddOns/ForeverDataBridge`. This leaves game SavedVariables intact. Delete your companion folder separately if you no longer want its local exports/configuration/backups.

See [ALPHA_NOTES.md](ALPHA_NOTES.md) for compatibility, privacy and testing limits.

## Development from this repository

The repository contains reusable source, tests and release documentation. Personal data and configuration are excluded. From the repository root:

```bash
python3 -m unittest discover -s tests -v
python3 tools/package_alpha.py
```

On Windows substitute `py -3` for `python3`. The build writes the ZIP and checksum into ignored `dist/`; it uses an explicit allowlist. Edit packaged instructions in `release/` (mapped to the ZIP root). The GitHub README includes this repository-specific download/build section.
