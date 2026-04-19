#!/usr/bin/env node
import { checkbox, select, input, confirm } from '@inquirer/prompts';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';

const repoDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const configHome = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config');
const appConfigDir = path.join(configHome, 'claude-log-viewer');
const envFile = process.env.CLAUDE_LOG_VIEWER_ENV_FILE || path.join(appConfigDir, 'claude-log-viewer.env');
const c = {
  bold: (s) => `\x1b[1m${s}\x1b[0m`,
  dim: (s) => `\x1b[2m${s}\x1b[0m`,
  cyan: (s) => `\x1b[36m${s}\x1b[0m`,
  green: (s) => `\x1b[32m${s}\x1b[0m`,
  red: (s) => `\x1b[31m${s}\x1b[0m`,
};

const has = (name) => spawnSync('sh', ['-c', `command -v ${name}`], { stdio: 'ignore' }).status === 0;

process.on('exit', () => { try { process.stderr.write('\x1b[?25h'); } catch {} });

function readEnv() {
  if (!fs.existsSync(envFile)) return {};
  const out = {};
  for (const line of fs.readFileSync(envFile, 'utf8').split('\n')) {
    const m = line.match(/^\s*([A-Z_][A-Z0-9_]*)=(.*)$/);
    if (m) out[m[1]] = m[2];
  }
  return out;
}

function writeEnv(cfg) {
  fs.mkdirSync(appConfigDir, { recursive: true });
  fs.writeFileSync(envFile, [
    `CLAUDE_LOG_VIEWER_BIND=${cfg.bind}`,
    `CLAUDE_LOG_VIEWER_PORT=${cfg.port}`,
    `CLAUDE_LOG_VIEWER_ENABLE_CLAUDE=${cfg.claude ? 1 : 0}`,
    `CLAUDE_LOG_VIEWER_ENABLE_CODEX=${cfg.codex ? 1 : 0}`,
    `CLAUDE_LOG_VIEWER_ENABLE_OPENCODE=${cfg.opencode ? 1 : 0}`,
    `# CLAUDE_LOG_VIEWER_PARSED_DIR=${repoDir}/generated/parsed`,
    `# CLAUDE_LOG_VIEWER_RUNTIME_DB=${repoDir}/generated/parsed/sessions.sqlite`,
    `# CLAUDE_LOG_VIEWER_CLAUDE_DIR=${os.homedir()}/.claude/projects`,
    `# CLAUDE_LOG_VIEWER_CODEX_SEARCH_ROOT=${os.homedir()}`,
    `# CLAUDE_LOG_VIEWER_CODEX_MAX_DEPTH=3`,
    `# CLAUDE_LOG_VIEWER_OPENCODE_DB=${os.homedir()}/.local/share/opencode/opencode.db`,
    `# CLAUDE_LOG_VIEWER_IMPORTS_DIR=${repoDir}/imports`,
    `# CLAUDE_LOG_VIEWER_COMPUTER=my-machine`,
    `# CLAUDE_LOG_VIEWER_ENABLE_FOLLOWUP=0`,
    `# CLAUDE_LOG_VIEWER_WATCH_TIMEOUT=30`,
    `# CLAUDE_LOG_VIEWER_WATCH_DEBOUNCE=2`,
    '',
  ].join('\n'));
}

function spinner(label) {
  const frames = ['⠋','⠙','⠹','⠸','⠼','⠴','⠦','⠧','⠇','⠏'];
  const tty = process.stderr.isTTY;
  if (!tty) {
    process.stderr.write(`  … ${label}\n`);
    return () => {};
  }
  let i = 0;
  process.stderr.write('\x1b[?25l');
  const id = setInterval(() => {
    process.stderr.write(`\r${c.cyan(frames[i++ % frames.length])} ${label}\x1b[K`);
  }, 80);
  return () => {
    clearInterval(id);
    process.stderr.write('\r\x1b[K\x1b[?25h');
  };
}

function step(label, cmd) {
  return new Promise((resolve) => {
    const stop = spinner(label);
    const child = spawn(cmd[0], cmd.slice(1), { cwd: repoDir, stdio: ['ignore', 'pipe', 'pipe'] });
    let buf = '';
    child.stdout.on('data', (d) => (buf += d));
    child.stderr.on('data', (d) => (buf += d));
    child.on('close', (code) => {
      stop();
      if (code !== 0) {
        console.error(`${c.red('✗')} ${label}`);
        process.stderr.write(buf);
        process.exit(code || 1);
      }
      console.log(`${c.green('✓')} ${label}`);
      resolve();
    });
  });
}

function jsRunner() {
  if (has('bun')) return ['bun', 'run', 'build'];
  if (has('npm')) return ['npm', 'run', 'build'];
  console.error(`${c.red('✗')} need bun or npm`);
  process.exit(1);
}

