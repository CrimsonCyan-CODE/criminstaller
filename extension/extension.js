const vscode = require('vscode');
const path = require('path');
const fs = require('fs');
const cp = require('child_process');
const intellisense = require('./intellisense');

let diagnostics;
let terminal;
const timers = new Map();
let warnedAboutPython = false;

const cfg = () => vscode.workspace.getConfiguration('crim');

// ---------------------------------------------------------------- interpreter

async function selectInterpreter() {
  const picked = await vscode.window.showOpenDialog({
    canSelectMany: false,
    filters: process.platform === 'win32'
      ? { 'Crim+ interpreter': ['py', 'exe'] }
      : { 'Crim+ interpreter (crim, or CrimInterpreter.py)': ['py', '*'] },
    openLabel: 'Use as Crim+ interpreter',
    title: 'Select your Crim+ interpreter (crim.exe, or CrimInterpreter.py)',
  });
  if (!picked || !picked.length) return undefined;
  await cfg().update('interpreterPath', picked[0].fsPath, vscode.ConfigurationTarget.Global);
  vscode.window.showInformationMessage(`Crim+ interpreter set to ${picked[0].fsPath}`);
  recheckAll();
  return picked[0].fsPath;
}

// A "native" interpreter is crim / crim.exe (from the Crim+ installer): it runs by itself, no Python needed.
// Anything that isn't a .py script counts as native.
const isNative = (interp) => !!interp && !/\.pyw?$/i.test(interp);

// Where the Crim+ installer puts crim.exe: $CRIM_HOME, the default per-user folder, then anything on PATH.
function findInstalledExe() {
  const exe = process.platform === 'win32' ? 'crim.exe' : 'crim';
  const folders = [];
  if (process.env.CRIM_HOME) folders.push(process.env.CRIM_HOME);
  if (process.env.LOCALAPPDATA) folders.push(path.join(process.env.LOCALAPPDATA, 'Programs', 'CrimPlus'));
  if (process.platform !== 'win32') {
    const home = process.env.HOME || require('os').homedir();
    folders.push(path.join(home, '.local', 'share', 'crimplus'));   // where install.sh puts it
    folders.push('/usr/local/lib/crimplus', '/opt/crimplus');
  }
  for (const dir of (process.env.PATH || '').split(path.delimiter)) if (dir) folders.push(dir);
  for (const dir of folders) {
    const candidate = path.join(dir, exe);
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch (e) {
      // not there; keep looking
    }
  }
  return undefined;
}

// Program + arguments that run the interpreter, whether it's crim.exe or CrimInterpreter.py.
function interpreterCall(interp, args) {
  if (isNative(interp)) return { program: interp, args };
  return { program: cfg().get('pythonPath') || 'python', args: [interp, ...args] };
}

async function findInterpreter(uri, prompt) {
  const configured = cfg().get('interpreterPath');
  if (configured && fs.existsSync(configured)) return configured;

  const dirs = [];
  if (uri && uri.scheme === 'file') dirs.push(path.dirname(uri.fsPath));
  const ws = uri ? vscode.workspace.getWorkspaceFolder(uri) : undefined;
  if (ws) dirs.push(ws.uri.fsPath);
  for (const dir of dirs) {
    for (const name of ['CrimInterpreter.py', 'crim.py']) {
      const candidate = path.join(dir, name);
      if (fs.existsSync(candidate)) return candidate;
    }
  }
  const installed = findInstalledExe();
  if (installed) return installed;
  if (!prompt) return undefined;

  const choice = await vscode.window.showWarningMessage(
    configured
      ? `Crim+ couldn't find an interpreter at "${configured}".`
      : "Crim+ doesn't know where your interpreter is yet.",
    'Select Interpreter'
  );
  return choice ? selectInterpreter() : undefined;
}

// ------------------------------------------------------------------ terminals

