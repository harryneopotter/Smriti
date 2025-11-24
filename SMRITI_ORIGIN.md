# Smriti — Origin Story (v2.0)

## Prelude — Context is a commodity
I hate repeating myself. The AI says "I can help." Then asks me to reintroduce the project like I’m on a weekly blind date with a chatbot.

Open new tab. Paste `tree /f`. Paste file lists. Paste `requirements.txt`. Ten minutes later: “I don’t see `config.py`.” Cool. I have a twitch now — a repeat-paste twitch — and I’m not proud of it.

So I automated it. Of course I automated it.

## The first script — `smriti_analyze.py`
Minimal viable fix:
- Walk repo (skip `node_modules`, `venv`, `.git`).
- Emit `.smriti/context.md`.
- Include: file list, top-level imports, package.json, Dockerfiles, and the few lines that actually explain what matters.

Run it. Feed the output to the model. AI: “Ah, a Django/React monorepo with docker compose.” Me: breathing restored.

## Auto-init — because every tool wants its own religion
Tools want context in their own format:
- Copilot: `.github/context.md` or `devcontainer.json` snippets
- Cursor: `.cursor/…`
- Windsurf, Cline, whatever — each wants its own ritual.

So `--auto-init` was born. The script:
- Detects installed tools.
- Drops the right flavor of context into the right spot.
- Updates `entrypoint.sh` or a `docker` compose override when detected (if you let it).

Result: I stop being a context mule. The tools stop asking the same question.

## Efficiency by default — hashes, diffs, metrics
Dave complains about re-scanning everything every save (Dave is always right).

So I:
- Add `.smriti/context.hash` (SHA256 per file).
- Keep `.smriti/diff.json` for `+added` / `-removed` / `~modified`.
- Add `--force` when I want to nukes-and-rebuild.
- Expose `--metrics` to log runs to `.smriti/metrics.jsonl`:
  - timestamp, scanned lines, elapsed ms, touched integrations.

Now it’s cheap to run in CI. The pipeline gets a diff, not 40k lines of noise.

## Semantic layer — ASTs > file lists
Line counts are noise. Intent is signal.

Phase 2:
- Parse ASTs (`ast` for Python, `ts-morph`/TypeScript exports for TS).
- Extract: module exports, top-level functions/classes, docstrings, and TODOs.
- Produce `context.semantic.md`: high-level API surface + a short sentence per module describing intent.

Feed that to the model and it stops hallucinating nonexistent functions. It answers like it read the code, not skimmed the README.

## Integration notes (because you will ask)
- Persisted artifacts: `.smriti/context.md`, `.smriti/context.hash`, `.smriti/diff.json`, `.smriti/metrics.jsonl`.
- Hooks: pre-commit / CI job can call `smriti_analyze.py --ci` to generate just the diff artifact.
- Docker friendliness: mount `/mnt/data` in container and place `.smriti` in repo root or mounted volume; update `entrypoint.sh` to call `smriti_analyze.py --auto-init` on container startup if you want the container-aware context (useful for shared dev VMs).
- Team hygiene: add `.smriti` to `.gitignore` but push an optional `.smriti/context.schema.json` for standardized output shape.

## Epilogue — the one-line ROI
Smriti stops the “where is file X?” friction, turns noisy file dumps into actionable diffs and semantic summaries, and gives CI a compact artifact instead of a token bill. It started as a line counter, ended as a small telemetry + semantic layer that actually lets models be useful.

P.S. Yes, I used Smriti to write Smriti’s doc. I am a hypocrite and an efficient one.
