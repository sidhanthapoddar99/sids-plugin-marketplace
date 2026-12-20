// The two steps this repo gives `fastgate merge` (scripts/release/landing.sh) and the version step they
// run, in a throwaway copy of the template: the main tree on main and the branch in its own worktree.
// land() does what fastgate does around them, so no test needs fastgate.
import { afterEach, beforeEach, expect, test } from 'bun:test';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';

const template = resolve(import.meta.dir, '../../template');

let base: string, root: string;
const slot = () => join(root, '.worktrees/work');
const env = (extra: Record<string, string> = {}) => ({
  PATH: `${dirname(process.execPath)}:/usr/local/bin:/usr/bin:/bin`, HOME: base, NO_COLOR: '1', LANG: 'C.UTF-8',
  GIT_CONFIG_GLOBAL: '/dev/null', GIT_CONFIG_NOSYSTEM: '1', GIT_AUTHOR_NAME: 'CTL Fixture', GIT_AUTHOR_EMAIL: 'ctl-test@example.invalid',
  GIT_COMMITTER_NAME: 'CTL Fixture', GIT_COMMITTER_EMAIL: 'ctl-test@example.invalid', ...extra });
function git(dir: string, ...args: string[]) {
  const r = spawnSync('git', ['-c', 'user.name=CTL Fixture', '-c', 'user.email=ctl-test@example.invalid', '-c', 'commit.gpgsign=false',
    '-c', 'core.hooksPath=/dev/null', '-c', 'init.defaultBranch=main', ...args], { cwd: dir, env: env(), encoding: 'utf8' });
  if (r.status !== 0) throw new Error(`git ${args.join(' ')}: ${r.stderr}`);
  return r.stdout.trim();
}
const put = (path: string, text: string) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, text); };
const commitAll = (dir: string, message: string) => { git(dir, 'add', '-A'); git(dir, 'commit', '-qm', message); };
const landing = (dir: string, args: string[], extra: Record<string, string> = {}) => {
  const r = spawnSync('bash', [join(dir, 'scripts/release/landing.sh'), ...args], { cwd: dir, env: env(extra), encoding: 'utf8', timeout: 60_000 });
  return { code: r.status ?? -1, out: r.stdout, err: r.stderr };
};
// merge <words…> — land the branch as fastgate does: the version step in its worktree, a commit of what
// that step edited, main moved forward, then the landed step in the main tree.
const merge = (...words: string[]) => {
  const version = landing(slot(), ['version', git(root, 'rev-parse', 'main'), ...words]);
  if (version.code !== 0) return { version, landed: undefined };
  if (git(slot(), 'status', '--porcelain')) commitAll(slot(), 'Set the versions');
  git(root, 'merge', '-q', '--ff-only', 'work');
  return { version, landed: landing(root, ['landed', git(root, 'rev-parse', 'main')]) };
};
// versionParts <line…> — fill VERSION_PARTS in the main tree's copy, as a project adapts it.
const versionParts = (...lines: string[]) => {
  const path = join(root, 'scripts/release/versions.sh');
  writeFileSync(path, readFileSync(path, 'utf8').replace('VERSION_PARTS=(\n)', `VERSION_PARTS=(\n${lines.map(l => `  "${l}"`).join('\n')}\n)`));
};
// step <args…> — the version step alone, in the branch's worktree, counted from main.
const step = (...args: string[]) => {
  const r = spawnSync('bash', [join(slot(), 'scripts/release/versions.sh'), '--base', git(root, 'rev-parse', 'main'), ...args], { cwd: slot(), env: env(), encoding: 'utf8' });
  return (r.stdout + r.stderr).trim();
};
// upToDate <message> — commit the parts on main, then bring the branch up to date with it.
const upToDate = (message: string) => { commitAll(root, message); git(slot(), 'merge', '-q', 'main'); };

