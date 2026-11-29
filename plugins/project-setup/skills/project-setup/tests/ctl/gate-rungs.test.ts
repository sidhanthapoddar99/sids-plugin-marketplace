// The real lint, typecheck and test workers over the one target table (scripts/gate/_targets.sh),
// with recording stand-ins for uv, cargo, bun, go, gofmt and golangci-lint. Nothing compiles: each
// stand-in records its folder, its arguments and the compiler jobs it was given, and fails when the
// test names it in FAIL.
import { afterEach, beforeEach, expect, setDefaultTimeout, test } from 'bun:test';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fixture, type Fixture } from './gate-fixture';

setDefaultTimeout(60_000);
let f: Fixture, calls: string;
beforeEach(() => {
  f = fixture({ standIns: false });
  calls = join(f.base, 'tools.log');
  // tool <name> — a stand-in that answers the version probe, records the call and fails on FAIL=<name>-<first argument>
  const tool = (name: string, body = '') => writeFileSync(join(f.base, 'bin', name), `#!/usr/bin/env bash
case "$1" in --version|version) exit 0 ;; esac
printf '%s|%s|%s|jobs=%s\\n' ${name} "\${PWD#${f.root}/}" "$*" "\${CARGO_BUILD_JOBS-}" >> '${calls}'
${body}
key=${name}-$1; [[ $1 == run ]] && key=${name}-$2
[[ " \${FAIL:-} " != *" $key "* ]] || { echo "${name} $* failed" >&2; exit 1; }
`, { mode: 0o755 });
  // The filter is the last argument each runner gets; a stand-in given anything else fails.
  const reportFilter = '[[ -z ${EXPECT_FILTER:-} || ${!#} == "$EXPECT_FILTER" ]] || exit 1\n'
    + 'if [[ -n $FILTER_RESULT ]]; then printf "%s\\n" "$FILTER_RESULT"; fi';
  for (const name of ['uv', 'cargo', 'bun', 'go', 'golangci-lint']) tool(name, reportFilter);
  tool('gofmt', '[[ -z ${UNFORMATTED:-} ]] || printf "%s\\n" $UNFORMATTED');
  f.put('apps/example-api-python/pyproject.toml', '');
  f.put('apps/example-api-python/app/main.py', '');
  f.put('apps/example-api-python/tests/test_main.py', '');
  f.put('apps/database/postgres/migrations/1_start.sql', '');
  f.put('apps/example-engine-rust/Cargo.toml', '');
  f.put('apps/example-multi-web-app/app/package.json', '');
  f.put('apps/example-multi-web-app/app/src/main.test.ts', '');
  f.put('apps/example-multi-web-app/docs/package.json', '');
  f.put('apps/example-tui-go/go.mod', '');
});
afterEach(() => f.cleanup());

const toolCalls = () => existsSync(calls) ? readFileSync(calls, 'utf8').trim().split('\n').map(entry => entry.split('|jobs=')[0]) : [];

test('lint runs the cheap linters on every target before any linter that compiles', () => {
  const run = f.ctl(['gate', 'lint']);
  expect(run.code, run.all).toBe(0);
  expect(toolCalls()).toEqual([
    'uv|apps/example-api-python|run ruff check .',
    'cargo|apps/example-engine-rust|fmt --check',
    'bun|apps/example-multi-web-app/app|run lint',
    'bun|apps/example-multi-web-app/docs|run lint',
    'gofmt|apps/example-tui-go|-l .',
    'cargo|apps/example-engine-rust|clippy --all-targets -- -D warnings -D clippy::cognitive_complexity',
    'golangci-lint|apps/example-tui-go|run ./...',
  ]);
  expect(run.err).toContain('apps/database/postgres: no Python file yet — nothing to lint here');
  expect(run.out).toContain('gate lint green — 5 target(s)');
});

test('a cheap lint failure stops the compiling linters and names them as not run', () => {
  const run = f.ctl(['gate', 'lint'], { FAIL: 'cargo-fmt' });
  expect(run.code).toBe(1);
  expect(toolCalls().some(entry => entry.includes('clippy') || entry.startsWith('golangci-lint'))).toBe(false);
  expect(run.err).toContain('NOT RUN, because a cheap lint above failed first: clippy and golangci-lint on engine cli');
});