function buildCommand(python, args) {
  const isWin = process.platform === 'win32';
  const shell = (vscode.env.shell || '').toLowerCase();
  const isPowerShell = isWin && (shell.includes('powershell') || shell.includes('pwsh'));
  const q = isWin ? (s) => `"${s}"` : (s) => `'${s.replace(/'/g, `'\\''`)}'`;
  let py = python;
  if (/\s/.test(python)) py = isPowerShell ? `& ${q(python)}` : q(python);
  return [py, ...args.map((a) => (a.startsWith('--') ? a : q(a)))].join(' ');
}

function getTerminal() {
  if (!terminal || terminal.exitStatus !== undefined) {
    terminal = vscode.window.createTerminal({ name: 'Crim+' });
  }
  return terminal;
}

async function activeCrimDoc(uri) {
  if (uri && uri.fsPath && uri.fsPath.toLowerCase().endsWith('.crim')) {
    const opened = await vscode.workspace.openTextDocument(uri);
    await opened.save();
    return opened;
  }
  const editor = vscode.window.activeTextEditor;
  if (!editor || editor.document.languageId !== 'crim') {
    vscode.window.showInformationMessage('Open a .crim file first.');
    return undefined;
  }
  const doc = editor.document;
  if (doc.isUntitled) {
    vscode.window.showWarningMessage('Save the file first so Crim+ knows where to run it.');
    return undefined;
  }
  await doc.save();
  return doc;
}

async function runFile(uri) {
  const doc = await activeCrimDoc(uri);
  if (!doc) return;
  const interp = await findInterpreter(doc.uri, true);
  if (!interp) return;
  const t = getTerminal();
  t.show(true);
  const call = interpreterCall(interp, [doc.uri.fsPath]);
  t.sendText(buildCommand(call.program, call.args));
}

async function shareProgram(uri) {
  const doc = await activeCrimDoc(uri);
  if (!doc) return;
  const interp = await findInterpreter(doc.uri, true);
  if (!interp) return;
  const pick = await vscode.window.showQuickPick(
    [
      { label: '$(globe) Web page (.html)', detail: 'Opens in any browser, nothing to install. Games only; a few newer features are skipped.', mode: 'web' },
      { label: '$(package) Zip for friends who have Python', detail: 'Everything they need in one folder, with a double-click play.bat.', mode: 'zip' },
      { label: '$(rocket) Standalone .exe', detail: 'Friends need nothing installed. Needs PyInstaller; build on Windows for a Windows .exe.', mode: 'game' },
      { label: '$(terminal) Build crim.exe (the interpreter itself)', detail: 'Lets anyone run any .crim file with:  crim game.crim', mode: 'exe' },
    ],
    { placeHolder: 'How do you want to share this program?' }
  );
  if (!pick) return;
  if (isNative(interp)) {
    if (pick.mode === 'web') return convertToHtml(uri);
    vscode.window.showInformationMessage(
      'That sharing option builds with Python. Set "crim.interpreterPath" to CrimInterpreter.py (and install PyInstaller) to use it. The web page option works right now.'
    );
    return;
  }
  const tool = path.join(__dirname, 'tools', 'crim_build.py');
  const args = [tool, pick.mode];
  if (pick.mode !== 'exe') args.push(doc.uri.fsPath);
  args.push('--interpreter', interp);
  if (pick.mode === 'game') {
    const name = await vscode.window.showInputBox({ prompt: 'Name for your program', value: path.basename(doc.uri.fsPath, '.crim') });
    if (!name) return;
    args.push('--name', name);
    const style = await vscode.window.showQuickPick(
      [
        { label: 'Show a console window', detail: 'Best for text programs (say / wait for input).', windowed: false },
        { label: 'No console window', detail: 'For games that only use the display.', windowed: true },
      ],
      { placeHolder: 'Window style' }
    );
    if (!style) return;
    if (style.windowed) args.push('--windowed');
  }
  const t = getTerminal();
  t.show(true);
  t.sendText(buildCommand(cfg().get('pythonPath') || 'python', args));
}

async function convertToHtml(uri) {
  const doc = await activeCrimDoc(uri);
  if (!doc) return;
  const interp = await findInterpreter(doc.uri, true);
  if (!interp) return;
  const out = doc.uri.fsPath.replace(/\.crim$/i, '') + '.html';
  const t = getTerminal();
  t.show(true);
  const call = interpreterCall(interp, ['--convert', doc.uri.fsPath, out]);
  t.sendText(buildCommand(call.program, call.args));
  vscode.window.showInformationMessage(`Converting to ${path.basename(out)} (watch the Crim+ terminal).`);
}

// ---------------------------------------------------------------- diagnostics

function runCheck(doc) {
  if (!doc || (doc.languageId !== 'crim' && doc.languageId !== 'cdsl')) return;
  if (!cfg().get('diagnostics.enable')) {
    diagnostics.delete(doc.uri);
    return;
  }
  const version = doc.version;
  findInterpreter(doc.uri, false).then((interp) => {
    if (!interp) {
      diagnostics.delete(doc.uri);
      return;
    }
    const native = isNative(interp);
    const python = cfg().get('pythonPath') || 'python';
    const kind = doc.languageId === 'cdsl' ? ['cdsl'] : [];
    const program = native ? interp : python;
    const checkArgs = native ? ['--vscode-check', ...kind] : [path.join(__dirname, 'check.py'), interp, ...kind];
    let out = '';
    let child;
    try {
      child = cp.spawn(program, checkArgs, {
        env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
        windowsHide: true,
      });
    } catch (e) {
      return;
    }
    child.stdout.on('data', (d) => (out += d));
    child.stdin.on('error', () => {});
    child.on('error', () => {
      if (native) return;
      if (!warnedAboutPython) {
        warnedAboutPython = true;
        vscode.window.showWarningMessage(
          `Crim+ couldn't start "${python}". Set "crim.pythonPath" (try "py" or "python3") to get error checking and the Run button.`
        );
      }
    });
    child.on('close', () => {
      if (doc.version !== version) return; // stale
      let result;
      try {
        result = JSON.parse(out.trim().split('\n').pop());
      } catch (e) {
        return;
      }
      if (result.fatal) {
        diagnostics.delete(doc.uri);
        return;
      }
      const items = (result.errors || []).map((err) => {
        const lineNo = Math.min(Math.max((err.line || 1) - 1, 0), doc.lineCount - 1);
        const line = doc.lineAt(lineNo);
        const range = new vscode.Range(lineNo, line.firstNonWhitespaceCharacterIndex, lineNo, line.text.length);
        const d = new vscode.Diagnostic(range, err.message, vscode.DiagnosticSeverity.Error);
        d.source = 'Crim+';
        return d;
      });
      diagnostics.set(doc.uri, items);
    });
    child.stdin.write(doc.getText());
    child.stdin.end();
  });
}