async function ask(defaults) {
  const providers = await checkbox({
    message: 'Providers',
    choices: [
      { name: 'Claude',   value: 'claude',   checked: defaults.claude },
      { name: 'Codex',    value: 'codex',    checked: defaults.codex },
      { name: 'OpenCode', value: 'opencode', checked: defaults.opencode },
    ],
    required: true,
  });
  const bind = await select({
    message: 'Bind address',
    default: defaults.bind,
    choices: [
      { name: 'All interfaces  (localhost + Tailscale/LAN)', value: '0.0.0.0' },
      { name: 'Localhost only  (127.0.0.1)',                 value: '127.0.0.1' },
    ],
  });
  const port = await input({
    message: 'Port',
    default: String(defaults.port),
    validate: (v) => (/^\d+$/.test(v) && +v >= 1 && +v <= 65535) || 'must be 1–65535',
  });
  return {
    claude: providers.includes('claude'),
    codex: providers.includes('codex'),
    opencode: providers.includes('opencode'),
    bind, port: Number(port),
  };
}

function warnMissingSources(cfg) {
  const home = os.homedir();
  const warn = (msg) => console.log(`  ${c.dim('!')} ${msg}`);
  let any = false;
  if (cfg.claude && !fs.existsSync(`${home}/.claude/projects`)) {
    warn(`Claude enabled but ~/.claude/projects not found (will show no sessions until it appears)`);
    any = true;
  }
  if (cfg.opencode && !fs.existsSync(`${home}/.local/share/opencode/opencode.db`)) {
    warn(`OpenCode enabled but ~/.local/share/opencode/opencode.db not found`);
    any = true;
  }
  if (any) console.log();
}

async function main() {
  const argv = new Set(process.argv.slice(2));
  const yes = argv.has('-y') || argv.has('--yes');

  const env = readEnv();
  const defaults = {
    claude:   env.CLAUDE_LOG_VIEWER_ENABLE_CLAUDE   !== '0',
    codex:    env.CLAUDE_LOG_VIEWER_ENABLE_CODEX    !== '0',
    opencode: env.CLAUDE_LOG_VIEWER_ENABLE_OPENCODE !== '0',
    bind: env.CLAUDE_LOG_VIEWER_BIND || '0.0.0.0',
    port: env.CLAUDE_LOG_VIEWER_PORT ? Number(env.CLAUDE_LOG_VIEWER_PORT) : 4311,
  };

  for (const [name, hint] of [
    ['systemctl', 'user systemd is required'],
    ['inotifywait', 'install inotify-tools for the live watcher'],
  ]) {
    if (!has(name)) {
      console.error(`${c.red('✗')} missing: ${name} — ${hint}`);
      process.exit(1);
    }
  }

  console.log(`\n${c.bold(c.cyan('claude-log-viewer'))} ${c.dim('· installer')}\n`);

  const cfg = yes ? defaults : await ask(defaults);

  const providers = ['claude', 'codex', 'opencode'].filter((p) => cfg[p]).join(', ') || c.red('none');
  console.log(`\n${c.dim('Summary')}
  providers  ${providers}
  bind       ${cfg.bind}
  port       ${cfg.port}
`);
  warnMissingSources(cfg);

  if (!cfg.claude && !cfg.codex && !cfg.opencode) {
    console.error(`${c.red('✗')} at least one provider must be enabled`);
    process.exit(1);
  }

  if (!yes && !(await confirm({ message: 'Continue?', default: true }))) {
    console.log('Cancelled.');
    return;
  }

  writeEnv(cfg);

  console.log();
  await step('Parse sessions into SQLite', ['./bin/refresh-runtime.sh']);
  await step('Build Astro bundle', jsRunner());
  await step('Install user systemd services', ['./bin/install-systemd.sh']);

  const unitDir = path.join(os.homedir(), '.config/systemd/user');
  console.log(`
${c.green('✓ Done')}  open  ${c.bold('http://localhost:' + cfg.port)}

  ${c.dim('env file')}
    ${envFile}

  ${c.dim('installed user services')}
    ${unitDir}/claude-log-viewer-web.service
    ${unitDir}/claude-log-viewer-watch.service

  ${c.dim('control')}
    systemctl --user status  claude-log-viewer-web.service
    journalctl --user -u     claude-log-viewer-web.service -n 100 --no-pager

  ${c.dim('uninstall everything')}
    ./uninstall.sh
`);
}

main().catch((err) => {
  if (err && err.name === 'ExitPromptError') {
    console.log('\nCancelled.');
    process.exit(130);
  }
  console.error(err);
  process.exit(1);
});
