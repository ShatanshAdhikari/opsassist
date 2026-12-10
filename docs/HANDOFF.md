# Handoff

Written 2026-11-04, updated 2026-11-05, 2026-11-17, 2026-11-18, 2026-11-19 and 2026-12-09 (end of session). Start here when resuming. This is a
snapshot, so check it against `git status`, `git log` and `gh pr list` before relying on it. The full
requirements are in `CLAUDE.md`, and verified results are in `docs/PROGRESS.md`.

## Resume here

**2026-12-09 (end of session).** Everything below went into one PR, merged at the owner's
request (see Git). Details and benchmark tables in `docs/PROGRESS.md`.
- Calendar works on real data: owner enabled the scope, connected, approved `events_list` (twice:
  its description changed). Gmail reconnected 2026-12-09, so expect re-auth from about 2026-12-16.
- New: `PLANNER_MODEL`, `PLANNER_OLLAMA_NUM_GPU`, `OLLAMA_KEEP_ALIVE`; pending tool description
  shown on Integrations.
- **App runs split models: `PLANNER_MODEL=qwen2.5:3b` chooses tools, `LLM_MODEL=llama3.2:3b`
  answers, keep-alive 30m.** Only pair correct on both Calendar (15–16 s) and Gmail (about 20 s).
  The two swap on the 6 GB GPU; smaller contexts did not help. To undo: remove `PLANNER_MODEL`,
  restart the API only (`--no-sync`). `.env` backup: `%LOCALAPPDATA%\opsassist\env-backup-2026-12-09`
  (holds the old llama3.2-only setup).
- **Gmail fixed for reply questions:** search output grouped into awaiting / unclear / other (others
  brief), and query repair drops `has:reply`, "awaits reply" and similar. No re-approval needed.
  Still open: "Walmart Reviews" counted as awaiting a reply (automated-sender check misses it).
- Benchmark test events created in the owner's Calendar through their Chrome were all deleted (in
  Google's trash for 30 days). Google offered a New York time zone; declined.
- Benchmark scripts are in the session scratchpad only, not the repo.

**Open items for the next session.**
1. **ADR-0015** (Calendar) still awaits the owner's accept or reject.
2. **Automated-sender misses:** "Walmart Reviews" (2026-12-09) and OpePay "You earned 4 points"
   (2026-11-18) were counted as awaiting a reply. `gmail_signals.py` needs their headers; ask the owner.
3. **Gmail sign-in lasts 7 days** (Testing mode), reconnected 2026-12-09. Expect
   `reauthorization_required` from about 2026-12-16. Calendar is a separate sign-in with the same limit.
4. **PR #6 in the browser:** switching tabs mid-answer still not reported by the owner.
5. Then the next work below: scheduled tracking.

**Model setup:** see the bullet above. Older option, llama3 on CPU for everything: `LLM_MODEL=llama3`,
`OLLAMA_NUM_GPU=0`, no `PLANNER_MODEL`; about 3 minutes per mail answer.

### This session's events (2026-11-18)

- **ADRs 0001 to 0014 accepted** by the owner, ADR-0012 included, with its limit.
- **Small models.** Pulled `qwen2.5:3b` and `llama3.2:3b` (free, about 2 GB each). Planner eval:
  both 12 of 12 valid JSON, 7 to 9 of 12 exact tools, about 1 s per plan on GPU. The GPU loaded every
  layer and nothing garbled, so llama3's garbling is likely from partial offload.
- **Five real mail attempts.** qwen wrote `newer_than:1w`, which Gmail does not accept, so it matched
  nothing. After a fix, the tool was refused until the owner re-approved it, because the description
  changed. Then qwen found the mail but answered only "Inference: [S1]". llama3.2:3b wrote the
  invented operator `awaits:reply`. After a second fix it answered in 14.8 s.
- **PR #5 merged** (`8ed862e`): `gmail_query` rewrites weeks as days and drops undocumented
  operators, and the result shows the query Gmail ran. Docs: ADRs, eval, mail attempts.
- **PR #6 merged** (`750fa5c`). The Assistant stays mounted while hidden, so switching tabs keeps a
  question in progress; the server always finished them. Unanswered questions show "still being
  answered" and are checked until answered or 20 minutes pass. Answers no longer land in another
  conversation. A suggestion click focuses the box, so Enter sends. The compact search states reply
  counts, and a not-found answer with a citation counts as not found. CI passed on both PRs.
- The owner approved merging #5 and #6 explicitly. Ask again before merging the next PR.

## Where things stand

OpsAssist is an auditable AI operations platform. A person can upload documents and get cited,
permission-filtered answers in the UI. The assistant can also use approved read-only GitHub and Gmail
tools and cite their live results, and a person can connect their own Gmail and GitHub from the
Integrations screen. All of this is on `main`.

