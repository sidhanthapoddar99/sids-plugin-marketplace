# Bootstrapping — a new repo from the template

Read this page to start a repo, or when a confirmed bootstrap adopts an existing one. `SKILL.md` § Before anything comes first: find the skill folder, read `AGENTS.md` when it exists. A repo is bootstrapped once, so this page is read once per project.

Ask in two batches. Flag the default for each. Confirm before writing anything.

**Batch 1, the product.**

1. What is it, in one sentence?
2. One repo or several? A part earns its own repo only for an independent release cadence that is real today, external consumers, or a visibility boundary.
3. A deployed application, or a published package?
4. Which sibling repos does this one expect, such as docs or an SDK it consumes?
5. Where do docs live: in this repo, a docs repo, or nowhere?
6. Open source or private?

**Batch 2, the pieces.**

1. Backends: how many, which language each, and what they coordinate through?
2. Does any surface need its own identity plane, such as operator versus user? A different look is not a yes.
3. Frontends: how many, which kind each? Theme both modes or light only? Any non-web surface: desktop, mobile, PWA? (A desktop app: `17_desktop.md`.)
4. Which data engines does the requirement need?
5. Which external pieces already exist, such as a hosted Postgres or a host proxy?
6. When Python is present: ML or app?
7. Does anything touch an LLM?
8. Which protection tier for each public app?

Ask each of these rather than infer it, because each answer changes the tree and a wrong guess costs a restructure later.

**Confirm.** Restate what you heard as 5 to 10 bullets. Add the versions: one line for each toolchain, data engine and framework the answers keep, with the version to pin. Take each default from a live source, because a version from memory is a guess that installs: `mise ls-remote <tool> | tail -1` for a tool in `template/.mise.toml`, the image registry for an engine, the package registry for a package. `jq` is always on the list, because `ctl` itself uses it. Get one yes for all of it, so no later step waits on the user.

**When the user asks for no questions.** Use every answer the prompt gives. Ask nothing until the work is done. A missing batch answer still stops you before the copy, because it changes the tree. A missing version does not stop you, because it only fills a placeholder. Leave its `<version>` in place, and run every step below except step 8. Then end with one question in this shape:

```text
These versions are still <version>. The defaults come from the live sources named.
- jq: 1.8.1 (mise ls-remote jq)
- react: 19.2.0 (npm registry)
Reply yes to pin these, or name other versions. Then I write them and run ./ctl setup and fastgate gate.
```

Then run these steps in order:

1. **Copy the template.** This is the first change you make, because every later step edits the copy. From the target repo root, run `bash <skill folder>/scripts/template.sh copy .`. It copies `template/` whole and prints one line. When a file it would write already exists, it copies nothing and names each such file. Rename those files and run it again. Merge their old text into the new files at step 6. When the repo already has `ctl` or `scripts/`, the confirmed bootstrap includes adopting them: follow `08_ctl.md` § Adopt an existing repo instead. A bootstrap ships lint, type checks, tests and `ctl check`, and nothing more: no hooks, no `memory/`, no browser suite. The user adds each later by name.
2. **Delete what the answers rule out, and nothing else.** Use the table below. Keep every other file, even a verb whose app is not written yet, because a verb deleted now comes back later as a hand-written one. Keep `scripts/common/` whole outside its `[ADAPT]` blocks, because `ctl check` compares it with the template. Then find what still names each dropped piece. Run `grep -rniE --exclude-dir=node_modules '(^|[^a-z])<name>([^a-z]|$)' ctl scripts docker apps .env.template .gitignore` twice, once with its folder name and once with its compose service name. Resolve every line it lists, whether or not the line is an `[ADAPT]` row. Delete a line or block that serves only the dropped piece. Take only the dropped name out of a list that also names a kept piece. Leave a line that uses the word for something else.
3. Rename every `example-*` folder to its role name. Update the rows that name it in the same way. `11_conventions.md` § Naming gives the form.
4. Write each confirmed version in place of its `<version>`. `./ctl check` lists each file that still holds one. Never fill one from memory.
5. Keep the lint config each app ships (`[tool.ruff]`, `.oxlintrc.json`, `clippy.toml`, `.golangci.yml`). `ctl check` fails an app without one. Change a threshold only with the user, and record it in `AGENTS.md`.
6. Fill every section of `template/AGENTS.md`. The file is the example: eleven sections, each with its table or its one-line placeholder. Replace every `<angle-bracket>` choice with the real one. Keep the copied `CLAUDE.md`, which holds `@AGENTS.md`. When the product or any of its parts has a version, list each part in `VERSION_PARTS` in `scripts/release/versions.sh`; leave it empty when nothing is versioned yet.
7. Run `mise trust` once in the repo root, then `./ctl setup env`, then `./ctl check`. mise reads no `.mise.toml` with an `[env]` block until it is trusted, and the template's puts the repo root on `PATH`; without the trust every `ctl` step that needs a tool fails with `mise activation failed`. The trust covers the repo's worktree slots too. `ctl setup env` writes `.env`, generates the declared credentials and creates the storage folders. It installs nothing, so it runs while a `<version>` remains, and `ctl check` can then test the env contract and the compose files. Fix each red line except an unresolved version.
8. Run `./ctl setup`, which installs every tool in `.mise.toml`, `jq` among them. When it says fastgate is missing or old, ask the user before you run the command it prints, because every project on the machine shares the program. Then set fastgate up: follow the steps in the comments of `fastgate.toml`, which point at the `fastgate` skill, its setup page and its starter. Never copy a fastgate config from this skill, because the config's shape is the fastgate skill's and a copy here drifts. Each kept app needs its linter, type checker and tests to run; `ctl check` fails until `fastgate.toml` is set up, and then names what is left to do. Run `fastgate gate` before you commit the copy: while the copy is uncommitted, it checks everything. Report each exit code as it is. A red check is a finding to fix, not a note.
9. Run `bash <skill folder>/scripts/template.sh verify .`. Report its verdict. Give each difference it lists a reason: a row of the table below, an `[ADAPT]` point, a rename, or a new worker. A red verdict is a finding to fix, because it means a shared helper is not the template's.
10. End with `ctl --help` and the manual path in the README. Name the optional checks, git hooks and the browser suite in one line, so the user knows they exist, and stop there.

