# Connect your character data to Codex or ChatGPT

Complete the README install/capture/refresh steps first. This alpha connects through local files or explicit file uploads. There is no OAuth link, API key, MCP server, background sync or game login integration.

## Option A — Codex with a local folder

1. Sign into the desktop app with your own account and open the extracted `ForeverDataBridge-1.0.3-alpha.1` folder as a local project/folder.
2. Start a Codex chat in that folder. Keep the supplied `AGENTS.md` at its root; it explains data sources, freshness and game boundaries.
3. Send this starter prompt:

> Read README.md and AGENTS.md. Use data/latest.json as my character source. List the observed characters, their source and per-dataset freshness. Ask me which character to use if selection is ambiguous. Keep this chat focused on companion reports; preserve the code and never modify my game saves or automate gameplay.

4. Confirm the returned character names match yours. Select one by full name or exported character ID, then ask your question.

Example: “Using my selected character, what materials am I missing for my known Alchemy recipes? Separate bags from bank and show missing or stale inputs.”

After saving new game data, run `python3 tools/companion.py refresh` (Windows: `py -3 tools/companion.py refresh`), or ask Codex to run that exact command in this local project. A cloud-only chat cannot read your computer's game folder. If the local app cannot access the folder, use Option B.

Opening local folders and project instructions are documented in the [official desktop guide](https://learn.chatgpt.com/docs/app) and [AGENTS.md guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md). Labels and availability can vary by app version/account; this package does not install or configure the OpenAI app.

## Option B — ChatGPT file upload

1. Refresh locally, then open a ChatGPT conversation with file uploads available.
2. Attach `data/latest.json` and this package's `AGENTS.md` using the attachment control. The export may contain multiple characters, inventory, money, quests, recipes and markets; review it before sharing. An uploaded copy is sent to the service under your account's settings.
3. Paste this prompt:

> Use the attached AGENTS.md as guidance and latest.json as a saved snapshot. First list the observed characters and report warnings and per-dataset observation times. Use only the character I select. All money is copper. Unknown data stays unknown. Treat market values as asking prices, not proven sales. Explain which in-game refresh is needed for missing data.

4. Confirm the names and timestamps. Ask questions about the snapshot. After your next refresh, attach the new file and explicitly ask ChatGPT to use the new snapshot.

Uploads are snapshots and do not stay linked to your disk. ChatGPT's [file upload documentation](https://help.openai.com/en/articles/8555545-uploading-files-and-audio-to-chatgpt) lists JSON/text support and account-dependent limits.

If the combined file is too large or you want to share less, generate a selected-character report. First run `tools/analyze.py characters` with your Python command to find the exact full name or ID, then replace `YOUR CHARACTER` below.

macOS:

```bash
python3 tools/analyze.py professions --character "YOUR CHARACTER" --json > data/professions.txt
python3 tools/analyze.py inventory --character "YOUR CHARACTER" --json > data/inventory.txt
python3 tools/analyze.py profits --character "YOUR CHARACTER" --profession alchemy --json > data/profits.txt
```

Windows PowerShell:

```powershell
py -3 tools/analyze.py professions --character "YOUR CHARACTER" --json | Out-File -Encoding utf8 data/professions.txt
py -3 tools/analyze.py inventory --character "YOUR CHARACTER" --json | Out-File -Encoding utf8 data/inventory.txt
py -3 tools/analyze.py profits --character "YOUR CHARACTER" --profession alchemy --json | Out-File -Encoding utf8 data/profits.txt
```

Upload only the report relevant to your question and describe it as a report, not the combined export. Verify the command succeeded and the report contains data before uploading. Profits require saved market prices; they are conditional estimates and may be unavailable. A report includes freshness and limitations but less context than the combined export. You can also paste a short report directly.

## What “connected” means

The assistant should be able to name your selected character, cite the snapshot or report it read, and distinguish bank, profession and price observation times. It cannot see unsaved game changes. Missing information requires you to open the relevant game window and save, then refresh the local export (and upload again when using Option B).

Only share exports you intend to disclose. Keep `config.json`, backups and raw `WTF` folders local. Neither connection option requires game credentials or an OpenAI API key.