| Piece | State | Proven against |
| --- | --- | --- |
| Foundation and document Q&A (Phases 0 to 2) | On `main` | Real Postgres, Ollama, browser test |
| Tool layer and MCP client | On `main` (PR #1) | Mock MCP server, real protocol |
| Encrypted credentials, read-only GitHub | On `main` (PR #2) | Real GitHub, public repo |
| Planner, conversation context | On `main` (PR #3) | Real GitHub, llama3 on CPU, browser test |
| Read-only Gmail, Integrations screen | On `main` (PR #3) | Real mail answered 2026-11-17 |
| GitHub connection screen | On `main` (PR #3) | Real PR question answered 2026-11-17 |
| Compact Gmail search, sender kinds | On `main` (PR #4) | Real mail 2026-11-18. One likely automated sender still marked awaiting a reply |
| Gmail query repair for small models | On `main` (PR #5) | Real mail, llama3.2:3b, 2026-11-18 |
| Assistant keeps questions across tabs, Enter after suggestions, reply counts | On `main` (PR #6) | Unit and component tests. Not yet tried in the browser |
| Read-only Google Calendar | Uncommitted, 2026-11-19 | Fake Google only |
| Scheduled tracking, approvals | Not started | |

### Git

- Repo: <https://github.com/ShatanshAdhikari/opsassist>. **Public**, by the owner's choice.
- PRs #1 to #7 were merged into `main` at the owner's request, all as merge commits. No PR is open.
- All merged branches were deleted on 2026-11-18, locally and on GitHub. Only `main` remains.
- Each merge needs the owner's approval for that PR. Approval for one never covers the next.
- **Attribution rule from the owner: no AI assistant named in commits, branches or PRs,** including
  co-author trailers and footers, whatever a tool's default suggests.
- **History cleanup is done** (2026-11-05, run by the owner). Remote `main` is `0663432`, and no
  remote branch mentions an assistant. Do not run `push_rewrite.sh` again: its leases would refuse,
  and nothing is left to rewrite.
  Backup bundle: `%LOCALAPPDATA%\opsassist\history-backup-2026-11-04.bundle`. Old commits stay
  reachable through `refs/pull/*` on GitHub, and removing those needs GitHub Support. `CLAUDE.md` and
  a few docs still contain the word. The owner has not asked for those to change.

### Verification

Current results and what was not verified are in `docs/PROGRESS.md`. The live GitHub test has run
and passes. Set `GITHUB_TEST_APP_ID`, `_INSTALLATION_ID`, `_PRIVATE_KEY_FILE` and `_REPO` to rerun it.

## Decisions waiting on the owner

1. **GitHub App.** Created and connected in the dev app: app ID 5613304, installation 178596510, key at
   `key.pem` in the repo root. It is installed on all the owner's repositories, though tokens are
   limited to the connection's list (`ShatanshAdhikari/opsassist`). The owner has said the key's
   handling is fine, so do not raise it again.
2. **ADR-0012.** Accepted 2026-11-18, with its limit: add per-person checks before repos need
   different audiences.
3. **Google account.** Decided: personal Gmail, OAuth app in Testing mode, local model. Refresh tokens
   expire after 7 days, accepted, so the owner reconnects weekly. The client is created and Gmail is
   connected. `tests/integration/test_gmail_live.py` is optional.
4. ADRs 0001 to 0014: accepted 2026-11-18. ADR-0013's limit stands: one tool result cannot feed
   another call, to keep injected content away from tools.
5. **Model.** **Free only, decided 2026-11-05.** Since 2026-11-18 the app runs `llama3.2:3b` on the
   GPU, at about 15 s per mail answer. It plans well enough with the query repair, but writes sloppy
   answers. llama3 on CPU writes better ones in about 3 minutes. Not decided: whether to split
   planning and answering between the two.

Open product decisions are also listed in `docs/IMPLEMENTATION_PLAN.md`.

## Next work, in the agreed order

1. Done: live GitHub test run, and the one wrong test fixed.
2. Done, in PR #3: planner and conversation context.
3. Done 2026-11-17 and 2026-11-18: Gmail and GitHub each proven with a real question, on llama3 and
   then llama3.2:3b. Still open: the sender check for "You earned 4 points" (see "Resume here").
4. Written 2026-11-19, uncommitted: compact rendering for `gmail.thread_get`.
5. Written 2026-11-19, uncommitted: Calendar, read-only (ADR-0015).
6. Scheduled tracking: re-discovery, sync, rules such as "unanswered for 3 days", digest.
7. Phase 4 approvals. **Re-evaluate Temporal first** (ADR-0003). Write tools stay refused by
   `not_callable_reason` in `tools/registry.py` until then.

Screens are also missing: general tool review (MCP servers), members, audit, grants.

Follow-up from the PR #4 review, `gmail.thread_get` compact rendering: written 2026-11-19 (see
`docs/PROGRESS.md`). Open question from it: compact search drops thread IDs, so the planner can call
`thread_get` only with an ID the person gives.

## Running it

From PowerShell. `uv` is not on PATH, so use `python -m uv`. Set the environment variable in each new
window, or `uv` builds a virtualenv inside OneDrive.

```powershell
docker compose up -d --wait db     # from the repo root: Postgres on localhost:5433
cd backend
$env:UV_PROJECT_ENVIRONMENT="$env:LOCALAPPDATA\opsassist\venv"
python -m uv sync --extra anthropic
python -m uv run alembic upgrade head
python -m uv run uvicorn opsassist.asgi:app --port 8000 --no-access-log
python -m uv run opsassist worker   # second window
```

```powershell
cd web; npm run dev                 # third window: http://localhost:5173
```

**From the assistant's shell, use `scripts\start-opsassist.ps1` instead** (after `db` and Ollama are
up). Processes started with `Start-Process` from the assistant's shell are ended with it: on
2026-11-17 the API died mid answer and the owner saw a 500. The script starts the API, worker and web
outside that process tree, logging to `%LOCALAPPDATA%\opsassist`. It refuses to run while the API, web
or a worker is already up.

**Restarting only the API while the worker runs:** use `python -m uv run --no-sync uvicorn ...`.
Without `--no-sync`, `uv` tries to update the venv after a code change, fails because the running
worker locks `opsassist.exe` (`os error 32`), and the API never starts. The package is an editable
install, so source changes still load. Restarting the API overwrites `api.log`, so copy it first.

### Testing

```powershell
cd backend
$env:UV_PROJECT_ENVIRONMENT="$env:LOCALAPPDATA\opsassist\venv-dev"
python -m uv run ruff check . ; python -m uv run ruff format --check . ; python -m uv run mypy
python -m uv run pytest -q      # 308 tests took 15 minutes on Windows; run it in the background
```

Linux is far faster and matches production: mount `backend` read-only into `python:3.13-slim` on the
`opsassist_default` network, with `TEST_DATABASE_URL` and `TEST_MIGRATION_DATABASE_URL` pointing at
`db:5432`, as the application and owner roles. Tests use only the `opsassist_test` database.

## This machine

- **Two virtualenvs:** `%LOCALAPPDATA%\opsassist\venv` is the owner's running app, and `venv-dev` is
  for development. Windows locks a venv's executables while they run, so **do not sync `venv` or stop
  the owner's processes** without asking.
- **The app may be stopped.** Servers in VS Code terminals end when VS Code closes. Servers started by
  `scripts/start-opsassist.ps1` or `Win32_Process.Create` should not, but a reboot or sign-out ends
  them all, and neither Docker Desktop nor Ollama starts at sign-in. Check before asking questions.
- **Dev database is at `0005`** (applied 2026-12-09, owner `venv` synced with `tzdata`), with 1 user, 1 workspace, 0 documents, and Gmail and GitHub
  connections. The owner knows their password. None is recorded, and there is no reset flow.
- `.env` is complete: Ollama with `PLANNER_MODEL=qwen2.5:3b` and `LLM_MODEL=llama3.2:3b` on the GPU, the Google client and
  `CREDENTIAL_KEYS`/`k1`. Losing `CREDENTIAL_KEYS` makes the stored GitHub key and Gmail token unreadable.
- **Ollama is the Windows app** (`%LOCALAPPDATA%\Programs\Ollama`), not Docker, and it does not start
  at sign-in. Check it first whenever answers fail fast with "no plan could be made" or "semantic
  search was unavailable". Version 0.40.15, models `llama3`, `llama3.2:3b`, `qwen2.5:3b` and
  `nomic-embed-text`. Start it detached with `Invoke-CimMethod Win32_Process Create` on
  `ollama app.exe`.
- **After any backend change, restart the API.** uvicorn runs without `--reload`. The web dev server
  reloads by itself.
- **The owner has accepted the GitHub key sitting in the repo root as `key.pem`.** It is gitignored. Do
  not raise it again.
- **llama3 output garbled on this GPU (RTX 2060, 6 GB) under Ollama 0.30.4.** `OLLAMA_NUM_GPU=0` keeps
  it on CPU: clean. Measured 2026-11-17: about 3 minutes per answer, planning 80 seconds. Retested on 0.40.15
  (2026-11-16): CUDA still garbles, Vulkan misspells names. 3B models load fully on the GPU and
  were clean in every run on 2026-11-18, so partial offload is the likely cause. If an 8B model's
  output looks wrong on the GPU, suspect this before the prompt.
- `xuno-discovery-pg` is another project's container on port 5434. Leave it alone.
- Installed by this project: `uv` (pip --user), `nomic-embed-text`, `llama3.2:3b`, `qwen2.5:3b`, Playwright Chromium, Docker image
  `python:3.13-slim`. `web/node_modules` sits in OneDrive and should be excluded from sync.
- **`gh` has two accounts.** `ShatanshAdhikari` is active and owns the repo, with `workflow` scope
  added. `shatansh-stack` is the other. Check with `gh api user --jq .login` before creating anything.

## Traps already hit

- **Changing a tool's description or schema disables it** until an admin re-approves it on the
  Integrations screen (`tool_definition_changed`). By design. Warn the owner before such a change.
- Stopping the API: match `uvicorn` and `opsassist.asgi` separately. The command line has
  `uvicorn.exe" opsassist.asgi`, so one regex for both misses the real process, which keeps the port.
- `!` commands at the assistant's prompt run in **bash**, so `$env:` fails there. Long-running
  processes should go in their own window.
- `Start-Process` from the assistant's shell is not detached: the child is ended with the tool call's
  process tree. Use `scripts/start-opsassist.ps1` or `Invoke-CimMethod Win32_Process Create`.
- Time limits layer up. `planner_timeout_seconds`, `llm_timeout_seconds` and `assistant_max_seconds`
  all apply, and the whole-question one includes planning. On CPU the defaults (120, 180, 300) are
  too short for mail, so `.env` raises the last two.
- Raw tool JSON is costly for a small model. Five Gmail threads were 5,184 prompt tokens and llama3
  answered "not found". Give the model a compact `ToolOutput.model_text`, as Gmail search now does.
- llama3's context is 8,192 tokens, and Ollama caps `OLLAMA_NUM_CTX` (16,384) to it. Check
  `task.n_tokens` and `truncated` in `%LOCALAPPDATA%\Ollama\server.log` when evidence seems ignored.
- `git commit -F -` with a PowerShell here-string does not pipe it. Use `-m @'...'@`.
- Long bash heredocs with quotes broke once. Write a script file to the scratchpad instead.
- `Set-Location` in a PowerShell tool call persists to the next call.
- Windows hides Linux bugs. CI found a 500 on database outage because asyncio raises plain `OSError`
  there. Run the Linux suite before calling something done.
- jsonschema's default registry can fetch remote `$ref`s, an SSRF risk. Always pass `Registry()`.
- MCP SDK is **2.x**. FastMCP is now `MCPServer`, and 1.x examples do not apply. Read the installed
  source rather than trusting memory.
- Raising inside the SDK's `async with` comes back as an `ExceptionGroup`. Return values out, then
  raise, as `mcp_provider.py` does.
- Test parameters are evaluated at collection, so never compute times there.
- `Start-Process -Wait` on an installer also waits for programs it launches, such as Ollama, so it
  never returns. Check the result instead of waiting on it.
- jsdom has no `File.text()`. Read files with `FileReader`, as `GitHubConnections.tsx` does.
- Asking the same question again while one runs only queues it. Ollama answers one at a time, so each
  repeat adds about 3 minutes on CPU. The owner sent duplicates twice this session.

## Unresolved

- **The Google client secret was pasted into chat on 2026-11-05.** The owner was told they can
  reset it in Google Console. Not known whether they did.
- **Ollama truncates silently.** `OLLAMA_NUM_CTX` must hold the evidence limits, or prompts are refused.
  If a model claims evidence lacks something it plainly holds, check this first.

- **Intermittent 60-second database connect hang**, in the Linux container through
  `host.docker.internal` only: 2 of 5 runs, against 0 of 7 over the direct network. Likely Docker
  Desktop, not proven. Prefer the direct network.
- Python versions differ: image 3.13, CI and local 3.14. Both pass, but nothing pins them together.
- Anthropic adapter has never called the real API, and it will not: the owner has decided on free
  only.
- The full backend suite and the Linux run were not repeated locally on the GitHub screen commit.
  CI on PR #3 passed.
- Load, backup and restore are untested. RAG evals used a small synthetic corpus, also used while
  building, so they say little about real documents.
- Security gaps are listed in `docs/SECURITY_MODEL.md` sections 10 and 11.

## How the owner wants to work

- May be AFK and wants work to continue, without asking for bash permission. Ask only what truly
  blocks progress.
- Commit, push and open PRs only when asked. Confirm before anything outward-facing.
- **Free only.** Never propose paid services. Offer a free alternative when something hits a limit.
- Explain things plainly for someone new to the project. The owner asked for clearer screens for
  newcomers.
- Report what was actually verified, and name what was not. Say so when an earlier claim was wrong.
- Replies are terse. `CLAUDE.md` sets the engineering standard, and each feature's record goes in
  `docs/PROGRESS.md`.
