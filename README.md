# Smriti

Smriti generates a lightweight project summary to bootstrap agent context. It scans a source tree, builds a Markdown overview with basic per-file statistics, and stores it under `.smriti/` for session reuse.

## Features
- Configurable root path (`--root`), include extensions, and excluded directories
- Per-file stats: lines, bytes; aggregated totals
- Change detection via content hash to avoid unnecessary rewrites
- Optional JSON output for programmatic consumption (`--json`)
- Feedback logging (`--feedback "..."`) appended to `.smriti/feedback.log`
- Kiro workflow integration with `smriticontext.kiro.yaml`

## Quick Start
```bash
python smriti_analyze.py --root src --json
```
If `src` does not exist, omit `--root` and it will scan the current directory.

## CLI Options
- `--root <path>`: directory to scan; default is `src` if present, else `.`
- `--include-ext <csv>`: file extensions to include; default `.ts,.tsx,.js,.jsx,.py`
- `--exclude-dir <name>`: directory names to exclude; repeatable; defaults include `node_modules`, `dist`, `build`, `.git`, `.venv`, `venv`, `__pycache__`
- `--json`: also write `.smriti/context.json`
- `--force`: write outputs even if no changes detected
- `--quiet`: suppress console output
- `--feedback <text>`: append user feedback to `.smriti/feedback.log`
- `--auto-init`: detect existing tool context files and set up Smriti bridges
- `--dry-run`: show planned changes without writing
- `--tools <csv>`: opt-in emitters (e.g., `claude,agents,cursor,windsurf,cline,copilot`)
- `--templates <dir>`: directory with optional templates (`cursor.mdc.tpl`, `windsurf.md.tpl`, `claude.md.tpl`, `agents.md.tpl`, `cursorrules.md.tpl`, `cline.md.tpl`, `copilot.md.tpl`) supporting placeholders `{{SMRITI_SUMMARY_PATH}}`, `{{TOTAL_FILES}}`, `{{TOTAL_LINES}}`, `{{GENERATED_AT}}`, `{{SMRITI_CONTEXT_MARKER}}`
- `--max-memory-updates <n>`: keep only the last `n` summary updates in `.smriti/memory.log`
- `--config <path>`: load defaults from `smriti.config.json`; CLI overrides config
- `--verbose`: print root, includes, excludes, and integrations performed
- `--diff`: write `.smriti/diff.json` with added/removed/modified lists and counts
- `--metrics`: append a metrics entry to `.smriti/metrics.jsonl`
- `--semantic`: include a semantic overview (Python docstrings, TS exports) in summary and JSON

## Outputs
- `.smriti/context.md`: latest Markdown summary
- `.smriti/context.json`: optional JSON summary
- `.smriti/context.hash`: content hash of the latest Markdown summary
- `.smriti/memory.log`: append-only history of summaries
- `.smriti/feedback.log`: optional user feedback entries

## Kiro Workflow
The provided workflow runs the analyzer and appends the summary to memory when missing:
```yaml
- name: Run parser & generate new summary
  tool: python
  command: |
    python smriti_analyze.py --root src --json
  if_output_contains: "🚨 No context found"
```

## Auto-Init Integrations
Run the analyzer with auto-init to detect existing agent context files and set up minimal Smriti bridges:

```bash
python smriti_analyze.py --auto-init --json
```

Behavior:
- If `.cursor/rules/` exists → create/update `.cursor/rules/smriti-context.mdc`
- If `.windsurf/rules/` exists → create/update `.windsurf/rules/smriti-context.md`
- If `claude.md` exists → append a "Smriti Context" section (idempotent)
- If `AGENTS.md` exists → append a "Smriti Context" section (idempotent)
- If `.cursorrules` exists (and no `.cursor/rules/`) → append a "Smriti Context" section (idempotent)
- If `.cline/config.json` exists → create/update `.cline/instructions.md`
- If none of the above exist → create `.github/copilot-instructions.md` (default for VS Code + Copilot)

Opt-in emitters via `--tools` will create the corresponding files even if not detected.

Console output includes a diff summary when a previous `.smriti/context.json` exists: `Diff: +added -removed ~modified`.

## Monitoring & Metrics
- Enable metrics logging with `--metrics` to append entries to `.smriti/metrics.jsonl`
- Each entry includes: timestamp, root, files, totals, elapsed, change flag, diff counts, integrations updated, and paths
- View diff details in `.smriti/diff.json` when `--diff` is set

## Roadmap
- Phase 1: Configuration, rich diff, verbose diagnostics, starter templates, docs.
- Phase 2: Semantic overview (`--semantic`) for Python docstrings and TS exports.
- Phase 3: VS Code extension MVP (commands, open outputs, settings, notifications).
- Phase 4: Ops & CI — add CI example that parses `.smriti/metrics.jsonl` and `.smriti/diff.json` to fail fast on performance spikes and unexpected change regressions.

## Configuration
Create `smriti.config.json` to set defaults (CLI overrides config):
```json
{
  "root": "src",
  "include_ext": ".ts,.tsx,.js,.jsx,.py",
  "exclude_dir": ["node_modules", "dist", "build", ".git", ".venv", "venv", "__pycache__"],
  "json": true,
  "auto_init": true,
  "templates": "templates",
  "diff": true,
  "metrics": true
}
```

Run with:
```bash
python smriti_analyze.py --config smriti.config.json
```

## Templates
Starter templates live in `templates/`. Example placeholders:
- `{{SMRITI_SUMMARY_PATH}}`, `{{TOTAL_FILES}}`, `{{TOTAL_LINES}}`, `{{GENERATED_AT}}`, `{{SMRITI_CONTEXT_MARKER}}`

Use via CLI:
```bash
python smriti_analyze.py --auto-init --templates ./templates
```

## Development
- Tests: `python -m unittest discover -s tests -p "test*.py" -v`
- Target Python: 3.9+

## License
MIT

## Origin

Smriti was born from repeated context-copy friction with chat AIs. A small Python tool (`smriti_analyze.py`) that scans the repo, generates a compact `context.md`, and auto-injects it into common tool locations solved the problem. For the full origin story, see `docs/SMRITI_ORIGIN.md`.