beforeEach(() => {
  base = mkdtempSync(join(tmpdir(), 'ctl-landing-'));
  root = join(base, 'repo');
  mkdirSync(root);
  cpSync(join(template, 'ctl'), join(root, 'ctl'));
  cpSync(join(template, '.gitignore'), join(root, '.gitignore'));
  cpSync(join(template, 'scripts'), join(root, 'scripts'), { recursive: true });
  put(join(root, 'apps/web/package.json'), '{\n  "name": "web",\n  "version": "1.2.3",\n  "dependencies": { "x": "1.2.3" }\n}\n');
  put(join(root, 'apps/web/src/page.ts'), 'export {};\n');
  git(root, 'init', '-q');
  commitAll(root, 'base');
  git(root, 'worktree', 'add', '-q', '-b', 'work', slot());
});
afterEach(() => rmSync(base, { recursive: true, force: true }));

test('a part with a manifest: the step edits it and stages nothing, and a dependency keeps its version', () => {
  versionParts('web apps/web/package.json'); upToDate('versioned');
  put(join(slot(), 'apps/web/src/feature.ts'), 'export {};\n'); commitAll(slot(), 'feature');
  const run = landing(slot(), ['version', git(root, 'rev-parse', 'main')]);
  expect(run.code, run.err).toBe(0);
  expect(run.out).toBe('web 1.2.3 → 1.2.4\n');
  // fastgate commits what the step leaves, so the record must stay out of the worktree.
  expect(git(slot(), 'status', '--porcelain')).toBe('M apps/web/package.json');
  expect(git(slot(), 'diff', '--cached', '--name-only')).toBe('');
  const manifest = readFileSync(join(slot(), 'apps/web/package.json'), 'utf8');
  expect(manifest).toContain('"version": "1.2.4"');
  expect(manifest).toContain('"x": "1.2.3"');
});

test.each([
  'docker/compose.base.yaml',
  'docker/web/Dockerfile',
  'docker/web/nginx.conf.template',
  'apps/example-multi-web-app/nginx/nginx.conf.template',
])('a change to %s raises the whole-repo version only', (path) => {
  put(join(root, 'VERSION'), '1.2.3\n');
  versionParts('product VERSION .', 'worker tag:worker/v apps/worker'); upToDate('versioned');
  put(join(slot(), path), 'runtime change\n'); commitAll(slot(), 'runtime change');

  expect(step('--dry-run')).toBe('product 1.2.3 → 1.2.4');
  expect(readFileSync(join(slot(), 'VERSION'), 'utf8')).toBe('1.2.3\n');
  const run = merge();
  expect(run.landed?.code, run.landed?.err).toBe(0);
  expect(run.version.out).toBe('product 1.2.3 → 1.2.4\n');
  expect(readFileSync(join(root, 'VERSION'), 'utf8')).toBe('1.2.4\n');
  expect(git(root, 'tag', '--list')).toBe('');
});

test('a whole-repo part skips tooling, tests, fixtures and Markdown', () => {
  put(join(root, 'VERSION'), '1.2.3\n');
  versionParts('product VERSION'); upToDate('versioned');
  for (const path of ['ctl', 'scripts/hôte.sh', '.github/workflows/gate.yml', 'tests/sample.sh',
    'fixtures/sample.json', 'docker/tests/compose.yaml', 'docker/fixtures/compose.yaml', 'docker/README.md']) {
    put(join(slot(), path), 'tooling or test data\n');
  }
  commitAll(slot(), 'tooling and tests');
  expect(step('--dry-run')).toBe('none');
});

test('a test-only or docs-only branch sets no version, --minor raises the minor number, and a hand-raised version is kept', () => {
  versionParts('web apps/web/package.json'); upToDate('versioned');
  put(join(slot(), 'apps/web/src/page.test.ts'), 'test\n'); put(join(slot(), 'apps/web/README.md'), 'notes\n'); commitAll(slot(), 'tests');
  expect(step('--dry-run')).toBe('none');
  expect(step('--minor', '--dry-run')).toBe('web 1.2.3 → 1.3.0');
  expect(step('--major=web', '--dry-run')).toBe('web 1.2.3 → 2.0.0');
  put(join(slot(), 'apps/web/package.json'), readFileSync(join(slot(), 'apps/web/package.json'), 'utf8').replace('"version": "1.2.3"', '"version": "2.0.0"'));
  commitAll(slot(), 'major by hand');
  expect(step()).toBe('web 1.2.3 → 2.0.0 (raised on the branch)');
});

