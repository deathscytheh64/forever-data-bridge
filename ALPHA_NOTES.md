# Alpha 1.0.3-alpha.1 — November 27, 2026

This is a ZIP distribution with a Python command line setup/install/refresh/status workflow and Codex/ChatGPT connection instructions. Addon version remains **1.0.3**; schema remains **1.0**. No third-party addons, recipe databases, personal snapshots, configuration or backups are included.

## Compatibility and limits

- Python 3.9+; standard library only. macOS and Windows command instructions are included. Native Windows execution is not yet verified; a Windows tester should run the first-install and refresh checklist below.
- Addon targets WoW Forever interface 16001. Original live validation used client 1.60.1.71139, Auctionator 354/database v8, RecipeRadar 1.6.0 and ForeverRecipes 2.4.0. Different client/addon versions need testing.
- Prior live addon validation covered professions, carried inventory, personal bank retention, equipment, talents, quests, money/Favor, reputation and two-character isolation. This alpha changes packaging/setup and timezone input support; it does not change the Lua collector.
- Prices use approximate day windows; fixed-offset inputs represent the January 1, 2020 baseline. Inventory and recipes require opening the relevant windows. Freshness is per dataset.
- Health/current mana, complete Commerce purchase eligibility, direct Commerce orders, talent-adjusted economics and automated upgrade recommendations remain unsupported or incomplete.
- This is an unsigned command line alpha, not a signed native installer. Python must already be installed. The bundled mock Lua test requires a Lua runtime; standalone Lua execution has not been verified in this development environment.

## Verification record

Development checks on November 27, 2026: 55 Python tests passed, including temporary-install setup/backup/refresh/report flows, configuration errors, timezone fallback and package privacy/reproducibility checks. The extracted distribution passed its 50 bundled Python tests; file hashes and relative documentation links were verified. Python compilation and indentation checks passed. A read-only refresh against existing persisted game data also passed with no extraction warnings, writing exclusively into a temporary companion folder. No production promotion or live addon installation was performed for this alpha. Native Windows, standalone Lua and a new user's end-to-end assistant session still need tester verification.

## Privacy and distribution

The extractor reads allowlisted persisted addon data and installed recipe references. It does not evaluate Lua, read game credentials or contact network services. Outputs can contain character names, inventory, money, quests and other game observations. Account folders are replaced with local ordinal scopes, not persistent anonymized identities. You choose what to send to an assistant.

Distribute the provided ZIP and checksum, never zip your working companion folder after use. MANIFEST.json records each packaged file's SHA-256 hash. The adjacent .zip.sha256 file checks archive integrity; it is not a digital signature or publisher identity proof.

## Tester checklist

1. Extract into a new writable folder; confirm there is no config.json or personal latest.json.
2. Configure your own game path/region/timezone, dry-run, then install with the game closed.
3. Check addon visibility, capture a character, save, refresh and list characters.
4. Open professions and bank, save and refresh; confirm separate observation times and inventory scopes.
5. Capture a second character if available and confirm selection/isolation.
6. Open the folder in Codex or upload an export in ChatGPT; confirm the assistant names the right character and cites source/freshness.
7. Reinstall once; confirm a backup is printed and other addons/SavedVariables are preserved. Keep the backup to test rollback.

For feedback, provide package version, OS, Python version, game/addon versions, the command or step, expected/actual behavior and a redacted error. Do not send raw account folders or your full data archive unless you deliberately choose to share them.