function scheduleCheck(doc) {
  const key = doc.uri.toString();
  clearTimeout(timers.get(key));
  timers.set(key, setTimeout(() => runCheck(doc), 500));
}

function recheckAll() {
  vscode.workspace.textDocuments.forEach(runCheck);
}

// ----------------------------------------------------------------- activation

function activate(context) {
  diagnostics = vscode.languages.createDiagnosticCollection('crim');
  context.subscriptions.push(
    diagnostics,
    vscode.commands.registerCommand('crim.run', runFile),
    vscode.commands.registerCommand('crim.convertToHtml', convertToHtml),
    vscode.commands.registerCommand('crim.share', shareProgram),
    vscode.commands.registerCommand('crim.selectInterpreter', selectInterpreter),
    vscode.workspace.onDidOpenTextDocument(runCheck),
    vscode.workspace.onDidChangeTextDocument((e) => scheduleCheck(e.document)),
    vscode.workspace.onDidCloseTextDocument((d) => diagnostics.delete(d.uri)),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration('crim')) recheckAll();
    }),
    vscode.window.onDidCloseTerminal((t) => {
      if (t === terminal) terminal = undefined;
    })
  );
  intellisense.register(context);
  recheckAll();
}

function deactivate() {}

module.exports = { activate, deactivate };
