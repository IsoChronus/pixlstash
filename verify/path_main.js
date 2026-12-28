// Runs inside electron.exe, started without a console: the same call the
// Settings switch makes. Writes what happened to the file named last.
const { app } = require('electron');
const { spawnSync } = require('node:child_process');
const { writeFileSync } = require('node:fs');
const { join } = require('node:path');
const [shim, dir, out] = process.argv.slice(-3);
const lines = [];
const warn = console.warn;
console.warn = (...a) => { lines.push(['warn', ...a.map(String)]); warn(...a); };
const { syncUserPath } = require(shim);
const raw = () => spawnSync('powershell', ['-NoProfile', '-NonInteractive', '-Command',
  "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $k=(Get-Item HKCU:\\Environment); " +
  "@{v=$k.GetValue('Path',$null,'DoNotExpandEnvironmentNames'); k=[string]$k.GetValueKind('Path'); " +
  "o=$k.GetValue('PixlStashCliPath')} | ConvertTo-Json -Compress"], { encoding: 'utf8', windowsHide: true }).stdout.trim();
app.whenReady().then(async () => {
  const con = spawnSync('cmd', ['/d', '/s', '/c', '"chcp"'], { encoding: 'utf8', windowsHide: true, windowsVerbatimArguments: true });
  const res = {
    electron: process.versions.electron, stdoutIsTTY: !!process.stdout.isTTY,
    chcp: [con.status, con.stdout, con.stderr], before: raw(),
  };
  res.enable = syncUserPath(true, dir); res.afterEnable = raw();
  res.enableAgain = syncUserPath(true, dir); res.afterAgain = raw();
  res.disable = syncUserPath(false, dir); res.afterDisable = raw();
  res.lines = lines;
  writeFileSync(out, JSON.stringify(res, null, 1));
  setTimeout(() => app.quit(), 8000);
});
