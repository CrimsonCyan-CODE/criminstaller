// Tests the extension's support for `use` and for what rose modules bring. node tests/test_extension_modules.js
const Module = require('module');
const path = require('path');
const fs = require('fs');
const os = require('os');
class Md { constructor() { this.v = ''; } appendMarkdown(t) { this.v += t; } appendCodeblock(t) { this.v += t; } }
const fake = {
  CompletionItem: class { constructor(label, kind) { this.label = label; this.kind = kind; } },
  CompletionItemKind: new Proxy({}, { get: (_, p) => p }),
  SymbolKind: new Proxy({}, { get: (_, p) => p }),
  SnippetString: class { constructor(v) { this.value = v; } },
  MarkdownString: Md,
  Range: class { constructor(a, b, c, d) { Object.assign(this, { a, b, c, d }); } },
  Position: class { constructor(line, character) { this.line = line; this.character = character; } },
  Location: class {}, Hover: class { constructor(c, r) { this.contents = c; this.range = r; } },
  DocumentSymbol: class {}, Diagnostic: class { constructor(r, m, s) { this.message = m; } },
  DiagnosticSeverity: { Warning: 1 },
};
const orig = Module._load;
Module._load = function (req, ...a) { return req === 'vscode' ? fake : orig.call(this, req, ...a); };

// a private rose home with a few modules in it
const home = fs.mkdtempSync(path.join(os.tmpdir(), 'rose_ext_'));
process.env.ROSE_HOME = home;
fs.mkdirSync(path.join(home, 'modules'));
const put = (name, source) => fs.writeFileSync(path.join(home, 'modules', name + '.rose'),
  JSON.stringify({ rose_format: 1, name, version: '1.0', files: [{ name: name + '.crim', source }] }));
put('uipack', 'instruction to ui_double using x and y:\n    give back x * 2\nend instruction\n\nui_panel is shape, details are:\n    shape is 4 sides\n    color is gray\nend ui_panel details\n\nui_names is list, details are:\n    items are ["a"]\nend ui_names details\n\nset ui_level to 3\n');
put('outerpack', 'use innerpack\ninstruction to outer_one:\n    give back 1\nend instruction\n');
put('innerpack', 'instruction to inner_one:\n    give back 2\nend instruction\n');
put('colors', 'instruction to rainbow using degrees:\n    give back "#ff0000"\nend instruction\n');

const intel = require(path.join(__dirname, '..', 'extension', 'intellisense.js'));
function makeDoc(text) {
  const lines = text.split('\n');
  return { lineCount: lines.length, lineAt: (i) => ({ text: lines[i] }), uri: { fsPath: path.join(__dirname, 'x.crim') }, getText: () => text };
}
let fails = 0;
const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const complete = (text) => {
  const lines = text.split('\n');
  return (intel.provideCompletionItems(makeDoc(text), new fake.Position(lines.length - 1, lines[lines.length - 1].length)) || []).map((i) => i.label);
};

// ---- completing the use line
let l = complete('use ');
ok(['display', 'sound', 'time', 'random'].every((x) => l.includes(x)), 'use <space>: offers the built-in modules');
ok(['uipack', 'colors', 'outerpack'].every((x) => l.includes(x)), 'use <space>: offers the modules you installed with rose');
l = complete('use display, ');
ok(!l.includes('display') && l.includes('sound') && l.includes('uipack'), 'after a comma: offers the others, not the one already listed');
l = complete('use display and so');
ok(l.includes('sound') && !l.includes('display'), 'after "and": keeps offering modules');
l = complete('use display, sound and ');
ok(!l.includes('display') && !l.includes('sound') && l.includes('time'), 'a longer list: skips everything already listed');
l = complete('use display ');
ok(l.includes('and'), 'use <module><space>: offers "and"');
l = complete('this script uses: ');
ok(l.includes('display') && l.includes('uipack'), 'the older "this script uses:" completes the same way');
l = complete('us');
ok(l.includes('use'), 'typing "us": offers use');
l = complete('th');
ok(l.includes('this script uses:'), 'typing "th": still offers the older form');
ok(fs.readdirSync(path.join(home, 'modules')).length === 4 && intel.moduleProvides(makeDoc('x')).instructions.size === 0, 'a program that uses no module gets nothing from modules');