test('gofmt names each file it would change', () => {
  const run = f.ctl(['gate', 'lint', 'cli'], { UNFORMATTED: 'main.go cmd/tool.go' });
  expect(run.code).toBe(1);
  expect(run.err).toContain('not gofmt-formatted: main.go');
  expect(run.err).toContain('not gofmt-formatted: cmd/tool.go');
});

test('each worker takes several targets and runs them in table order, under the TESTING settings', () => {
  f.put('.env', 'TEST_BUILD_JOBS=5\n');
  expect(f.ctl(['gate', 'typecheck', 'cli', 'api']).code).toBe(0);
  expect(f.ctl(['gate', 'test', 'cli', 'engine']).code).toBe(0);
  expect(toolCalls()).toEqual([
    'uv|apps/example-api-python|run mypy app',
    'go|apps/example-tui-go|vet ./...',
    'cargo|apps/example-engine-rust|test',
    'go|apps/example-tui-go|test -race ./...',
  ]);
  expect(readFileSync(calls, 'utf8')).toContain('cargo|apps/example-engine-rust|test|jobs=5');
});

test('a target the worker does not take, or one whose folder is gone, is refused by name', () => {
  let run = f.ctl(['gate', 'typecheck', 'database']);
  expect(run.code).toBe(1);
  expect(run.err).toContain('unknown target: database (ctl gate typecheck takes api|engine|single|');
  run = f.ctl(['gate', 'test', 'single']);
  expect(run.code).toBe(1);
  expect(run.err).toContain('apps/example-single-web-app-vite not found — the target \'single\' has no folder to test');
  run = f.ctl(['gate', 'test', '--fast']);
  expect(run.code).toBe(1);
  expect(run.err).toContain('unknown flag --fast');
  expect(toolCalls()).toEqual([]);
});

test('ctl gate test with no target skips absent apps and names those with no test file yet', () => {
  const run = f.ctl(['gate', 'test']);
  expect(run.code, run.all).toBe(0);
  expect(toolCalls()).toEqual([
    'uv|apps/example-api-python|run pytest',
    'cargo|apps/example-engine-rust|test',
    'bun|apps/example-multi-web-app/app|run test',
    'go|apps/example-tui-go|test -race ./...',
  ]);
  expect(run.err).toContain('apps/database/postgres: no test file yet');
  expect(run.err).toContain('apps/example-multi-web-app/docs: no test file yet');
  expect(run.out).toContain('tests passed — 4 suite(s) ran');
});

test('a named test run invokes just its suite', () => {
  const run = f.ctl(['gate', 'test', 'engine']);
  expect(run.code, run.all).toBe(0);
  expect(toolCalls()).toEqual(['cargo|apps/example-engine-rust|test']);
  expect(existsSync(f.lock)).toBe(false);
});

test('changed tests use the ladder reach rules, with and without a ref', () => {
  f.put('apps/database/postgres/tests/test_migration.py', '');
  f.git('init', '-q');
  f.git('add', '.');
  f.git('commit', '-qm', 'base');
  f.put('apps/database/postgres/migrations/2_next.sql', '');

  const preview = f.ctl(['gate', 'test', '--changed', '--dry-run']);
  expect(preview.code, preview.all).toBe(0);
  expect(preview.out).toContain('test targets: api database engine');
  expect(preview.out).toContain('(GATE_REACHES)');
  expect(toolCalls()).toEqual([]);
  expect(existsSync(f.lock)).toBe(false);

  f.git('add', '.');
  f.git('commit', '-qm', 'migration');
  const clean = f.ctl(['gate', 'test', '--changed']);
  expect(clean.code, clean.all).toBe(0);
  expect(clean.out).toContain('test targets: none');
  expect(toolCalls()).toEqual([]);

  const run = f.ctl(['gate', 'test', '--changed', 'HEAD~1']);
  expect(run.code, run.all).toBe(0);
  expect(toolCalls()).toEqual([
    'uv|apps/example-api-python|run pytest',
    'uv|apps/database/postgres|run pytest',
    'cargo|apps/example-engine-rust|test',
  ]);
  expect(existsSync(f.lock)).toBe(false);
});