test('without VERSION_PARTS the step says none and edits nothing', () => {
  put(join(slot(), 'apps/web/src/feature.ts'), 'export {};\n'); commitAll(slot(), 'feature');
  const before = git(slot(), 'rev-parse', 'HEAD');
  const run = merge();
  expect(run.version.out).toBe('none\n');
  expect(run.landed?.code, run.landed?.err).toBe(0);
  expect(git(root, 'rev-parse', 'main')).toBe(before);
});

test('several parts in several languages move apart: only the part whose paths changed goes up', () => {
  put(join(root, 'apps/api/pyproject.toml'), '[tool.other]\nversion = "9.9.9"\n\n[project]\nname = "api"\nversion = "2.0.0"\n');
  put(join(root, 'apps/api/app/main.py'), 'x = 1\n');
  put(join(root, 'apps/engine/Cargo.toml'), '[package]\nname = "engine"\nversion = "0.4.1"\n\n[dependencies.serde]\nversion = "1.0.0"\n');
  put(join(root, 'apps/engine/src/lib.rs'), '\n');
  put(join(root, 'apps/worker/VERSION'), '3.1.0\n'); put(join(root, 'apps/worker/main.go'), 'package main\n');
  versionParts('web apps/web/package.json', 'api apps/api/pyproject.toml', 'engine apps/engine/Cargo.toml', 'worker apps/worker/VERSION');
  upToDate('four parts');
  put(join(slot(), 'apps/api/app/main.py'), 'x = 2\n'); put(join(slot(), 'apps/engine/src/lib.rs'), '// edit\n'); commitAll(slot(), 'api and engine');
  expect(step('--minor=worker').split('\n')).toEqual(['api 2.0.0 → 2.0.1', 'engine 0.4.1 → 0.4.2', 'worker 3.1.0 → 3.2.0']);
  expect(readFileSync(join(slot(), 'apps/api/pyproject.toml'), 'utf8')).toBe('[tool.other]\nversion = "9.9.9"\n\n[project]\nname = "api"\nversion = "2.0.1"\n');
  expect(readFileSync(join(slot(), 'apps/engine/Cargo.toml'), 'utf8')).toContain('[dependencies.serde]\nversion = "1.0.0"');
  expect(readFileSync(join(slot(), 'apps/worker/VERSION'), 'utf8')).toBe('3.2.0\n');
  expect(readFileSync(join(slot(), 'apps/web/package.json'), 'utf8')).toContain('"version": "1.2.3"');
});

test('one version in several manifests moves together, and manifests that disagree stop the step', () => {
  put(join(root, 'apps/api/pyproject.toml'), '[project]\nname = "api"\nversion = "1.2.3"\n');
  versionParts('product apps/web/package.json,apps/api/pyproject.toml apps'); upToDate('one product');
  put(join(slot(), 'apps/api/main.py'), 'x = 1\n'); commitAll(slot(), 'api');
  expect(step()).toBe('product 1.2.3 → 1.2.4');
  expect(readFileSync(join(slot(), 'apps/web/package.json'), 'utf8')).toContain('"version": "1.2.4"');
  expect(readFileSync(join(slot(), 'apps/api/pyproject.toml'), 'utf8')).toContain('version = "1.2.4"');
  git(slot(), 'checkout', '-q', '--', '.');
  put(join(slot(), 'apps/api/pyproject.toml'), '[project]\nname = "api"\nversion = "1.5.0"\n'); commitAll(slot(), 'drift');
  expect(step()).toContain("product's manifests disagree");
});