// ---- what modules bring
const P = 'use display, uipack\n';
l = complete(P + 'run ');
ok(l.includes('ui_double'), 'run <space>: offers a module\'s instruction');
l = complete(P + 'run ui_double ');
ok(l.includes('using'), 'run <module instruction> <space>: offers "using"');
l = complete(P + 'set y to ');
ok(l.includes('run ui_double') && l.includes('ui_level') && l.includes('ui_names'), 'in an expression: module instruction, variable and list');
l = complete(P + 'display ');
ok(l.includes('ui_panel'), 'display <space>: offers a module\'s shape');
l = complete('use outerpack\nrun ');
ok(l.includes('outer_one') && l.includes('inner_one'), 'a module that uses another: both are offered');
const mp = intel.moduleProvides(makeDoc('use colors and outerpack\nuse display'));
ok(mp.instructions.has('rainbow') && mp.instructions.get('rainbow').params[0] === 'degrees' && mp.instructions.has('outer_one'), 'moduleProvides: reads instructions (and their inputs) from several modules');
const mp2 = intel.moduleProvides(makeDoc(P));
ok(mp2.elements.get('ui_panel').kind === 'shape' && mp2.variables.has('ui_level') && mp2.elements.get('ui_names').kind === 'list', 'moduleProvides: reads shapes, lists and variables');
ok(intel.moduleProvides(makeDoc('use nosuchmodule')).instructions.size === 0, 'a module that is not installed is quietly ignored');

// ---- no false "never given a value" warnings
const prog = 'use display, uipack\nset y to ui_level\ndisplay ui_panel\nset z to y + 1\n';
ok(intel.unsetVariableWarnings(makeDoc(prog)).length === 0, 'using a module\'s variable and shape: no "never given a value" warning');
ok(intel.unsetVariableWarnings(makeDoc('set y to ui_level\n')).length > 0, 'without the module, the same name still gets the warning');

// ---- instructions called without run
put('mathy', 'instruction to fibonacci using n:\n    give back n\nend instruction\ninstruction to pi:\n    give back 3.14\nend instruction\n');
const M = 'use mathy\n';
l = complete(M + 'set n to fi');
ok(l.includes('fibonacci') && l.includes('pi'), 'in an expression: offers a module\'s instructions by plain name');
const snip = (text, label) => {
  const lines = text.split('\n');
  const it = (intel.provideCompletionItems(makeDoc(text), new fake.Position(lines.length - 1, lines[lines.length - 1].length)) || []).find((i) => i.label === label);
  return it && it.insertText && it.insertText.value;
};
ok(snip(M + 'set n to fi', 'fibonacci') === 'fibonacci with ${1:n}', 'an instruction with inputs completes as "name with input"');
ok(snip(M + 'say p', 'pi') === 'pi', 'an instruction with no inputs completes as just its name');
l = complete(M + 'fib');
ok(l.includes('fibonacci'), 'at the start of a line: offers instruction names');
l = complete('instruction to greet using who:\n    say who\nend instruction\ngre');
ok(l.includes('greet'), 'at the start of a line: offers your own instructions too');
ok(intel.unsetVariableWarnings(makeDoc(M + 'say pi\nset n to fibonacci with 10\n')).length === 0, 'using pi and fibonacci without run: no "never given a value" warning');

// ---- create folder / run file
l = complete('create');
ok(l.includes('create folder'), 'typing "create": offers create folder');
l = complete('run');
ok(l.includes('run file'), 'typing "run": offers run file');
ok(snip('run', 'run file') === 'run file ${1:"exercise.crim"} into ${2:result}', 'run file completes with a file name and a result name');
ok(snip('create', 'create folder') === 'create folder ${1:"exercises"}', 'create folder completes with a folder name');
put('runner', 'set rc_output to ""\ninstruction to run_crim using path:\n    give back 1\nend instruction\ninstruction to crim_output:\n    give back rc_output\nend instruction\n');
ok(complete('use runner\nset n to run_').includes('run_crim') && complete('use runner\nsay crim_o').includes('crim_output'), 'the runner module\'s instructions are offered by name');
ok(intel.unsetVariableWarnings(makeDoc('use runner\nsay crim_output\n')).length === 0, 'crim_output (a module instruction used as a value): no "never given a value" warning');