test('a changed preview lists all present test targets when a shared path changes', () => {
  f.git('init', '-q');
  f.git('add', '.');
  f.git('commit', '-qm', 'base');
  f.put('apps/packages/shared/README.md', '');
  const preview = f.ctl(['gate', 'test', '--changed', '--dry-run', '--quiet']);
  expect(preview.code, preview.all).toBe(0);
  expect(preview.out).toContain('test targets: api database engine app docs cli');
  expect(preview.out).not.toContain('gate test green');
  expect(toolCalls()).toEqual([]);
  expect(existsSync(f.lock)).toBe(false);
});

test('an unknown changed ref is refused under the flag that requested it', () => {
  f.git('init', '-q');
  const run = f.ctl(['gate', 'test', '--changed', 'missing', '--dry-run']);
  expect(run.code, run.all).toBe(1);
  expect(run.err).toContain('--changed: missing is neither a branch or commit');
  expect(toolCalls()).toEqual([]);
});

function addNativeTarget() {
  const table = 'scripts/gate/_targets.sh';
  f.put(table, f.read(table).replace('GATE_TARGETS=(', 'GATE_TARGETS=(\n  "native apps/native bun test"'));
  f.put('apps/native/package.json', '{}');
}

test.each([
  ['api', 'uv|apps/example-api-python|run pytest --color=no', '-k=', '=== 1 passed, 1 deselected in 0.01s ==='],
  ['engine', 'cargo|apps/example-engine-rust|test', '', 'test result: ok. 1 passed; 0 failed;'],
  ['native', 'bun|apps/native|test', '--test-name-pattern=', ' 1 pass'],
  ['app', 'bun|apps/example-multi-web-app/app|run test', '--testNamePattern=', '      Tests  1 passed | 1 skipped (2)'],
  ['cli', 'go|apps/example-tui-go|test -race ./... -count=1 -v -run', '', '--- PASS: TestName (0.00s)'],
])('%s sends the name filter to its runner and checks the result', (target, command, prefix, evidence) => {
  addNativeTarget();
  const filter = 'name with space';
  const arg = prefix + filter;
  const run = f.ctl(['gate', 'test', target, '--', filter], { EXPECT_FILTER: arg, FILTER_RESULT: evidence });
  expect(run.code, run.all).toBe(0);
  expect(toolCalls()).toEqual([command + ' ' + arg]);
  expect(run.out).toContain('tests passed — 1 suite(s) ran');
});

test.each([
  ['api', '=== 2 deselected in 0.01s ==='],
  ['engine', 'test result: ok. 0 passed; 0 failed; 2 filtered out;'],
  ['native', ' 0 pass'],
  ['app', '      Tests  2 skipped (2)'],
  ['cli', 'ok   example/cli 0.01s [no tests to run]'],
])('%s refuses a filtered run with no passing test even if the tool exits zero', (target, evidence) => {
  addNativeTarget();
  const run = f.ctl(['gate', 'test', target, '--', 'absent'], { FILTER_RESULT: evidence });
  expect(run.code, run.all).toBe(1);
  expect(run.err).toContain('test name filter matched no passing test');
  expect(toolCalls()).toHaveLength(1);
});

test('a runner failure stays red even if a matching test passed', () => {
  const run = f.ctl(['gate', 'test', 'engine', '--', 'name'], {
    FAIL: 'cargo-test',
    FILTER_RESULT: 'test result: ok. 1 passed; 0 failed;',
  });
  expect(run.code, run.all).toBe(1);
  expect(run.all).toContain('cargo test name failed');
});

test('a filter requires one named app and one nonempty argument', () => {
  for (const args of [[], ['api', 'engine'], ['all'], ['--changed'], ['e2e']]) {
    const run = f.ctl(['gate', 'test', ...args, '--', 'match']);
    expect(run.code, run.all).toBe(1);
    expect(run.err).toContain('a test name filter needs one named app');
  }
  for (const args of [[], [''], ['match', 'extra']]) {
    const run = f.ctl(['gate', 'test', 'api', '--', ...args]);
    expect(run.code, run.all).toBe(1);
    expect(run.err).toContain('give one nonempty test name filter after --');
  }
  expect(toolCalls()).toEqual([]);
});

test('quiet handling preserves a filter that looks like an option', () => {
  const run = f.ctl(['gate', 'test', 'engine', '-q', '--', '--quiet'], {
    FILTER_RESULT: 'test result: ok. 1 passed; 0 failed;',
  });
  expect(run.code, run.all).toBe(0);
  expect(toolCalls()).toEqual(['cargo|apps/example-engine-rust|test -- -- --quiet']);
});

