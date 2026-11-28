# Forever Data Bridge companion instructions

Read README.md and CONNECT.md. This is a local alpha companion for WoW Forever, not Retail or Classic. Do not assume the user's character, faction, region or realm. Use their configured region as context, not observed game data.

For character questions, inspect data/latest.json or run tools/analyze.py with the appropriate Python interpreter. The combined export defines current membership; old per-character files may remain. Read schema_version, source, warnings, limitations, completeness and dataset_status. Extraction time is not observation time. Check each bank, inventory, profession and market dataset independently. RecipeRadar timestamps are unknown; file modification time is not scan time.

Select exact full character names or character_id. Do not merge short names, surnames, blank realms, accounts or market scopes. Forever surnames are not realms. Keep other characters' inventory separate. Missing bank/inventory is unknown, not empty.

Money is integer copper: 100 copper per silver and 10,000 copper per gold. Use the included profit engine for calculations when execution is available. Disclose commission assumptions, opportunity costs, missing prices, price age, yield assumptions and excluded deposits. Asking prices do not establish sales volume or quantity purchasable at the minimum price. Static recipes exclude live talent bonuses. Commerce eligibility and active orders are not confirmed; manual references are not observed orders.

To refresh: the user enables the addon, logs into the character, opens their own profession/personal bank windows as needed, runs /fdb scan and /fdb status, then /reload or normal logout. Run tools/companion.py refresh in this folder afterward. Use configured paths and this folder's data output. Read data only; never edit SavedVariables, third-party addons, credentials, login settings, tokens, chat history or unrelated player information. Never automate gameplay or inspect game memory.

An explicit install/update request may use tools/companion.py install (and dry-run first), which backs up and replaces only ForeverDataBridge. Ordinary character questions do not authorize addon installation or code changes. Do not upload exports or send messages unless requested. Exports, backups and config are private and excluded from distribution.

For uploaded snapshots, work with the attached file only; no live local access is implied. Explain missing data and exact refresh steps. Prefer concise answers with source and freshness caveats relevant to the question.