// ---- CrimCobra: Python in a module
fs.writeFileSync(path.join(home, 'modules', 'pytools.rose'), JSON.stringify({ rose_format: 2, name: 'pytools', version: '1.0', files: [], python: [{ name: 'pytools.py',
  source: 'import os\n\ndef fetch_text(url, seconds=10):\n    return 1\n\ndef os_name():\n    return 2\n\ndef _hidden():\n    return 3\n\ndef two(a: int, b, *rest, **more):\n    return 4\n\n    def nested(x):\n        pass\n' }] }));
const PT = 'use pytools\n';
l = complete(PT + 'set n to ');
ok(l.includes('fetch_text') && l.includes('os_name') && l.includes('two'), 'a Python module: its functions are offered by name');
ok(!l.includes('_hidden') && !l.includes('nested'), '...but not the private ones (or ones inside others)');
ok(snip(PT + 'set n to fe', 'fetch_text') === 'fetch_text with ${1:url}', 'inputs with a default are left out of the completion');
ok(snip(PT + 'set n to tw', 'two') === 'two with ${1:a} and ${2:b}', 'annotations, *args and **kwargs are tidied away');
ok(snip(PT + 'set n to os', 'os_name') === 'os_name', 'a function with no inputs completes as just its name');
ok(intel.unsetVariableWarnings(makeDoc(PT + 'say os_name\nset t to fetch_text with "x"\n')).length === 0, 'Python functions used as plain words: no "never given a value" warning');
l = complete('use ');
ok(l.includes('pytools'), 'use <space>: lists modules that carry Python too');
const pyItem = (intel.provideCompletionItems(makeDoc('use '), new fake.Position(0, 4)) || []).find((i) => i.label === 'pytools');
ok(pyItem && /Python/.test(pyItem.detail || ''), '...and marks them as Python');

// ---- hover, highlighting, snippet
const hov = (text, word) => {
  const lines = text.split('\n'); const ln = lines.findIndex((t) => t.includes(word));
  const h = intel.provideHover(makeDoc(text), new fake.Position(ln, lines[ln].indexOf(word) + 1));
  return h && h.contents.v;
};
ok(/rose/.test(hov('use display', 'use') || ''), 'hover on "use" explains modules and rose');
// ---- set width / height of
const SH = 'bar is shape, details are:\n    shape is 4 sides\n    width is 100\n    height is 10\n    position is top\nend bar details\n';
l = complete(SH + 'set');
ok(l.includes('set width of') && l.includes('set height of'), 'typing "set": offers set width of and set height of');
l = complete(SH + 'set width ');
ok(l.includes('of'), 'set width <space>: offers "of"');
l = complete(SH + 'set width of ');
ok(l.includes('bar') && l.includes('that'), 'set width of <space>: offers your things');
l = complete(SH + 'set height of bar ');
ok(l.includes('to'), 'set height of bar <space>: offers "to"');
ok(/width/.test(hov('set width of bar to 5', 'set') || ''), 'hover on "set" mentions width');
ok(/folder/.test(hov('create folder "x"', 'create') || ''), 'hover on "create" explains folders');
ok(/run file/.test(hov('run greet using 1', 'run') || ''), 'hover on "run" mentions run file');
const grammar = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'extension', 'syntaxes', 'crim.tmLanguage.json'), 'utf8'));
const useRule = grammar.patterns.find((p) => p.match && p.match.includes('(use)'));
const useRe = new RegExp(useRule.match);
ok(useRule && useRe.test('use display') && useRe.test('  use display, sound and time') && useRe.test('use time, and sound'), 'highlighting: use lines (single, list, and)');
ok(!useRe.test('user is shape, details are:') && !useRe.test('use'), 'highlighting: not fooled by words that merely start with "use"');
const oldRule = grammar.patterns.find((p) => p.match && p.match.includes('this script uses'));
ok(new RegExp(oldRule.match).test('this script uses: display, sound'), 'highlighting: the older form takes a list too');
const snippets = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'extension', 'snippets', 'crim.json'), 'utf8'));
ok(Object.values(snippets).some((s) => s.prefix === 'use'), 'snippet "use" exists');
ok(snippets['Display setup'].body[0] === 'use display', 'the displaysetup snippet starts with use display');

fs.rmSync(home, { recursive: true, force: true });
console.log(fails ? `\n${fails} FAILED` : '\nall passed'); process.exit(fails ? 1 : 0);