test('the browser suite forwards --keep without taking the gate lock', () => {
  f.put('scripts/test/e2e.sh', 'printf "e2e options: %s\\n" "$*"\n', true);
  const run = f.ctl(['gate', 'test', 'e2e', '--keep']);
  expect(run.code, run.all).toBe(0);
  expect(run.out).toContain('e2e options: --keep');
  expect(existsSync(f.lock)).toBe(false);
});

test('the retired verb exits one and prints a shell-quoted replacement on stderr', () => {
  const cases = [
    { args: [], suffix: '' },
    { args: ['api', '--', 'login flow', ''], suffix: " api -- login\\ flow ''" },
    { args: ['--help'], suffix: ' --help' },
  ];
  for (const { args, suffix } of cases) {
    const run = f.ctl(['test', ...args]);
    expect(run.code, run.all).toBe(1);
    expect(run.err).toBe('Use ctl gate test' + suffix + '\n');
    expect(run.out).toBe('');
  }
  expect(toolCalls()).toEqual([]);
  expect(existsSync(f.lock)).toBe(false);
});

// workerRow <exit> — add a row marked `worker`, whose suite is the project worker scripts/test/parity.sh,
// which records that it ran and exits with <exit>.
function workerRow(exit: number) {
  f.put('scripts/gate/_targets.sh', f.read('scripts/gate/_targets.sh').replace(/^ {2}"parity .*\n/m, '').replace('GATE_TARGETS=(\n',
    'GATE_TARGETS=(\n  "parity    tools/parity                        rust       test worker"\n'));
  f.put('tools/parity/Cargo.toml', '');
  f.put('scripts/test/parity.sh', `printf 'parity|worker\\n' >> '${calls}'\n[[ ${exit} != 3 ]] || echo 'skipped: no checkout named' >&2\nexit ${exit}\n`, true);
}

test('a row marked worker runs its own scripts/test/<name>.sh; exit 3 could not run, so ctl gate test exits 3', () => {
  workerRow(3);
  for (const args of [['gate', 'test'], ['gate', 'test', '-q']]) {
    const run = f.ctl(args);
    expect(run.code, run.all).toBe(3);
    expect(toolCalls()).toContain('parity|worker');
    expect(toolCalls().some(entry => entry.startsWith('cargo|tools/parity'))).toBe(false);
    // A quiet run prints its captured output on stdout, so read both streams.
    expect(run.all).toContain('skipped: no checkout named');
    expect(run.all).toContain('could not run: parity — nothing was proved there (named above); 4 other suite(s) passed');
    expect(run.all).not.toContain('tests passed');
    expect(run.all).not.toContain('green');
  }
});

test('a worker row that exits 0 counts as a suite that ran, and any other code fails the run', () => {
  workerRow(0);
  let run = f.ctl(['gate', 'test', 'parity']);
  expect(run.code, run.all).toBe(0);
  expect(run.out).toContain('tests passed — 1 suite(s) ran');
  workerRow(1);
  run = f.ctl(['gate', 'test', 'parity']);
  expect(run.code, run.all).toBe(1);
  expect(run.err).toContain('tests failed');
});

test('a worker row takes no name filter, and a worker row with no script stops the run before any suite', () => {
  workerRow(0);
  let run = f.ctl(['gate', 'test', 'parity', '--', 'login']);
  expect(run.code, run.all).toBe(1);
  expect(run.err).toContain('parity is marked worker: scripts/test/parity.sh runs its own suite and takes no test name filter');
  f.bash('rm scripts/test/parity.sh');
  run = f.ctl(['gate', 'test']);
  expect(run.code, run.all).toBe(1);
  expect(run.err).toContain('scripts/gate/_targets.sh marks parity with worker, but scripts/test/parity.sh is missing');
  expect(toolCalls()).toEqual([]);
});

test('a failed suite beside one that could not run fails the run and names both', () => {
  workerRow(3);
  const run = f.ctl(['gate', 'test'], { FAIL: 'cargo-test' });
  expect(run.code, run.all).toBe(1);
  expect(run.err).toContain('tests failed');
  expect(run.err).toContain('could not run either: parity (named above)');
});