test('a tag part, such as a Go module, starts at 0.0.0 and is tagged on main only once it has landed', () => {
  put(join(root, 'apps/cli/go.mod'), 'module example.com/cli\n'); put(join(root, 'apps/cli/main.go'), 'package main\n');
  versionParts('cli tag:apps/cli/v apps/cli'); upToDate('cli');
  put(join(slot(), 'apps/cli/main.go'), 'package main // edit\n'); commitAll(slot(), 'cli edit');
  const branchHead = git(slot(), 'rev-parse', 'HEAD');
  // A merge whose gate was red ran only the first step.
  expect(landing(slot(), ['version', git(root, 'rev-parse', 'main')]).out).toBe('cli 0.0.0 → 0.0.1 (tag apps/cli/v0.0.1)\n');
  expect(git(root, 'tag', '--list')).toBe('');
  const run = merge('--minor=cli');
  expect(run.landed?.code, run.landed?.err).toBe(0);
  expect(git(root, 'tag', '--list')).toBe('apps/cli/v0.1.0');
  expect(git(root, 'rev-parse', 'apps/cli/v0.1.0^{commit}')).toBe(branchHead);
  put(join(slot(), 'apps/cli/main.go'), 'package main // again\n'); commitAll(slot(), 'again');
  expect(step('--dry-run')).toBe('cli 0.1.0 → 0.1.1 (tag apps/cli/v0.1.1)');
});

test('with a manifest part and a tag part, the tag goes on the commit that holds the versions', () => {
  put(join(root, 'apps/cli/main.go'), 'package main\n');
  versionParts('web apps/web/package.json', 'cli tag:apps/cli/v apps/cli'); upToDate('two parts');
  put(join(slot(), 'apps/cli/main.go'), 'package main // edit\n'); put(join(slot(), 'apps/web/src/page.ts'), 'export const a = 1;\n');
  commitAll(slot(), 'both');
  const run = merge();
  expect(run.landed?.code, run.landed?.err).toBe(0);
  expect(git(root, 'rev-parse', 'apps/cli/v0.0.1^{commit}')).toBe(git(root, 'rev-parse', 'main'));
  expect(git(root, 'show', 'apps/cli/v0.0.1:apps/web/package.json')).toContain('"version": "1.2.4"');
});

test('the landed step makes no tag from a record of another landing, or from none', () => {
  put(join(root, 'apps/cli/main.go'), 'package main\n');
  versionParts('cli tag:apps/cli/v apps/cli'); upToDate('cli');
  put(join(slot(), 'apps/cli/main.go'), 'package main // edit\n'); commitAll(slot(), 'cli edit');
  landing(slot(), ['version', git(root, 'rev-parse', 'main')]);
  const other = landing(root, ['landed', git(root, 'rev-parse', 'main')]);
  expect(other.code).toBe(1);
  expect(other.err).toContain('so no tag was made');
  rmSync(join(root, '.git/ctl-landing'));
  const none = landing(root, ['landed', git(root, 'rev-parse', 'main')]);
  expect(none.code).toBe(1);
  expect(none.err).toContain('no record of the versions');
  expect(git(root, 'tag', '--list')).toBe('');
});

test('a CTL_ROOT inherited from another checkout does not move either step there', () => {
  versionParts('web apps/web/package.json'); upToDate('versioned');
  put(join(slot(), 'apps/web/src/feature.ts'), 'export {};\n'); commitAll(slot(), 'feature');
  expect(landing(slot(), ['version', git(root, 'rev-parse', 'main')], { CTL_ROOT: root }).code).toBe(0);
  expect(git(root, 'status', '--porcelain')).toBe('');
  expect(git(slot(), 'status', '--porcelain')).toBe('M apps/web/package.json');
});

test('refuses an unnamed --minor with several parts, an unknown part, and a manifest with no version', () => {
  put(join(root, 'apps/api/pyproject.toml'), '[project]\nname = "api"\ndynamic = ["version"]\n');
  versionParts('web apps/web/package.json', 'api apps/api/pyproject.toml'); upToDate('dynamic');
  expect(step('--minor')).toContain('name the part: --minor=<part>, one of: web api');
  expect(step('--minor=cli')).toContain('no part named cli');
  expect(step()).toContain('apps/api/pyproject.toml holds no x.y.z version');
});