**What each answer deletes.** Paths are in the copied repo. A file this table does not name stays.

| Answer | Delete |
|---|---|
| Every app or engine the answers drop, beside its own row below | its service in `docker/compose.base.yaml`, when it has one, and every entry that names that service: a `depends_on` entry; the `web` edge's upstream, prefix and `NGINX_ENVSUBST_FILTER` entries, with the matching `location` block in the edge's `nginx/nginx.conf.template`; and its line in each `docker/compose.m.*.yaml`, such as an engine's port in `compose.m.expose_db.yaml`. Its part of the fastgate config, when it has one (the `fastgate` skill). Its entries in `scripts/dev/_apps.sh`. Its keys in `MODIFIER_REQUIRES` (`scripts/common/_lib.sh`) and in `.env.template` |
| No Python backend | `apps/example-api-python/` and `scripts/admin/`; `python` and `uv` in `.mise.toml` |
| No operator plane (Batch 2, question 2) | `scripts/admin/`, the backend's `manager.py`, and the `manage` lines in `ctl` (`08_ctl.md` § `ctl manage`) |
| No Rust backend | `apps/example-engine-rust/`, `scripts/dev/rust-watch.ts`, `scripts/dev/rust-watch.config.ts`, `scripts/dev/clean.sh` and the `clean rust` lines in `ctl`; the `engine` entries in `scripts/dev/_controllers.sh` and `rust_app_names` in `scripts/dev/_apps.sh`; `rust` and `watchexec` in `.mise.toml` |
| No Go CLI | `apps/example-tui-go/`; `go` and `golangci-lint` in `.mise.toml` |
| One Vite frontend | `apps/example-multi-web-app/` and `apps/example-dashboard-nextjs/`. The `web` service stays, because the Vite app takes it over: point its `dockerfile:` at `example-single-web-app-vite/Dockerfile` and delete its `WEB_APP_PREFIX` and `WEB_DOCS_PREFIX` lines, as that Dockerfile's header says |
| A group of static frontends | `apps/example-single-web-app-vite/`, and each child of `apps/example-multi-web-app/` the answers do not name (`app/`, `landing/`, `docs/`) |
| No server frontend | `apps/example-dashboard-nextjs/` |
| No TypeScript frontend and no Rust backend | `bun` in `.mise.toml` |
| A package under `apps/packages/` that no kept app links | that package |
| A data engine the answers drop | its schema job (`migrate` for Postgres, `neo4j-init` for Neo4j, `seaweedfs-init` for SeaweedFS), which the first row treats as a dropped service too; its name in the `dev` line of `docker/presets.yaml`; `apps/database/<engine>/`; its name in `DATA_SVCS` and `SCHEMA_SVCS` in `scripts/common/_lib.sh` (both are `[ADAPT]` blocks) |
| No object storage (nothing stores files) | the row above for `seaweedfs`, and the `S3_*` lines with it: the SeaweedFS blocks in `.env.template`, `S3_ACCESS_KEY` and `S3_SECRET_KEY` in `scripts/config/generated-credentials.conf`, the `S3_*` entries on `api` in `docker/compose.base.yaml` and `docker/compose.m.env_override.yaml`, `S3_ENDPOINT` and `S3_PORT` in `MODIFIER_REQUIRES`, and the `storage:` block in the backend's `config.yaml`. `ctl db backup` and `ctl db restore` skip SeaweedFS by themselves once it is out of `DATA_SVCS` |
| No data engine at all | what `08_ctl.md` § Without a data core lists, `scripts/db/` among it |
| Private, and no license named | `LICENSE` |

`jq` stays in `.mise.toml` for every answer, because `ctl` itself uses it.
