// Tests the extension's IntelliSense for particles with a tiny fake of the vscode module.
//   node tests/test_extension.js
const Module = require('module');
const path = require('path');
const fs = require('fs');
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
const intel = require(path.join(__dirname, '..', 'extension', 'intellisense.js'));

function makeDoc(text) {
  const lines = text.split('\n');
  return { lineCount: lines.length, lineAt: (i) => ({ text: lines[i] }), uri: { fsPath: path.join(__dirname, 'x.crim') },
    getText: () => text };
}
let fails = 0;
const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const labels = (items) => (items || []).map((i) => i.label);

const BASE = 'this script uses: display\nhero is shape, details are:\n    shape is 4 sides\nend hero details\n' +
  'sparks is particles, details are:\n    amount is 10\n';
function complete(extra, doc2) {
  const text = BASE + extra;
  const lines = text.split('\n');
  const doc = makeDoc(text);
  return labels(intel.provideCompletionItems(doc, new fake.Position(lines.length - 1, lines[lines.length - 1].length)));
}

let l = complete('    ');
ok(['amount', 'rate', 'lifetime', 'direction', 'spread', 'gravity', 'colors are', 'fade out', 'shrink', 'end sparks details'].every((x) => l.includes(x)), 'inside particles: offers its details, fade out, shrink and the end line');
ok(!l.includes('when clicked') && !l.includes('hitbox'), 'inside particles: no click handler or hitbox');
l = complete('end sparks details\nburst ');
ok(l.includes('sparks') && !l.includes('hero'), 'after "burst ": only particle names');
l = complete('end sparks details\nburst sparks ');
ok(l.includes('at'), 'after "burst sparks ": offers "at"');
l = complete('end sparks details\nburst sparks at ');
ok(l.includes('hero') && l.includes('center') && !l.includes('sparks'), 'after "burst sparks at ": shapes and spots, not particles');
l = complete('end sparks details\nstream sparks from ');
ok(l.includes('hero') && l.includes('center'), 'after "stream sparks from ": shapes and spots');
l = complete('end sparks details\nstop ');
ok(l.includes('sparks'), 'after "stop ": particle names');
l = complete('    direction is ');
ok(['up', 'down', 'left', 'right'].every((x) => l.includes(x)), 'direction is: up/down/left/right');
l = complete('end sparks details\nbur');
ok(l.includes('burst … at'), 'typing "bur": offers the burst snippet');
l = complete('end sparks details\nhero is ');
ok(l.includes('particles'), 'declaring an element offers "particles"');
l = complete('end sparks details\ndisplay ');
ok(l.includes('hero') && !l.includes('sparks'), 'display never offers particles');

const demo = fs.readFileSync(path.join(__dirname, '..', 'extension', 'examples', 'particles-demo.crim'), 'utf8');
const info = intel.analyze(makeDoc(demo));
ok(info.elements.get('fire').kind === 'particles' && info.elements.get('confetti').kind === 'particles', 'analyze sees both particles elements in the demo');
ok(intel.unsetVariableWarnings(makeDoc(demo)).length === 0, 'no false "never given a value" warnings on the demo');
const hov = (word, extra) => {
  const all = (BASE + extra).split('\n');
  const ln = all.findIndex((t, i) => i >= BASE.split('\n').length - 1 && t.includes(word));
  const h = intel.provideHover(makeDoc(all.join('\n')), new fake.Position(ln, all[ln].indexOf(word) + 1));
  return h && h.contents.v;
};
ok(/straight line/.test(hov('spread', '    spread is 40 degrees\nend sparks details') || ''), 'hover on "spread" explains it');
ok(/pixels per second/.test(hov('speed', '    speed is 100 to 200\nend sparks details') || ''), 'hover on "speed" inside particles describes particles, not sounds');
ok(/puff of particles/.test(hov('burst', 'end sparks details\nburst sparks at hero') || ''), 'hover on "burst" explains it');
console.log(fails ? `\n${fails} FAILED` : '\nall passed'); process.exit(fails ? 1 : 0);
