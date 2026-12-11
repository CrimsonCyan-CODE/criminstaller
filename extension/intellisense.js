'use strict';
// IntelliSense for Crim+: completions, hover docs, go-to-definition, outline.
const vscode = require('vscode');
const {
  CompletionItem, CompletionItemKind: K, SnippetString, MarkdownString,
  Range, Position, Location, Hover, DocumentSymbol, SymbolKind,
} = vscode;

// ------------------------------------------------------------------- language data

const KIND_DETAILS = {
  text: ['text', 'position', 'font', 'size', 'color', 'opacity'],
  image: ['picture', 'position', 'width', 'height', 'opacity'],
  shape: ['shape', 'position', 'width', 'height', 'color', 'opacity', 'hitbox', 'rotation'],
  list: ['items'],
  grid: ['rows', 'columns', 'gap', 'shape', 'width', 'height', 'color'],
  character: [],
  sound: ['volume', 'speed', 'pitch', 'sound'],
  particles: ['color', 'size', 'amount', 'rate', 'speed', 'lifetime', 'direction', 'spread', 'gravity', 'shape'],
};
const KIND_DOCS = {
  text: 'Text drawn on the display.',
  image: 'A picture drawn on the display.',
  shape: 'A polygon or circle drawn on the display. It can be rotated (`rotation is 45 degrees`) and have its own `hitbox`.',
  list: 'A list of numbers or text. Use it with `for each`, or by index like `scores[0]`.',
  grid: 'A grid of shapes laid out in rows and columns.',
  character: 'A bag of properties (like `health`) you can read with `health of hero` and change with `change health of hero by 5`.',
  sound: 'A sound with its own volume, speed, pitch and reverse settings. Play it with `play name`.',
  particles: 'Little dots for effects like sparks, fire, smoke or confetti. They are never `display`ed: use `burst name at thing` for a one-time puff, or `stream name from thing` to keep making them (stop with `stop name`).',
};
const DETAIL_DOCS = {
  text: '`text says "Hello"` or `text is time`. Join pieces with `, then`.',
  position: 'Where it sits: center, top, bottom, left, right, top left, top right, bottom left, bottom right. Or exact: `200 pixels from left, 100 pixels from bottom`. The distances can be variables or sums (`x pixels from left`). To set just one direction, use its own line: `position from the left is 200 pixels`.',
  font: 'Font name in quotes: `"Sans Serif"`, `"Serif"`, `"Monospace"` or an installed font.',
  size: 'Text size, like `size is 40 pixels`.',
  color: 'A color name (red, blue, gold...) or a hex code in quotes like `"#800080"`. Add `| with opacity being 50%`.',
  opacity: 'How solid it is, from 0% to 100%.',
  picture: 'Image file in quotes, like `picture is "cat.png"`.',
  width: 'Width in pixels, like `width is 40 pixels`.',
  height: 'Height in pixels, like `height is 40 pixels`.',
  shape: '`4 sides`, `3 sides`, ... or `circle`.',
  items: 'List contents, like `items are [1, 2, "three"]`.',
  hitbox: 'The size of the part that counts for `touches`, like `hitbox is 30 by 30 pixels`. It can only be smaller than the shape.',
  rotation: 'How far a shape is turned, in degrees, like `rotation is 45 degrees`. Touching follows the rotation.',
  rows: 'Number of rows in the grid.',
  columns: 'Number of columns in the grid.',
  gap: 'Space between grid cells, in pixels.',
  volume: 'Sound volume from 0% to 100%.',
  speed: 'Playback speed. `1` is normal, `2` is twice as fast.',
  pitch: 'Pitch. `1` is normal.',
  sound: 'Sound file in quotes, like `sound is "boing.wav"`.',
  amount: 'Particles: how many appear in one `burst` (1 to 1000).',
  rate: 'Particles: how many a `stream` makes each second, like `rate is 60 per second`.',
  lifetime: 'Particles: how long each one lasts, in seconds. A range like `0.5 to 1 seconds` makes them differ.',
  direction: 'Particles: where they head. `up`, `down`, `left`, `right`, or degrees (0 is up, 90 is right, 180 is down).',
  spread: 'Particles: how wide the fan is around `direction`, in degrees. `360` goes every way, `0` is a straight line.',
  gravity: 'Particles: pulls them down this many pixels per second, every second. Use a negative number to float up (like smoke).',
  colors: 'Particles: one or more colors, picked at random for each one: `colors are orange, red, "#ffcc00"`.',
};
const PARTICLE_DOCS = {
  color: 'Particle color: one name (`color is orange`) or several for a mix (`colors are red, gold`).',
  size: 'Particle size in pixels. A range like `size is 3 to 7 pixels` makes them differ.',
  speed: 'Particles: how fast they start, in pixels per second. A range like `80 to 200` makes them differ.',
  shape: 'Particle shape: `circle` (default), `square`, `triangle`, or `5 sides`...',
};
const COLORS = ['purple', 'red', 'green', 'blue', 'yellow', 'orange', 'pink', 'white', 'black', 'gray', 'grey', 'cyan', 'magenta', 'brown', 'teal', 'gold', 'navy', 'crimson', 'maroon', 'darkred', 'coral', 'salmon', 'rose', 'peach', 'khaki', 'beige', 'sand', 'chocolate', 'lime', 'mint', 'lightgreen', 'darkgreen', 'olive', 'skyblue', 'lightblue', 'darkblue', 'turquoise', 'indigo', 'violet', 'lavender', 'plum', 'silver', 'lightgray', 'lightgrey', 'darkgray', 'darkgrey'];
const POSITIONS = ['center', 'top', 'bottom', 'left', 'right', 'top left', 'top right', 'bottom left', 'bottom right'];
const SHAPES = ['3 sides', '4 sides', '5 sides', '6 sides', '8 sides', 'circle'];
const FONTS = ['Sans Serif', 'Serif', 'Monospace'];
const KEYS = ['right arrow', 'left arrow', 'up arrow', 'down arrow', 'space', 'enter', 'escape', 'tab', 'shift', 'ctrl'];
const TIMEZONES = ['Eastern', 'Central', 'Mountain', 'Pacific', 'UTC', 'GMT', 'New York', 'Chicago', 'Denver',
  'Los Angeles', 'London', 'Paris', 'Tokyo'];
const MODULES = { display: 'Windows, shapes, text, images, keys and clicks.', sound: 'Playing sounds.',
  time: 'Showing the current time with `text is time`.', random: 'Random numbers.' };

// ---- rose modules (installed with `rose download`): found next to the program in crim_modules, or in ~/.rose/modules
const USE_LINE = /^(?:this script uses:\s*|use\s+)(\w+(?:\s*(?:,\s*and\s+|,|\s+and\s+)\s*\w+)*)$/;
const USE_SPLIT = /\s*(?:,\s*and\s+|,|\s+and\s+)\s*/;
function roseModuleDirs(doc) {
  const path = require('path');
  const os = require('os');
  const dirs = [];
  if (doc && doc.uri && doc.uri.fsPath) dirs.push(path.join(path.dirname(doc.uri.fsPath), 'crim_modules'));
  dirs.push(path.join(process.env.ROSE_HOME || path.join(os.homedir(), '.rose'), 'modules'));
  return dirs;
}
function installedRoseModules(doc) {
  const fs = require('fs');
  const names = new Set();
  for (const dir of roseModuleDirs(doc)) {
    try { for (const f of fs.readdirSync(dir)) if (f.endsWith('.rose')) names.add(f.slice(0, -5)); } catch (e) { /* no such folder */ }
  }
  return [...names].sort();
}
function readRoseModule(doc, name) {
  const fs = require('fs');
  const path = require('path');
  for (const dir of roseModuleDirs(doc)) {
    try {
      const bundle = JSON.parse(fs.readFileSync(path.join(dir, name + '.rose'), 'utf8'));
      if (bundle && Array.isArray(bundle.files)) return bundle;
    } catch (e) { /* not in this folder */ }
  }
  return null;
}
// What the modules a program uses bring with them: instructions, things (shapes, lists...) and variables.
function moduleProvides(doc) {
  const out = { instructions: new Map(), elements: new Map(), variables: new Map() };
  const visited = new Set();
  const visit = (name) => {
    if (visited.has(name) || MODULES[name]) return;
    visited.add(name);
    const bundle = readRoseModule(doc, name);
    if (!bundle) return;
    for (const file of bundle.files) {
      for (const raw of String(file.source || '').split(/\r?\n/)) {
        const text = strip(raw);
        if (!text) continue;
        let m;
        if ((m = USE_LINE.exec(text))) { m[1].split(USE_SPLIT).forEach(visit); continue; }
        if ((m = DECL.exec(text))) { out.elements.set(m[1], { name: m[1], kind: m[2], module: name }); continue; }
        if ((m = DEFINE.exec(text))) {
          const params = m[2] ? m[2].split(/\s*,\s*|\s+and\s+/).map((x) => x.trim()).filter(Boolean) : [];
          out.instructions.set(m[1], { name: m[1], params, module: name });
          continue;
        }
        if (!/^\s/.test(raw) && (m = /^set\s+(\w+)\s+to\s/.exec(text))) out.variables.set(m[1], { name: m[1], module: name });
      }
    }
    // CrimCobra: plain functions in the module's Python files (not starting with _) are instructions too
    for (const file of Array.isArray(bundle.python) ? bundle.python : []) {
      for (const raw of String(file.source || '').split(/\r?\n/)) {
        const m = /^def\s+([A-Za-z]\w*)\s*\(([^)]*)\)/.exec(raw);
        if (!m) continue;
        const params = [];
        for (const part of m[2].split(',')) {
          const text = part.trim();
          if (!text || text === '/' || text.startsWith('*')) continue;
          if (text.includes('=')) break;   // inputs with a default can be left out
          params.push(text.split(':')[0].trim());
        }
        out.instructions.set(m[1], { name: m[1], params, module: name, python: true });
      }
    }
  };
  for (let i = 0; i < doc.lineCount; i++) {
    const m = USE_LINE.exec(strip(doc.lineAt(i).text));
    if (m) m[1].split(USE_SPLIT).forEach(visit);
  }
  return out;
}
const DIRECTIONS = ['left', 'right', 'up', 'down'];
const FUNCTIONS = [
  ['sqrt', 'Square root: `sqrt 16`'], ['3rt', 'Cube root: `3rt 27`'],
  ['sin', 'Sine (degrees): `sin 90`'], ['cos', 'Cosine (degrees): `cos 0`'], ['tan', 'Tangent (degrees): `tan 45`'],
];

const STATEMENTS = [
  { label: 'say', snippet: 'say "${1:Hello}"', doc: 'Print something. Join pieces with `, then`.' },
  { label: 'say … and wait for input', filter: 'say', snippet: 'say "${1:What is your name?}" and wait for input, store input in ${2:name}', doc: 'Ask a question and store the answer (numbers become numbers).' },
  { label: 'say … in color', filter: 'say', snippet: 'say "${1:Hello}" in ${2|red,green,blue,yellow,orange,pink,cyan,magenta,white,gray,purple,gold|}', doc: 'Print in a color. Use a name, or a hex code in quotes like `"#ff8800"`.' },
  { label: 'text color is', snippet: 'text color is ${1|red,green,blue,yellow,orange,pink,cyan,magenta,white,gray,purple,gold,default|}', doc: 'Set the color for all following `say` lines (until `text color is default`). Can be a color name, a hex code in quotes, or a variable holding a color.' },
  { label: 'clear screen', snippet: 'clear screen', doc: 'Clear the terminal.' },
  { label: 'set', snippet: 'set ${1:name} to ${2:0}', doc: 'Set a variable.' },
  { label: 'set opacity of', snippet: 'set opacity of ${1:thing} to ${2:50}', doc: 'Change how solid something is (0 to 100).' },
  { label: 'change', snippet: 'change ${1:name} by ${2:1}', doc: 'Add to a variable (use a negative number to subtract).' },
  { label: 'change texture of', snippet: 'change texture of ${1:thing} from "${2:old.png}" to "${3:new.png}"', doc: 'Swap an image.' },
  { label: 'move', snippet: 'move ${1:thing} ${2|right,left,up,down|} ${3:5} pixels', doc: 'Move something.' },
  { label: 'wait', snippet: 'wait ${1:1} seconds', doc: 'Pause the program.' },
  { label: 'play', snippet: 'play ${1:sound}', doc: 'Play a sound element or a sound file.' },
  { label: 'loop', snippet: 'loop "${1:music.wav}" ${2:3} times', doc: 'Play a sound file several times.' },
  { label: 'make', snippet: 'make ${1:5} copies of ${2:thing}', doc: 'Clone an element.' },
  { label: 'stalk', snippet: 'stalk ${1:ghost} towards ${2:hero} with ${3:0.5} delay', doc: 'Follow another element, a moment behind it.' },
  { label: 'patrol', snippet: 'patrol ${1:guard} from ${2|left,up|} to ${3|right,down|}', doc: 'Walk back and forth.' },
  { label: 'orbit', snippet: 'orbit ${1:moon} around ${2:planet}', doc: 'Circle around something.' },
  { label: 'run', snippet: 'run ${1:name}', doc: 'Run an instruction.' },
  { label: 'perform', snippet: 'perform ${1:name}', doc: 'Run an instruction (same as `run`).' },
  { label: 'give back', snippet: 'give back ${1:value}', doc: 'Return a value from an instruction.' },
  { label: 'stop', snippet: 'stop', doc: 'Leave the nearest loop.' },
  { label: 'if', snippet: 'if ${1:x} is ${2:5}, then do:\n\t$0\nend if', doc: 'Run code only when something is true.' },
  { label: 'repeat', snippet: 'repeat ${1:5} times:\n\t$0\nend repeat', doc: 'Repeat a number of times.' },
  { label: 'forever', snippet: 'forever:\n\t$0\nend forever', doc: 'Loop until `stop`.' },
  { label: 'as long as', snippet: 'as long as ${1:x} < ${2:10}, do:\n\t$0\nend while', doc: 'Loop while something is true.' },
  { label: 'until', snippet: 'until ${1:x} = ${2:10}, do:\n\t$0\nend while', doc: 'Loop until something becomes true.' },
  { label: 'for each', snippet: 'for each ${1:item} in ${2:list}, do:\n\t$0\nend for each', doc: 'Go through every item in a list.' },
  { label: 'always', snippet: 'always, do:\n\t$0\nend always', doc: 'Run every frame while the display is open.' },
  { label: 'instruction to', snippet: 'instruction to ${1:name}:\n\t$0\nend instruction', doc: 'Define your own instruction.' },
  { label: 'definition of', snippet: 'definition of ${1:name} is:\n\t$0\nend instruction', doc: 'Define your own instruction (closes with `end instruction`).' },
  { label: 'when (key)', filter: 'when', snippet: 'when ${1|right arrow,left arrow,up arrow,down arrow,space,enter,escape|} is ${2|held,pressed|}, do:\n\t$0\nend when', doc: 'React to the keyboard.' },
  { label: 'when (touches)', filter: 'when', snippet: 'when ${1:hero} touches ${2:coin}, do:\n\t$0\nend when', doc: 'React when two things touch.' },
  { label: 'open display', snippet: 'open display', doc: 'Open the game window. Needs `this script uses: display`.' },
  { label: 'display', snippet: 'display ${1:thing}', doc: 'Show an element on the display.' },
  { label: 'burst … at', filter: 'burst', snippet: 'burst ${1:sparks} at ${2:hero}', doc: 'Fire off a puff of particles once. Where: a thing\'s name (its middle), a spot like `center`, or two numbers: `burst sparks at 100 and 50`.' },
  { label: 'stream … from', filter: 'stream', snippet: 'stream ${1:fire} from ${2:hero}', doc: 'Keep making particles, following the thing (or the spot) they come from. Stop with `stop fire`.' },
  { label: 'move … in … seconds', filter: 'move', snippet: 'move ${1:hero} right ${2:200} pixels and up ${3:100} pixels in ${4:2} seconds, ${5:exponential out}', doc: 'Move smoothly over time. Add a style after a comma: linear, smooth, quad, cubic, exponential, bounce, elastic, back… (add in / out / in out).' },
  { label: 'slide … to … over', filter: 'slide', snippet: 'slide ${1:hero} to x ${2:600} and y ${3:200} over ${4:2} seconds with ${5:bounce}', doc: 'Slide to an exact x / y, opacity (0-100) or rotation over time.' },
  { label: 'stop (particles)', filter: 'stop', snippet: 'stop ${1:fire}', doc: 'Stop a particle stream. The particles already in the air fade away on their own.' },
  { label: 'display width', filter: 'display', snippet: 'display width is ${1:640}', doc: 'Window width in pixels.' },
  { label: 'display height', filter: 'display', snippet: 'display height is ${1:360}', doc: 'Window height in pixels.' },
  { label: 'display background', filter: 'display', snippet: 'display background is ${1:"#14101c"}', doc: 'Window background color.' },
  { label: 'instruction to … using', filter: 'instruction', snippet: 'instruction to ${1:name} using ${2:n}:\n\tgive back $0\nend instruction', doc: 'An instruction that takes inputs and can give a value back.' },
  { label: 'add (to a list)', filter: 'add', snippet: 'add ${1:value} to ${2:list}', doc: 'Add something to the end of a list.' },
  { label: 'add (line to a file)', filter: 'add', snippet: 'add ${1:"text"} to file ${2:"notes.txt"}', doc: 'Add a line to the end of a text file (creates it if needed).' },
  { label: 'remove item', filter: 'remove', snippet: 'remove item ${1:0} from ${2:list}', doc: 'Remove a list item by its number (the first is 0).' },
  { label: 'remove (by value)', filter: 'remove', snippet: 'remove ${1:value} from ${2:list}', doc: 'Remove the first matching item from a list.' },
  { label: 'empty', snippet: 'empty ${1:list}', doc: 'Remove everything from a list.' },
  { label: 'sort', snippet: 'sort ${1:list}', doc: 'Sort a list (numbers by value, text A to Z).' },
  { label: 'write … to file', filter: 'write', snippet: 'write ${1:"text"} to file ${2:"save.txt"}', doc: 'Replace a text file\'s contents.' },
  { label: 'read file', filter: 'read', snippet: 'read file ${1:"save.txt"} into ${2:text}', doc: 'Read a whole text file into a variable.' },
  { label: 'read lines of file', filter: 'read', snippet: 'read lines of file ${1:"save.txt"} into ${2:lines}', doc: 'Read a file as a list of lines.' },
  { label: 'read file (cdsl)', filter: 'read', snippet: 'read file "${1:settings.cdsl}"', doc: 'Load a `.cdsl` file. A data file becomes a variable named after its `info of name:` line (read values the Crim+ way: `title of game of name`); a level file is ready for `build level`. Add `into name` to pick your own variable name.' },
  { label: 'read level file', filter: 'read', snippet: 'read level file ${1:"level.cdsl"} into ${2:mylevel}', doc: 'Older spelling of `read file "level.cdsl" into mylevel`. Still works.' },
  { label: 'build level', filter: 'build', snippet: 'build level ${1:mylevel}, tile size is ${2:40} pixels, ground is ${3:550} pixels from top, start is ${4:300} pixels from left', doc: 'Place every object from a loaded level on the display as copies of your own elements. Needs an open display.' },
  { label: 'move level', filter: 'move', snippet: 'move level ${1:mylevel} ${2|left,right,up,down|} ${3:5} pixels', doc: 'Move every object built from a level at once (scrolling).' },
  { label: 'create folder', filter: 'create', snippet: 'create folder ${1:"exercises"}', doc: 'Make a folder inside the program\'s folder (and any folders above it). It\'s fine if it already exists.' },
  { label: 'run file', filter: 'run', snippet: 'run file ${1:"exercise.crim"} into ${2:result}', doc: 'Run another Crim+ file in its own copy of Crim+ and keep what happened: `ok of result` (1 or 0), `output of result`, `errors of result`, `exit_code of result`, `timed_out of result`. Optional: `with input "Sam"` (or a list, one answer per item) and `within 5 seconds`.' },
  { label: 'delete file', filter: 'delete', snippet: 'delete file ${1:"save.txt"}', doc: 'Delete a file from the program\'s folder.' },
  { label: 'every … seconds', filter: 'every', snippet: 'every ${1:2} seconds, do:\n\t$0\nend every', doc: 'Run a block again and again, every so many seconds. Needs an open display.' },
  { label: 'after … seconds', filter: 'after', snippet: 'after ${1:3} seconds, do:\n\t$0\nend after', doc: 'Run a block once, after a delay. Needs an open display.' },
  { label: 'set x of', filter: 'set', snippet: 'set x of ${1:thing} to ${2:100}', doc: 'Put something at an exact x position (pixels from the left).' },
  { label: 'set y of', filter: 'set', snippet: 'set y of ${1:thing} to ${2:100}', doc: 'Put something at an exact y position (pixels from the top).' },
  { label: 'set width of', filter: 'set', snippet: 'set width of ${1:thing} to ${2:100}', doc: 'Change the width of a shape or image (pixels) while the program runs, like a health bar. The number can be a variable or a sum.' },
  { label: 'set height of', filter: 'set', snippet: 'set height of ${1:thing} to ${2:20}', doc: 'Change the height of a shape or image (pixels) while the program runs.' },
  { label: 'set color of', filter: 'set', snippet: 'set color of ${1:thing} to ${2|red,green,blue,yellow,orange,pink,cyan,magenta,white,gray,purple,gold|}', doc: 'Change the color of a shape, text or grid while the program runs. Use a color name, or a hex code in quotes.' },
  { label: 'set shape of', filter: 'set', snippet: 'set shape of ${1:thing} to ${2|4 sides,3 sides,5 sides,6 sides,circle|}', doc: 'Change the shape of a shape or grid element.' },
  { label: 'set rotation of', filter: 'set', snippet: 'set rotation of ${1:thing} to ${2:90} degrees', doc: 'Turn a shape or grid element (in degrees). The number can be a variable or a sum.' },
  { label: 'put … into a group', filter: 'put', snippet: 'put ${1:hero, enemy} into a group called "${2:team}"', doc: 'Make a group out of several elements, so you can show, hide or recolor them together.' },
  { label: 'add … to group', filter: 'add', snippet: 'add ${1:thing} to group ${2:team}', doc: 'Add an element to a group that already exists.' },
  { label: 'remove … from group', filter: 'remove', snippet: 'remove ${1:thing} from group ${2:team}', doc: 'Take an element out of a group.' },
  { label: 'hide', snippet: 'hide ${1:team}', doc: 'Make every element in a group invisible (opacity 0%).' },
  { label: 'show', snippet: 'show ${1:team}', doc: 'Make every element in a group fully visible again (opacity 100%).' },
  { label: 'hide all shapes', filter: 'hide', snippet: 'hide all shapes', doc: 'Make every shape invisible.' },
  { label: 'show all shapes', filter: 'show', snippet: 'show all shapes', doc: 'Make every shape visible again.' },
  { label: 'change color of', filter: 'change', snippet: 'change color of ${1:team} to ${2|red,green,blue,yellow,orange,pink,cyan,magenta,white,gray,purple,gold|}', doc: 'Recolor a whole group (or one element) at once.' },
  { label: 'when (two keys)', filter: 'when', snippet: 'when ${1|right arrow,left arrow,up arrow,down arrow,space,enter|} is ${2|held,pressed|} ${3|or,and|} ${4:d} is ${2|held,pressed|}, do:\n\t$0\nend when', doc: 'React to a key combination: `or` means either key, `and` means both at once.' },
  { label: 'use', snippet: 'use ${1|display,sound,time,random|}', doc: 'Turn on a module. Several at once: `use display, sound and time`. Modules you installed with rose work too.' },
  { label: 'this script uses:', snippet: 'this script uses: ${1|display,sound,time,random|}', doc: 'The older way to write `use`.' },
];

const KEYWORD_DOCS = [
  { words: ['say'], title: 'say', body: 'Prints text or numbers. Join pieces with `, then`.\n\nAdd `in red` (any color name, or a hex code in quotes) to color it, and `and wait for input, store input in name` to ask a question. The text you type appears right after the prompt.',
    code: 'say "Hello, ", then name, then "!"\nsay "Warning!" in red\nsay "[CRIM]-> " in green and wait for input, store input in command' },
  { words: ['clear', 'screen'], title: 'clear screen', body: 'Clears the terminal.', code: 'clear screen' },
  { words: ['set'], title: 'set', body: 'Stores a value in a variable, or in a list slot. `set ... of thing to ...` changes an element while the program runs: `opacity`, `x`, `y`, `width`, `height`, `color`, `shape` and `rotation`.', code: 'set score to 0\nset scores[1] to 50\nset opacity of that coin to 0\nset width of healthbar to 120\nset color of hero to red\nset shape of hero to circle\nset rotation of hero to angle degrees' },
  { words: ['change'], title: 'change', body: 'Adds to a number (negative to subtract). Works on variables, list slots and character properties.',
    code: 'change score by 1\nchange health of hero by -5' },
  { words: ['move'], title: 'move', body: 'Moves an element. `that coin` means the coin involved in the current `when ... touches` or click.',
    code: 'move hero right 5 pixels\nmove that coin up 20 pixels' },
  { words: ['if', 'but', 'anything', 'else', 'then'], title: 'if / but if / anything else',
    body: 'Join conditions with `and` / `or` (`and` is checked first) and flip one with `not`. Conditions can use `<  >  =  <=  >=  !=`, `is`, `is not`, `is a number`, `is not a number`, `is a color`, `is not a color`, `contains letters`, and `a is touching b`.\n\nEnd with `end if`.',
    code: 'if age is not a number, then do:\n    say "Numbers only!"\nbut if age < 13, then do:\n    say "Hi kid"\nanything else do:\n    say "Hello"\nend if' },
  { words: ['repeat', 'times'], title: 'repeat', body: 'Repeats a whole number of times. Ends with `end repeat`.', code: 'repeat 3 times:\n    say "Tick"\nend repeat' },
  { words: ['forever'], title: 'forever', body: 'Loops until `stop` runs. Ends with `end forever`.', code: 'forever:\n    say "Again"\n    stop\nend forever' },
  { words: ['long', 'as'], title: 'as long as', body: 'Loops while the condition is true. Ends with `end while`.', code: 'as long as i < 3, do:\n    change i by 1\nend while' },
  { words: ['until'], title: 'until', body: 'Loops until the condition becomes true. Ends with `end while`.', code: 'until i = 3, do:\n    change i by 1\nend while' },
  { words: ['for', 'each'], title: 'for each', body: 'Goes through every item in a list. Ends with `end for each`.', code: 'for each n in scores, do:\n    say n\nend for each' },
  { words: ['always'], title: 'always', body: 'Runs its block every frame while the display is open. Ends with `end always`.', code: 'always, do:\n    change tick by 1\nend always' },
  { words: ['instruction', 'definition', 'perform', 'run'], title: 'instruction / run',
    body: 'Define your own reusable block, then call it. Both `instruction to` and `definition of` close with `end instruction`. Add `using a and b` to give it inputs, and `give back` to return a value. Inputs belong to the call; every other variable is shared. Call it by name: `greet with "Sam"` (or just `greet` if it has no inputs); the older `run greet using "Sam"` works too. To run a whole Crim+ file instead: `run file "ex1.crim" into result`.',
    code: 'instruction to greet using who:\n    say "Hi, ", then who\nend instruction\n\ngreet with "Sam"' },
  { words: ['give'], title: 'give back', body: 'Returns a value from an instruction, so a call like `double with 4` can be used as a value.', code: 'give back n * 2' },
  { words: ['stop'], title: 'stop', body: 'On its own, leaves the nearest loop. With a name (`stop fire`) it stops a particle stream.' },
  { words: ['slide'], title: 'slide', body: 'Animates x, y, opacity or rotation to a value over some seconds. `with` picks the style (default linear).', code: 'slide hero to x 600 and y 200 over 2 seconds with bounce\nslide ghost to opacity 0 over 1 second' },
  { words: ['burst'], title: 'burst', body: 'Fires off one puff of particles, `amount` of them. Where: a thing\'s name (its middle), a spot like `center`, or two numbers (they can be variables or sums).',
    code: 'burst sparks at hero\nburst sparks at center\nburst sparks at x of hero and y of hero' },
  { words: ['stream'], title: 'stream', body: 'Keeps making particles (`rate` per second) from a thing, following it as it moves. Stop it with `stop name`.',
    code: 'stream fire from hero\nstop fire' },
  { words: ['particles'], title: 'particles', body: KIND_DOCS.particles,
    code: 'sparks is particles, details are:\n    colors are orange, gold\n    amount is 30\n    speed is 80 to 200\n    lifetime is 0.5 to 1 seconds\n    gravity is 200\n    fade out\nend sparks details\n\nburst sparks at hero' },
  { words: ['when', 'pressed', 'held', 'touches', 'clicked'], title: 'when',
    body: 'Event handlers. Keys can be `held` (every frame) or `pressed` (once). Combine keys with `or` / `and`: `when left arrow is held or a is held, do:`. Ends with `end when`.\n\n`when clicked, do:` goes inside an element\'s details (last thing before `end name details`).',
    code: 'when right arrow is held, do:\n    move hero right 5 pixels\nend when\n\nwhen hero touches coin, do:\n    change score by 1\nend when' },
  { words: ['display'], title: 'display', body: 'Shows an element or a group, or sets the window size and background. Needs `open display` first. `display width` and `display height` also work as values.',
    code: 'display width is 640\ndisplay background is "#14101c"\nopen display\ndisplay hero' },
  { words: ['open'], title: 'open display', body: 'Opens the game window. Put it after your window settings.' },
  { words: ['use', 'uses', 'script'], title: 'use', body: 'Turns on modules: `display`, `sound`, `time`, `random`, or any module you installed with rose (`rose download name`). A module can bring instructions, shapes, lists and variables. Several at once: `use display, sound and time`. The older `this script uses: display` still works.', code: 'use display, sound and time' },
  { words: ['make', 'copies', 'copy'], title: 'make … copies of', body: 'Clones an element.', code: 'make 5 copies of coin' },
  { words: ['wait', 'seconds'], title: 'wait', body: 'Pauses the program. The time can be a number, a variable or a sum.', code: 'wait 0.5 seconds\nwait delay seconds' },
  { words: ['play', 'loop'], title: 'play / loop', body: 'Plays a sound element by name, or a sound file. Needs `this script uses: sound`.',
    code: 'play boing\nplay "hit.wav"\nloop "music.wav" 3 times' },
  { words: ['stalk'], title: 'stalk', body: 'Follows another element, a moment behind it.', code: 'stalk ghost towards hero with 0.5 delay' },
  { words: ['orbit'], title: 'orbit', body: 'Circles around another element.', code: 'orbit moon around planet' },
  { words: ['patrol'], title: 'patrol', body: 'Walks back and forth.', code: 'patrol guard from left to right' },
  { words: ['random', 'between'], title: 'random number between', body: 'A random whole number, inclusive. Both ends can be numbers, variables or sums.', code: 'set roll to random number between 1 and 6\nset pick to random number between 0 and length of names - 1' },
  { words: ['sqrt', '3rt', 'sin', 'cos', 'tan'], title: 'math functions', body: '`sqrt`, `3rt` (cube root), `sin`, `cos`, `tan` (angles are in degrees).', code: 'set root to sqrt 16' },
  { words: ['texture'], title: 'change texture of', body: 'Swaps an element\'s picture.', code: 'change texture of hero from "a.png" to "b.png"' },
  { words: ['details'], title: 'details are:', body: 'Starts the description of an element. Closes with `end name details`.',
    code: 'hero is shape, details are:\n    shape is 4 sides\n    color is blue\nend hero details' },
  { words: ['using'], title: 'using', body: 'Gives an instruction its inputs, and passes values when you call it. Inputs are separated by `and` or a comma. A call that gives a value back can be used like any value.',
    code: 'instruction to add using a and b:\n    give back a + b\nend instruction\n\nset total to run add using 2 and 3\nsay run add using total and 10' },
  { words: ['add'], title: 'add', body: 'Adds to the end of a list, or (with `to file`) a line to a text file, or (with `to group`) an element to a group.', code: 'add 5 to scores\nadd "Sam wins" to file "log.txt"\nadd boss to group enemies' },
  { words: ['remove'], title: 'remove', body: 'Removes a list item, either by its number (the first is 0) or by its value. `remove thing from group team` takes an element out of a group.', code: 'remove item 0 from scores\nremove "pear" from fruits' },
  { words: ['empty'], title: 'empty', body: 'Removes everything from a list.', code: 'empty scores' },
  { words: ['sort'], title: 'sort', body: 'Sorts a list: numbers by value, text A to Z.', code: 'sort scores' },
  { words: ['write', 'read', 'delete', 'file', 'lines'], title: 'files',
    body: 'Read and write text files in your program\'s folder (they can\'t go outside it). In a packaged .exe, saved files go to your user folder so they stay between runs.',
    code: 'write "hello" to file "a.txt"\nadd "next line" to file "a.txt"\nread file "a.txt" into text\nread lines of file "a.txt" into rows\nif file "a.txt" exists, then do:\n    delete file "a.txt"\nend if' },
  { words: ['create', 'folder'], title: 'create folder',
    body: 'Makes a folder inside your program\'s folder, and any folders above it. It is fine if the folder already exists. Folders can\'t go outside the program\'s folder, the same rule as files.',
    code: 'create folder "exercises/one"\nwrite "say 40 + 2" to file "exercises/one/start.crim"' },
  { words: ['level', 'build', 'cdsl', 'tile', 'ground'], title: 'level files (CDSL)',
    body: 'Load a `.cdsl` file with `read file "level.cdsl"` (or `into mylevel`). Describe a level in it, then build it from your own elements. Every name in the file (`spike`, `block`...) must be described in your program (`spike is shape, details are:`). In the file, `x` counts cells to the right and `y` counts cells up from the ground (`y = 0` sits on the ground). `build level` options: `tile size`, `ground` (the ground line, pixels from the top) and `start` (pixels from the left). `move level` scrolls everything built from that level. A `.cdsl` file can also hold data (nested `key: value` sections and `- items`): load it with `read file "settings.cdsl"`, then read it like any other `of`: `name of player of settings`, `stars of item 0 of levels of settings` (`item 0` is the first), and `for each level in levels of settings, do:`. A line can end with `rotated 90 degrees` (`spike at (3, 0) rotated 180 degrees`, or on a `multiple` line). Blocks and slabs can only turn in multiples of 90. Touching works as usual: `when hero touches spike`.',
    code: 'read file "level.cdsl" into mylevel\nbuild level mylevel, tile size is 40 pixels, ground is 550 pixels from top\nalways, do:\n    move level mylevel left 5 pixels\nend always' },
  { words: ['length', 'uppercase', 'lowercase', 'trim'], title: 'text tools', body: '`length of` works on text and lists. `trim of` removes spaces at both ends.', code: 'say length of name\nsay uppercase of name\nif length of password < 8, then do:' },
  { words: ['split', 'join'], title: 'split / join', body: '`split` turns text into a list, `join` turns a list into text.', code: 'set words to split "a b c" by " "\nsay join words with ", "' },
  { words: ['item'], title: 'random item from', body: 'Picks a random item from a list.', code: 'say random item from fruits' },
  { words: ['contains', 'starts', 'ends', 'exists', 'exist'], title: 'text and file conditions',
    body: '`contains`, `does not contain`, `starts with`, `ends with` work on text (ignoring capital letters) and lists. `file "x" exists` checks for a file.',
    code: 'if name contains "sam", then do:\nif line starts with "/", then do:\nif file "save.txt" exists, then do:' },
  { words: ['and', 'or', 'not'], title: 'and / or / not', body: 'Join conditions. `and` is checked before `or`, and `not` flips one condition.',
    code: 'if age > 12 and age < 20, then do:\nif key is "q" or key is "quit", then do:\nif not name contains "x", then do:' },
  { words: ['every', 'after'], title: 'every / after (timers)', body: '`every` repeats a block on a timer, `after` runs it once. The time can be a number or a variable. They need an open display, and end with `end every` / `end after`.',
    code: 'every 2 seconds, do:\n    change score by 1\nend every\n\nafter 10 seconds, do:\n    say "time!"\nend after' },
  { words: ['mod'], title: 'remainder', body: '`%` or `mod` gives the remainder of a division. Handy for "every 3rd" and even/odd.', code: 'if n mod 2 = 0, then do:\n    say "even"\nend if' },
  { words: ['abs', 'round', 'floor', 'ceil'], title: 'abs / round / floor / ceil',
    body: 'Each one applies to the next value only, so use parentheses for more: `round (x / 2)`.', code: 'say round 2.5\nset half to floor (total / 2)' },
  { words: ['sum', 'average', 'smallest', 'largest'], title: 'sum / average / smallest / largest',
    body: 'Work on a list, or on values joined with `and`. They must be the whole value, like `set top to largest of a and b`.', code: 'say sum of scores\nset best to largest of a and b and c' },
  { words: ['group', 'groups', 'called', 'hide', 'show'], title: 'groups',
    body: 'A group is a name for several elements, so you can handle them together. Put them in with `put ... into a group called "name"` (the name is in quotes only here), then `add ... to group`, `remove ... from group`, `display group`, `hide group`, `show group` and `change color of group to ...`. `hide all shapes` / `show all shapes` affect every shape. Hiding sets opacity to 0%, showing sets it to 100%.',
    code: 'put enemy1, enemy2 into a group called "enemies"\nadd boss to group enemies\ndisplay enemies\nhide enemies\nchange color of enemies to red\nremove boss from group enemies\nhide all shapes' },
  { words: ['hitbox'], title: 'hitbox', body: 'Inside a shape\'s details: the size of the part that counts when checking `touches`. It can only make the shape\'s touch area smaller.', code: 'hitbox is 30 by 30 pixels' },
  { words: ['rotation', 'rotated', 'degrees', 'degree'], title: 'rotation', body: 'Turns a shape, in degrees. Describe it in the shape\'s details, or change it later with `set rotation of`. Touching follows the rotation. In level files, add `rotated 90 degrees` to a line.', code: 'rotation is 45 degrees\nset rotation of hero to 90 degrees\nspike at (3, 0) rotated 180 degrees' },
  { words: ['pixels', 'pixel', 'px'], title: 'pixels', body: 'A size or distance in screen pixels.' },
];
const POSITION_DOC = { title: 'x of / y of', body: 'Where something is, in pixels from the top-left of the window. Also `width`, `height`, `left`, `top`, `right`, `bottom` and `opacity` of. Set a position with `set x of hero to 100`.',
  code: 'if x of hero > 600, then do:\n    set x of hero to 0\nend if' };
const KEYWORD_INDEX = new Map();
for (const d of KEYWORD_DOCS) for (const w of d.words) if (!KEYWORD_INDEX.has(w)) KEYWORD_INDEX.set(w, d);
const EXPR_STARTERS = /^\s*(?:say|set|change|(?:but )?if|as long as|until|repeat|give back|move|wait|make|when)\b|,\s*then\s/;

// ------------------------------------------------------------------------ helpers

function commentStart(text) {
  let q = false;
  for (let i = 0; i < text.length; i++) {
    if (text[i] === '"') q = !q;
    else if (text[i] === '#' && !q) return i;
  }
  return -1;
}
function strip(text) {
  const c = commentStart(text);
  return (c >= 0 ? text.slice(0, c) : text).trim();
}
const insideString = (prefix) => (prefix.match(/"/g) || []).length % 2 === 1;

const DECL = /^(\w+)\s+is\s+(text|image|shape|list|grid|character|sound|particles)\s*,\s*details are\s*:?$/;
const END_NAMED = /^end\s+(\w+)\s+(?:details|definition)$/;
const END_ANY = /^end\s+(if|repeat|forever|while|always|when|for each|definition|instruction|every|after)$/;

const DEFINE = /^(?:definition of|instruction to)\s+(\w+)(?:\s+using\s+(.+?))?\s*(?:is)?\s*:?$/;

function openerType(text) {
  if (/^if\s/.test(text)) return 'if';
  if (/^repeat\b/.test(text)) return 'repeat';
  if (/^forever\s*:?$/.test(text)) return 'forever';
  if (/^(?:as long as|until)\s/.test(text)) return 'while';
  if (/^always\b/.test(text)) return 'always';
  if (/^for each\s/.test(text)) return 'for each';
  if (/^when\s/.test(text) && /\b(?:is\s+(?:pressed|held)|touches)\b/.test(text)) return 'when';
  const t = /^(every|after)\s.*\bdo:?$/.exec(text);
  if (t) return t[1];
  return null;
}

function analyze(doc, stopLine) {
  const info = { elements: new Map(), instructions: new Map(), variables: new Map(), params: new Map(), groups: new Map(), stack: [] };
  const stack = [];
  const addVar = (name, i, text, how) => {
    if (!info.variables.has(name)) {
      const col = Math.max(0, doc.lineAt(i).text.indexOf(name));
      info.variables.set(name, { line: i, col, how: how || text });
    }
  };
  for (let i = 0; i < doc.lineCount; i++) {
    if (i === stopLine) info.stack = stack.map((s) => ({ ...s }));
    const raw = doc.lineAt(i).text;
    const text = strip(raw);
    if (!text) continue;
    let m;
    if ((m = END_NAMED.exec(text))) {
      const top = stack[stack.length - 1];
      if (top && top.type === 'element' && top.name === m[1]) {
        top.ref.endLine = i;
        stack.pop();
      }
      continue;
    }
    if ((m = END_ANY.exec(text))) {
      const top = stack.pop();
      if (top && top.ref) top.ref.endLine = i;
      continue;
    }
    if ((m = DECL.exec(text))) {
      const ref = { name: m[1], kind: m[2], line: i, col: raw.indexOf(m[1]), endLine: null, props: new Set(), lines: [] };
      info.elements.set(m[1], ref);
      stack.push({ type: 'element', name: m[1], kind: m[2], ref, hasClick: false });
      continue;
    }
    const top = stack[stack.length - 1];
    if (top && top.type === 'element') {
      top.ref.lines.push(text);
      if (/^when\s+clicked\b/.test(text)) { top.hasClick = true; continue; }
      if (top.kind === 'character') {
        const d = /^(\w+)\s+(?:is|says|are)\s+/.exec(text);
        if (d) top.ref.props.add(d[1]);
        continue;
      }
    }
    if ((m = /^put\s+(.+?)\s+into\s+a\s+group\s+called\s+"(\w+)"$/.exec(text)) && !info.groups.has(m[2])) {
      info.groups.set(m[2], { name: m[2], line: i, col: Math.max(0, raw.indexOf('"' + m[2] + '"') + 1), members: m[1].split(/\s*,\s*/) });
    }
    if ((m = DEFINE.exec(text))) {
      const params = m[2] ? m[2].split(/\s*,\s*|\s+and\s+/).map((x) => x.trim()).filter(Boolean) : [];
      const ref = { name: m[1], line: i, col: raw.indexOf(m[1]), endLine: null, params };
      info.instructions.set(m[1], ref);
      params.forEach((p) => info.params.set(p, ref));
      stack.push({ type: 'instruction', ref });
      continue;
    }
    const opener = openerType(text);
    if (opener) stack.push({ type: opener });
    if ((m = /^read\s+(?:lines of\s+)?file\s+.+?\s+into\s+(\w+)$/.exec(text))) addVar(m[1], i, text);
    if ((m = /^read\s+level\s+(?:file\s+)?.+?\s+into\s+(\w+)$/.exec(text))) addVar(m[1], i, text);
    if ((m = /^read\s+file\s+"([^"]*\.cdsl)"$/i.exec(text))) {
      // no 'into': the variable is named by the file's own 'info of NAME:' line
      try {
        const body = require('fs').readFileSync(require('path').join(require('path').dirname(doc.uri.fsPath), m[1]), 'utf8');
        const h = /^\s*info\s+of\s+(\w+)\s*:/im.exec(body);
        if (h) addVar(h[1], i, text, text + '   (named by the file)');
      } catch (e) { /* file not found: nothing to add */ }
    }

    if ((m = /^set\s+(\w+)(?:\[.+?\])?\s+to\b/.exec(text)) && m[1] !== 'opacity') addVar(m[1], i, text);
    if ((m = /store input in\s+(\w+)/.exec(text))) addVar(m[1], i, text);
    else if (/and wait for input/.test(text)) addVar('input', i, text);
    if ((m = /^for each\s+(\w+)\s+in\b/.exec(text))) addVar(m[1], i, text);
  }
  if (stopLine === undefined || stopLine >= doc.lineCount) info.stack = stack.map((s) => ({ ...s }));
  return info;
}

const nameKind = (el) => (el.kind === 'list' || el.kind === 'character' ? K.Variable : K.Class);
const displayable = (el) => !['list', 'character', 'sound', 'particles'].includes(el.kind);

// ------------------------------------------------------------------- completions

function provideCompletionItems(doc, pos) {
  const line = doc.lineAt(pos.line).text;
  const prefix = line.slice(0, pos.character);
  if (commentStart(prefix) >= 0 || insideString(prefix)) return [];
  const info = analyze(doc, pos.line);
  const indent = prefix.length - prefix.trimStart().length;
  const top = info.stack[info.stack.length - 1];
  const out = [];

  let moduleInfo;
  const mods = () => (moduleInfo = moduleInfo || moduleProvides(doc));
  const rangeFor = (partial) => new Range(pos.line, pos.character - partial.length, pos.line, pos.character);
  const add = (label, kind, partial, opts = {}) => {
    const it = new CompletionItem(label, kind);
    it.range = rangeFor(partial);
    if (opts.snippet) it.insertText = new SnippetString(opts.snippet);
    else if (opts.insert !== undefined) it.insertText = opts.insert;
    if (opts.detail) it.detail = opts.detail;
    if (opts.doc) it.documentation = new MarkdownString(opts.doc);
    if (opts.sort) it.sortText = opts.sort;
    if (opts.filter) it.filterText = opts.filter;
    out.push(it);
  };
  const list = (values, kind, partial, opts = {}) => values.forEach((v) => add(v, kind, partial, opts));
  const names = (filter, partial, extra = {}) => {
    for (const el of info.elements.values()) if (filter(el)) add(el.name, nameKind(el), partial, { detail: `${el.kind} element`, doc: KIND_DOCS[el.kind], ...extra });
    for (const el of mods().elements.values()) if (filter(el)) add(el.name, nameKind(el), partial, { detail: `${el.kind} element (module ${el.module})`, doc: KIND_DOCS[el.kind], ...extra });
  };
  const variables = (partial) => {
    for (const [name, v] of info.variables) add(name, K.Variable, partial, { detail: 'variable', doc: '`' + strip(doc.lineAt(v.line).text) + '`' });
    for (const el of info.elements.values()) if (el.kind === 'list' || el.kind === 'character') add(el.name, K.Variable, partial, { detail: `${el.kind}`, doc: KIND_DOCS[el.kind] });
    for (const v of mods().variables.values()) add(v.name, K.Variable, partial, { detail: `variable (module ${v.module})` });
    for (const el of mods().elements.values()) if (el.kind === 'list' || el.kind === 'character') add(el.name, K.Variable, partial, { detail: `${el.kind} (module ${el.module})`, doc: KIND_DOCS[el.kind] });
  };
  const expressions = (partial) => {
    variables(partial);
    for (const [f, d] of FUNCTIONS) add(f, K.Function, partial, { detail: 'math', doc: d });
    add('random number between', K.Function, partial, { snippet: 'random number between ${1:1} and ${2:6}', detail: 'random', doc: 'A random whole number.' });
    for (const f of ['abs', 'round', 'floor', 'ceil']) add(f, K.Function, partial, { detail: 'math', doc: 'Applies to the next value. Use parentheses for more: `round (x / 2)`.' });
    for (const f of ['sum of', 'average of', 'smallest of', 'largest of']) add(f, K.Function, partial, { detail: 'math', doc: 'Works on a list, or values joined with `and`.' });
    add('display width', K.Property, partial, { detail: 'window size' });
    add('display height', K.Property, partial, { detail: 'window size' });
    for (const el of info.elements.values()) {
      if (!displayable(el)) continue;
      for (const prop of ['x', 'y']) add(`${prop} of ${el.name}`, K.Property, partial, { detail: 'position in pixels', doc: 'From the top-left of the window.' });
    }
    for (const f of ['length of', 'uppercase of', 'lowercase of', 'trim of']) add(f, K.Function, partial, { detail: 'text tool', doc: 'Works on text (`length of` also on lists).' });
    add('split', K.Function, partial, { snippet: 'split ${1:text} by ${2:","}', detail: 'text tool', doc: 'Turn text into a list.' });
    add('join', K.Function, partial, { snippet: 'join ${1:list} with ${2:", "}', detail: 'text tool', doc: 'Turn a list into text.' });
    add('item N of', K.Function, partial, { snippet: 'item ${1:0} of ${2:list}', detail: 'list tool', doc: 'One item of a list (the first is 0), like `item 0 of tags of settings`.' });
    add('random item from', K.Function, partial, { snippet: 'random item from ${1:list}', detail: 'list tool', doc: 'Pick a random item from a list.' });
    for (const ins of [...info.instructions.values(), ...mods().instructions.values()]) {
      const args = ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and ');
      add(ins.name, K.Function, partial, { snippet: ins.name + (args ? ' with ' + args : ''), detail: ins.module ? `instruction (module ${ins.module})` : 'instruction', doc: 'Gives back a value if the instruction uses `give back`. ' + (args ? 'Write the inputs after `with`.' : 'It needs no inputs, so the name alone is enough.') });
    }
    for (const ins of info.instructions.values()) {
      const args = ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and ');
      add(`run ${ins.name}`, K.Function, partial, { snippet: `run ${ins.name}${args ? ' using ' + args : ''}`, detail: 'call an instruction', doc: 'Gives back a value if the instruction uses `give back`.' });
    }
    for (const ins of mods().instructions.values()) {
      const args = ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and ');
      add(`run ${ins.name}`, K.Function, partial, { snippet: `run ${ins.name}${args ? ' using ' + args : ''}`, detail: `instruction (module ${ins.module})`, doc: 'Gives back a value if the instruction uses `give back`.' });
    }
  };
  const m = (re) => re.exec(prefix);
  let r;

  // ---- values after "something is"
  if ((r = m(/^\s*hitbox\s+is\s+(\w*)$/))) { add('W by H pixels', K.Snippet, r[1], { snippet: '${1:30} by ${2:30} pixels', filter: r[1] + ' by pixels', doc: DETAIL_DOCS.hitbox }); return out; }
  if ((r = m(/^\s*position\s+from\s+(?:the\s+)?(\w*)$/))) {
    for (const side of ['left', 'right', 'top', 'bottom']) add(side, K.Constant, r[1], { snippet: `${side} is \${1:100} pixels`, doc: 'Set the distance from the ' + side + ' only.' });
    return out;
  }
  if ((r = m(/^\s*position\s+is\s+.*\bfrom\s+(\w*)$/))) { list(['left', 'right', 'top', 'bottom'], K.Constant, r[1]); return out; }
  if ((r = m(/^\s*position\s+is\s+(?:at\s+)?([\w -]*)$/))) {
    list(POSITIONS, K.Constant, r[1]);
    add('exact: N pixels from left, N pixels from top', K.Snippet, r[1], { snippet: '${1:200} pixels from ${2|left,right|}, ${3:100} pixels from ${4|top,bottom|}', filter: r[1] + ' pixels exact from', sort: '9_exact', doc: 'Place it an exact distance from two edges.' });
    return out;
  }
  if ((r = m(/^\s*(?:color\s+(?:is|says)|display\s+background\s+is)\s+(\w*)$/))) { list(COLORS, K.Color, r[1]); return out; }
  if ((r = m(/^\s*shape\s+is\s+([\w ]*)$/))) { list(SHAPES, K.Constant, r[1]); return out; }
  if ((r = m(/^\s*font\s+is\s+("?)([\w ]*)$/))) {
    FONTS.forEach((f) => { const it = new CompletionItem(f, K.Constant); it.range = rangeFor(r[1] + r[2]); it.insertText = `"${f}"`; it.filterText = r[1] + f; out.push(it); });
    return out;
  }
  if ((r = m(/\btimezone being\s+([\w ]*)$/))) { list(TIMEZONES, K.Constant, r[1]); return out; }
  if ((r = m(/^\s*text\s+is\s+time\b.*\|\s*([\w ]*)$/)) && !/\bbeing\b/.test(prefix.split('|').pop())) {
    add('with timezone being', K.Keyword, r[1], { snippet: 'with timezone being ${1|Eastern,Central,Mountain,Pacific,UTC,London,Paris,Tokyo|}' });
    add('and include: milliseconds', K.Keyword, r[1], { insert: 'and include: milliseconds' });
    return out;
  }
  if ((r = m(/^\s*color\s+(?:is|says)\s+.*\|\s*([\w ]*)$/)) && !/\bbeing\b/.test(prefix.split('|').pop())) { add('with opacity being', K.Keyword, r[1], { snippet: 'with opacity being ${1:50}%' }); return out; }
  if ((r = m(/^\s*text\s+(?:is|says)\s+(\w*)$/))) {
    add('time', K.Constant, r[1], { detail: 'current time', doc: 'Shows a live clock. Needs `this script uses: time`.' });
    expressions(r[1]);
    return out;
  }
  if ((r = m(/^\s*(?:this script uses:\s*|use\s+)(?:\w+\s*(?:,\s*and\s+|,|\s+and\s+)\s*)*(\w*)$/))) {
    const listed = new Set(prefix.replace(/^\s*(?:this script uses:|use)\s*/, '').split(/[\s,]+/).filter((w) => w && w !== 'and'));
    listed.delete(r[1]);
    Object.entries(MODULES).forEach(([k, d]) => { if (!listed.has(k)) add(k, K.Module, r[1], { doc: d, detail: 'built-in module' }); });
    installedRoseModules(doc).forEach((k) => {
      if (listed.has(k)) return;
      const hasPython = ((readRoseModule(doc, k) || {}).python || []).length > 0;
      add(k, K.Module, r[1], { doc: hasPython ? 'A module you installed with rose. It includes Python (CrimCobra), which you approve once.' : 'A module you installed with rose.', detail: hasPython ? 'rose module (Python)' : 'rose module' });
    });
    return out;
  }
  if ((r = m(/^\s*(?:this script uses:\s*|use\s+)\w+(?:\s*(?:,\s*and\s+|,|\s+and\s+)\s*\w+)*\s+(\w*)$/))) {
    add('and', K.Keyword, r[1], { insert: 'and ', detail: 'one more module' });
    return out;
  }

  // ---- when ...
  if ((r = m(/^\s*when\s+\w+\s+touches\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*when\s+(\w+)\s+(\w*)$/)) && info.elements.has(r[1])) { add('touches', K.Keyword, r[2]); return out; }
  if ((r = m(/^\s*when\s+[\w ]+?\s+is\s+(\w*)$/))) { list(['held', 'pressed'], K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*when\s+([\w ]*)$/))) {
    KEYS.forEach((k) => add(k, K.Constant, r[1], { snippet: `${k} is \${1|held,pressed|}, do:\n\t$0\nend when`, detail: 'key' }));
    names(displayable, r[1], { snippet: undefined, insert: undefined });
    if (top && top.type === 'element') add('clicked', K.Keyword, r[1], { insert: 'clicked, do:', detail: 'inside an element' });
    return out;
  }

  // ---- actions that take names
  if ((r = m(/^\s*move\s+(that\s+)?(\w*)$/))) {
    names(displayable, r[2]);
    if (!r[1]) add('that', K.Keyword, r[2], { detail: 'in a when block', insert: 'that ' });
    return out;
  }
  if ((r = m(/^\s*move\s+(?:that\s+)?\w+\s+(\w*)$/))) {
    DIRECTIONS.forEach((d) => add(d, K.Constant, r[1], { snippet: `${d} \${1:5} pixels` }));
    return out;
  }
  if ((r = m(/^\s*patrol\s+\w+\s+from\s+\w+\s+to\s+(\w*)$/)) || (r = m(/^\s*patrol\s+\w+\s+from\s+(\w*)$/))) { list(DIRECTIONS, K.Constant, r[1]); return out; }
  if ((r = m(/^\s*patrol\s+\w+\s+(\w*)$/))) { add('from', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*patrol\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*stalk\s+\w+\s+towards\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*stalk\s+\w+\s+(\w*)$/))) { add('towards', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*stalk\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*orbit\s+\w+\s+around\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*orbit\s+\w+\s+(\w*)$/))) { add('around', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*orbit\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*make\s+.+?\s+cop(?:y|ies)\s+of\s+(\w*)$/))) { names(displayable, r[1]); return out; }
  if ((r = m(/^\s*make\s+[\w.]+\s+(\w*)$/))) { add('copies of', K.Keyword, r[1]); return out; }
  if (/^\s*put\s/.test(prefix) && !/\binto\b/.test(prefix)) {
    if ((r = m(/^\s*put\s+.+?\w\s+(\w*)$/))) { add('into a group called', K.Keyword, r[1], { snippet: 'into a group called "${1:group}"' }); return out; }
    if ((r = m(/^\s*put\s+(?:.*,\s*)?(\w*)$/))) { names(displayable, r[1]); return out; }
  }
  if ((r = m(/^\s*(?:hide|show)\s+(\w*)$/))) {
    for (const g of info.groups.values()) add(g.name, K.Class, r[1], { detail: 'group', doc: 'Members: ' + g.members.join(', ') });
    add('all shapes', K.Keyword, r[1], { doc: 'Every shape element.' });
    return out;
  }
  if ((r = m(/^\s*display\s+(\w*)$/))) {
    names(displayable, r[1]);
    for (const g of info.groups.values()) add(g.name, K.Class, r[1], { detail: 'group', doc: 'Members: ' + g.members.join(', ') });
    ['width is', 'height is', 'background is'].forEach((k) => add(k, K.Property, r[1]));
    return out;
  }
  if ((r = m(/\b(?:run|perform)\s+(\w+)\s+(\w*)$/)) && (info.instructions.has(r[1]) || mods().instructions.has(r[1])) && (info.instructions.get(r[1]) || mods().instructions.get(r[1])).params.length) {
    const ins = info.instructions.get(r[1]) || mods().instructions.get(r[1]);
    add('using', K.Keyword, r[2], { snippet: 'using ' + ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and '), detail: ins.params.join(', ') });
    return out;
  }
  if ((r = m(/^\s*(?:run|perform)\s+(\w*)$/))) {
    for (const ins of info.instructions.values()) {
      const args = ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and ');
      add(ins.name, K.Function, r[1], { snippet: ins.name + (args ? ' using ' + args : ''), detail: ins.params.length ? `instruction (using ${ins.params.join(', ')})` : 'instruction', doc: '`instruction to ' + ins.name + '`' });
    }
    for (const ins of mods().instructions.values()) {
      const args = ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and ');
      add(ins.name, K.Function, r[1], { snippet: ins.name + (args ? ' using ' + args : ''), detail: `instruction (module ${ins.module}${ins.params.length ? ', using ' + ins.params.join(', ') : ''})`, doc: '`instruction to ' + ins.name + '` from the module ' + ins.module });
    }
    return out;
  }
  if ((r = m(/^\s*play\s+(\w*)$/))) { names((e) => e.kind === 'sound', r[1]); return out; }
  if ((r = m(/^\s*set\s+color\s+of\s+(?:that\s+)?\w+\s+to\s+(\w*)$/))) { list(COLORS, K.Color, r[1]); return out; }
  if ((r = m(/^\s*set\s+shape\s+of\s+(?:that\s+)?\w+\s+to\s+([\w ]*)$/))) { list(SHAPES, K.Constant, r[1]); return out; }
  if ((r = m(/^\s*set\s+rotation\s+of\s+(?:that\s+)?\w+\s+to\s+(\w*)$/))) { return out; }
  if ((r = m(/^\s*set\s+(?:opacity|x|y|width|height|color|shape|rotation)\s+of\s+(?:that\s+)?\w+\s+(\w*)$/))) { add('to', K.Keyword, r[1], { snippet: 'to ${1:50}' }); return out; }
  if ((r = m(/^\s*set\s+(?:opacity|x|y|width|height|color|shape|rotation)\s+of\s+(that\s+)?(\w*)$/))) {
    names(displayable, r[2]);
    if (!r[1]) add('that', K.Keyword, r[2], { insert: 'that ' });
    return out;
  }
  if ((r = m(/^\s*set\s+(?:opacity|x|y|width|height|color|shape|rotation)\s+(\w*)$/))) { add('of', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*set\s+(\w+)(?:\[.*\])?\s+(\w*)$/))) { add('to', K.Keyword, r[2]); return out; }
  if ((r = m(/^\s*set\s+(\w*)$/))) {
    variables(r[1]);
    add('opacity of', K.Keyword, r[1], { snippet: 'opacity of ${1:thing} to ${2:50}' });
    add('x of', K.Keyword, r[1], { snippet: 'x of ${1:thing} to ${2:100}' });
    add('y of', K.Keyword, r[1], { snippet: 'y of ${1:thing} to ${2:100}' });
    add('color of', K.Keyword, r[1], { snippet: 'color of ${1:thing} to ${2:red}' });
    add('shape of', K.Keyword, r[1], { snippet: 'shape of ${1:thing} to ${2:circle}' });
    add('rotation of', K.Keyword, r[1], { snippet: 'rotation of ${1:thing} to ${2:90} degrees' });
    return out;
  }
  if ((r = m(/^\s*change\s+color\s+of\s+\w+\s+to\s+(\w*)$/))) { list(COLORS, K.Color, r[1]); return out; }
  if ((r = m(/^\s*change\s+color\s+of\s+(\w+)\s+(\w*)$/))) { add('to', K.Keyword, r[2], { snippet: 'to ${1:red}' }); return out; }
  if ((r = m(/^\s*change\s+color\s+of\s+(\w*)$/))) {
    for (const g of info.groups.values()) add(g.name, K.Class, r[1], { detail: 'group', doc: 'Members: ' + g.members.join(', ') });
    names((e) => ['shape', 'text', 'grid'].includes(e.kind), r[1]);
    return out;
  }
  if ((r = m(/^\s*change\s+\w+\s+of\s+\w+\s+(\w*)$/))) { add('by', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*change\s+(\w+)\s+of\s+(\w*)$/))) { names((e) => e.kind === 'character', r[2]); return out; }
  if ((r = m(/^\s*change\s+(?:\w+)(?:\[.*\])?\s+(\w*)$/))) {
    add('by', K.Keyword, r[1], { snippet: 'by ${1:1}' });
    add('of', K.Keyword, r[1]);
    return out;
  }
  if ((r = m(/^\s*change\s+(\w*)$/))) {
    variables(r[1]);
    for (const el of info.elements.values()) if (el.kind === 'character') el.props.forEach((p) => add(p, K.Property, r[1], { detail: `property of ${el.name}` }));
    return out;
  }
  if ((r = m(/store input in\s+(\w*)$/))) { variables(r[1]); return out; }
  if ((r = m(/^\s*for each\s+\w+\s+in\s+(\w*)$/))) { names((e) => e.kind === 'list', r[1]); return out; }

  // ---- particles
  if ((r = m(/^\s*(?:burst|stream)\s+(\w*)$/))) { names((e) => e.kind === 'particles', r[1]); return out; }
  if ((r = m(/^\s*stop\s+(\w*)$/))) { names((e) => e.kind === 'particles', r[1]); return out; }
  if ((r = m(/^\s*burst\s+\w+\s+(\w*)$/))) { add('at', K.Keyword, r[1], { snippet: 'at ${1:hero}' }); return out; }
  if ((r = m(/^\s*stream\s+\w+\s+(\w*)$/))) { add('from', K.Keyword, r[1], { snippet: 'from ${1:hero}' }); return out; }
  if ((r = m(/^\s*(?:burst\s+\w+\s+at|stream\s+\w+\s+from)\s+(\w*)$/))) {
    names((e) => displayable(e), r[1]);
    list(POSITIONS, K.EnumMember, r[1], { detail: 'spot in the window' });
    return out;
  }
  if ((r = m(/^\s*direction\s+is\s+(\w*)$/))) { list(DIRECTIONS, K.EnumMember, r[1], { detail: 'particle direction' }); return out; }

  // ---- lists, files, text tools
  if ((r = m(/^\s*(?:(?:but )?if|as long as|until)\s+file\s+("[^"]*"|\w+)\s+(\w*)$/))) { list(['exists', 'does not exist'], K.Keyword, r[2]); return out; }
  if ((r = m(/^\s*add\s+.+?\s+to\s+group\s+(\w*)$/))) { for (const g of info.groups.values()) add(g.name, K.Class, r[1], { detail: 'group' }); return out; }
  if ((r = m(/^\s*add\s+.+?\s+to\s+(\w*)$/))) add('group', K.Keyword, r[1], { snippet: 'group ${1:name}', detail: 'add to a group' });
  if ((r = m(/^\s*add\s+.+?\s+to\s+(\w*)$/))) { names((e) => e.kind === 'list', r[1]); for (const [name] of info.variables) add(name, K.Variable, r[1], { detail: 'variable' }); add('file', K.Keyword, r[1], { snippet: 'file ${1:"notes.txt"}', detail: 'add a line to a file' }); return out; }
  if ((r = m(/^\s*remove\s+.+?\s+from\s+group\s+(\w*)$/))) { for (const g of info.groups.values()) add(g.name, K.Class, r[1], { detail: 'group' }); return out; }
  if ((r = m(/^\s*remove\s+.+?\s+from\s+(\w*)$/))) add('group', K.Keyword, r[1], { snippet: 'group ${1:name}', detail: 'remove from a group' });
  if ((r = m(/^\s*remove\s+.+?\s+from\s+(\w*)$/)) || (r = m(/^\s*(?:sort|empty)\s+(\w*)$/))) { names((e) => e.kind === 'list', r[1]); for (const [name] of info.variables) add(name, K.Variable, r[1], { detail: 'variable' }); return out; }
  if ((r = m(/^\s*read\s+(?:lines of\s+)?file\s+.+?\s+(\w*)$/))) { add('into', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*read\s+level\s+(?:file\s+)?.+?\s+(\w*)$/))) { add('into', K.Keyword, r[1]); return out; }
  if ((r = m(/\bjoin\s+\w+\s+(\w*)$/))) { add('with', K.Keyword, r[1]); return out; }
  if ((r = m(/\b(?:join|random item from)\s+(\w*)$/))) { names((e) => e.kind === 'list', r[1]); for (const [name] of info.variables) add(name, K.Variable, r[1], { detail: 'variable' }); return out; }
  if ((r = m(/\bsplit\s+.+?\s+(\w*)$/)) && !/\bby\b/.test(prefix)) { add('by', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*wait\s+\S.*?\s+(\w*)$/)) && !/\bseconds?\b/.test(prefix)) { add('seconds', K.Keyword, r[1]); return out; }

  if ((r = m(/^\s*(?:every|after)\s+.+?\s*seconds?\s*,?\s*(\w*)$/))) { add('do:', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*(?:every|after)\s+\S.*?\s+(\w*)$/)) && !/\bseconds?\b/.test(prefix)) { add('seconds', K.Keyword, r[1]); return out; }

  // ---- colors for say / text color
  if ((r = m(/^\s*text\s+color\s+is\s+(\w*)$/))) {
    list(COLORS, K.Color, r[1]);
    add('default', K.Constant, r[1], { doc: 'Back to the normal text color.' });
    for (const [name, v] of info.variables) add(name, K.Variable, r[1], { detail: 'variable holding a color', doc: '`' + strip(doc.lineAt(v.line).text) + '`' });
    return out;
  }
  if ((r = m(/^\s*say\s+.+?\s+in\s+(\w*)$/))) { list(COLORS, K.Color, r[1]); return out; }
  if (/^\s*say\s/.test(prefix) && !/,\s*then\s+\w*$/.test(prefix) && (r = m(/^\s*say\s+.*?[\w"]\s+(\w*)$/))) {
    const hasColor = /\s+in\s+(?:"#[0-9A-Fa-f]{6}"|[A-Za-z]+)\s+\w*$/.test(prefix);
    const hasWait = /and wait for input/.test(prefix);
    if (!hasColor && !hasWait) add('in', K.Keyword, r[1], { snippet: 'in ${1|red,green,blue,yellow,orange,pink,cyan,magenta,white,gray,purple,gold|}', detail: 'color', doc: 'Print this line in a color.' });
    if (!hasWait) add('and wait for input', K.Keyword, r[1], { snippet: 'and wait for input, store input in ${1:answer}', doc: 'Ask a question and store the answer.' });
    if (out.length) return out;
  }

  // ---- and / or after a complete comparison, and new conditions after them
  if ((r = m(/^\s*(?:(?:but )?if|as long as|until)\s+.*\b(?:and|or|not)\s+(\w*)$/))) {
    expressions(r[1]);
    return out;
  }
  if ((r = m(/^\s*(?:(?:but )?if|as long as|until)\s+.+?\s+(?:is not a number|is a number|is not a color|is a color|is not|is|<=|>=|!=|<|>|=|contains|does not contain|starts with|ends with)\s+(?:"[^"]*"|[^\s,]+)\s+(\w*)$/))) {
    list(['and', 'or'], K.Keyword, r[1]);
    return out;
  }

  // ---- conditions and "then do"
  if ((r = m(/^\s*(?:(?:but )?if|as long as|until)\s+(?:that\s+)?[\w[\]]+\s+([\w ]*)$/))) {
    ['is', 'is not', 'is a number', 'is not a number', 'is a color', 'is not a color', 'contains', 'does not contain', 'starts with', 'ends with', 'contains letters', 'is touching', 'is not touching', '<', '>', '=', '<=', '>=', '!=']
      .forEach((c) => add(c, K.Operator, r[1], { sort: '1_' + c }));
    return out;
  }
  if ((r = m(/^\s*(?:but )?if\s+.*,\s*(\w*)$/))) { add('then do:', K.Keyword, r[1]); return out; }
  if ((r = m(/^\s*(?:as long as|until|for each)\s+.*,\s*(\w*)$/))) { add('do:', K.Keyword, r[1]); return out; }

  // ---- element declaration:  hero is |
  if (!(top && top.type === 'element') && (r = m(/^\s*(\w+)\s+is\s+(\w*)$/)) && !['display'].includes(r[1])) {
    Object.keys(KIND_DETAILS).forEach((k) => add(k, K.TypeParameter, r[2], { snippet: `${k}, details are:\n\t$0\nend ${r[1]} details`, detail: 'element', doc: KIND_DOCS[k] }));
    return out;
  }

  // ---- inside an element's details: "size is", "color is"...
  if (top && top.type === 'element' && !top.hasClick && (r = m(/^\s*(\w*)$/))) {
    (KIND_DETAILS[top.kind] || []).forEach((k) => {
      const verb = k === 'items' ? 'are' : k === 'text' ? 'says' : 'is';
      add(k, K.Property, r[1], { insert: `${k} ${verb} `, detail: `${top.kind} detail`, doc: (top.kind === 'particles' && PARTICLE_DOCS[k]) || DETAIL_DOCS[k], sort: '0_' + k });
    });
    if (top.kind === 'particles') {
      add('colors are', K.Property, r[1], { snippet: 'colors are ${1:orange}, ${2:red}, ${3:gold}', detail: 'particles detail', doc: DETAIL_DOCS.colors, sort: '0_colors' });
      add('fade out', K.Keyword, r[1], { detail: 'particles detail', doc: 'Particles slowly become see-through as they age.', sort: '0_zy' });
      add('shrink', K.Keyword, r[1], { detail: 'particles detail', doc: 'Particles slowly get smaller as they age.', sort: '0_zz' });
    }
    if (top.kind === 'sound') add('played in reverse', K.Keyword, r[1], { sort: '0_zz' });
    if ((KIND_DETAILS[top.kind] || []).includes('position')) {
      for (const side of ['left', 'right', 'top', 'bottom']) add(`position from the ${side}`, K.Property, r[1], { snippet: `position from the ${side} is \${1:100} pixels`, detail: `${top.kind} detail`, doc: 'Set only the distance from the ' + side + '. ' + DETAIL_DOCS.position, sort: '0_position_' + side });
    }
    if (top.kind !== 'character' && top.kind !== 'sound' && top.kind !== 'list' && top.kind !== 'particles') {
      add('when clicked', K.Keyword, r[1], { snippet: 'when clicked, do:\n\t$0', detail: 'click handler', sort: '0_zzz' });
    }
    add(`end ${top.name} details`, K.Keyword, r[1], { sort: '0_end', detail: 'close element' });
    return out;
  }

  // ---- statement start
  const typed = prefix.trimStart();
  if (/^[A-Za-z ]*$/.test(typed) && typed.split(' ').length <= 4) {
    const low = typed.toLowerCase();
    const addStmt = (label, kind, opts) => {
      const it = new CompletionItem(label, kind);
      it.range = new Range(pos.line, indent, pos.line, pos.character);
      it.filterText = opts.filter || label;
      if (opts.snippet) it.insertText = new SnippetString(opts.snippet);
      if (opts.doc) it.documentation = new MarkdownString(opts.doc);
      if (opts.sort) it.sortText = opts.sort;
      if (opts.detail) it.detail = opts.detail;
      out.push(it);
    };
    if (top) {
      const label = top.type === 'element' ? `end ${top.name} details` : `end ${top.type}`;
      if (label.startsWith(low) || low === '' || 'end'.startsWith(low)) addStmt(label, K.Keyword, { sort: '0_end', detail: 'close block', snippet: label });
      if (top.type === 'if') {
        addStmt('but if', K.Keyword, { sort: '0_but', snippet: 'but if ${1:x} < ${2:10}, then do:\n\t$0', doc: 'Another condition for the same `if`.' });
        addStmt('anything else', K.Keyword, { sort: '0_else', snippet: 'anything else do:\n\t$0', doc: 'Runs when nothing above matched.' });
      }
    }
    for (const st of STATEMENTS) {
      const label = st.label.toLowerCase();
      const key = (st.filter || st.label).toLowerCase();
      if (low === '' || (st.filter ? key.startsWith(low) : label.startsWith(low))) {
        addStmt(st.label, K.Snippet, { snippet: st.snippet, doc: st.doc, filter: st.filter });
      }
    }
    for (const ins of [...info.instructions.values(), ...mods().instructions.values()]) {
      if (low !== '' && !ins.name.toLowerCase().startsWith(low)) continue;
      const args = ins.params.map((p, i) => `\${${i + 1}:${p}}`).join(' and ');
      addStmt(ins.name, K.Function, { snippet: ins.name + (args ? ' with ' + args : ''), doc: '`instruction to ' + ins.name + '`' + (ins.module ? ' from the module ' + ins.module : '') });
    }
    if (out.length) return out;
  }

  // ---- inside an expression
  if (EXPR_STARTERS.test(prefix) && (r = m(/(\w*)$/))) { expressions(r[1]); return out; }
  return out;
}

// ------------------------------------------------------------------------- hover

function wordAt(doc, pos) {
  const line = doc.lineAt(pos.line).text;
  const re = /3rt|[A-Za-z_]\w*/g;
  let mm;
  while ((mm = re.exec(line))) {
    if (pos.character >= mm.index && pos.character <= mm.index + mm[0].length) {
      return { word: mm[0], start: mm.index, end: mm.index + mm[0].length, line };
    }
  }
  return null;
}

function md(title, body, code) {
  const s = new MarkdownString();
  s.appendMarkdown(`**${title}**\n\n${body || ''}`);
  if (code) s.appendCodeblock(code, 'crim');
  return s;
}

function provideHover(doc, pos) {
  const w = wordAt(doc, pos);
  if (!w) return undefined;
  const before = w.line.slice(0, w.start);
  if (commentStart(w.line) >= 0 && commentStart(w.line) <= w.start) return undefined;
  if (insideString(before)) return undefined;
  const range = new Range(pos.line, w.start, pos.line, w.end);
  const info = analyze(doc);

  if (/^\s*text\s+color\s+is\b/.test(w.line) && (w.word === 'text' || w.word === 'color')) {
    return new Hover(md('text color is', 'Sets the color of every following `say`: a color name, a hex code in quotes, or a variable holding a color. Use `text color is default` to go back to normal. A color on a single `say` overrides it.', 'text color is cyan\nsay "now cyan"\nsay "but this is red" in red\ntext color is mycolor   # a variable\ntext color is default'), range);
  }
  const detailLine = new RegExp(`^\\s*${w.word}\\s+(?:is|says|are)\\b`).test(w.line);
  if (detailLine && PARTICLE_DOCS[w.word] && analyze(doc, pos.line).stack.some((s) => s.type === 'element' && s.kind === 'particles')) return new Hover(md(w.word, PARTICLE_DOCS[w.word]), range);
  if (detailLine && DETAIL_DOCS[w.word]) return new Hover(md(w.word, DETAIL_DOCS[w.word]), range);

  if (/^(?:x|y|width|height|left|top|right|bottom|opacity)$/.test(w.word) && /^\s+of\b/.test(w.line.slice(w.end)) && !info.variables.has(w.word)) {
    return new Hover(md(POSITION_DOC.title, POSITION_DOC.body, POSITION_DOC.code), range);
  }
  const el = info.elements.get(w.word);
  if (el && !(KEYWORD_INDEX.has(w.word) && !detailLine && !/^\s*\w+\s+is\s+/.test(w.line))) {
    const body = new MarkdownString();
    body.appendMarkdown(`**${el.name}** — ${el.kind} element\n\n${KIND_DOCS[el.kind]}`);
    if (el.lines.length) body.appendCodeblock(el.lines.slice(0, 12).join('\n') + (el.lines.length > 12 ? '\n…' : ''), 'crim');
    return new Hover(body, range);
  }
  const grp = info.groups.get(w.word);
  if (grp && !info.variables.has(w.word)) return new Hover(md(w.word, 'group of: ' + grp.members.join(', '), strip(doc.lineAt(grp.line).text)), range);
  const ins = info.instructions.get(w.word);
  if (ins) return new Hover(md(w.word, `instruction defined on line ${ins.line + 1}`, strip(doc.lineAt(ins.line).text)), range);
  if (KEYWORD_INDEX.has(w.word) && !info.variables.has(w.word)) {
    const d = KEYWORD_INDEX.get(w.word);
    return new Hover(md(d.title, d.body, d.code), range);
  }
  const prm = info.params.get(w.word);
  if (prm && !info.variables.has(w.word)) return new Hover(md(w.word, `input of the instruction **${prm.name}**`), range);
  const v = info.variables.get(w.word);
  if (v) return new Hover(md(w.word, `variable, first set on line ${v.line + 1}`, strip(doc.lineAt(v.line).text)), range);
  for (const e of info.elements.values()) {
    if (e.props.has(w.word)) return new Hover(md(w.word, `property of **${e.name}**`), range);
  }
  const color = COLORS.includes(w.word) ? w.word : null;
  if (color) return new Hover(md(color, 'A color name.'), range);
  return undefined;
}

// --------------------------------------------------------- definitions + outline

function provideDefinition(doc, pos) {
  const w = wordAt(doc, pos);
  if (!w) return undefined;
  const info = analyze(doc);
  const t = info.elements.get(w.word) || info.instructions.get(w.word) || info.variables.get(w.word) || info.params.get(w.word) || info.groups.get(w.word);
  if (!t) return undefined;
  return new Location(doc.uri, new Position(t.line, t.col));
}

function provideSymbols(doc) {
  const info = analyze(doc);
  const out = [];
  const kinds = { text: SymbolKind.String, image: SymbolKind.File, shape: SymbolKind.Class, list: SymbolKind.Array,
    grid: SymbolKind.Struct, character: SymbolKind.Object, sound: SymbolKind.Event };
  for (const el of info.elements.values()) {
    const end = el.endLine === null ? el.line : el.endLine;
    out.push(new DocumentSymbol(el.name, el.kind, kinds[el.kind] || SymbolKind.Variable,
      new Range(el.line, 0, end, doc.lineAt(end).text.length), new Range(el.line, el.col, el.line, el.col + el.name.length)));
  }
  for (const ins of info.instructions.values()) {
    const end = ins.endLine === null ? ins.line : ins.endLine;
    out.push(new DocumentSymbol(ins.name, 'instruction', SymbolKind.Function,
      new Range(ins.line, 0, end, doc.lineAt(end).text.length), new Range(ins.line, ins.col, ins.line, ins.col + ins.name.length)));
  }
  return out.sort((a, b) => a.range.start.line - b.range.start.line);
}

// ------------------------------------------------------ hints: names never given a value

const NOT_VARIABLES = new Set(['of', 'random', 'number', 'between', 'and', 'item', 'from', 'split', 'by', 'join', 'with', 'run',
  'perform', 'using', 'that', 'then', 'pixels', 'pixel', 'px', 'seconds', 'second', 'length', 'uppercase', 'lowercase', 'trim',
  'sqrt', 'sin', 'cos', 'tan', 'times', 'is', 'not', 'a', 'color', 'contains', 'letters', 'does', 'contain', 'starts', 'ends',
  'exists', 'exist', 'file', 'touches', 'touching', 'in', 'if', 'do', 'anything', 'else', 'but', 'rt', 'or', 'not', 'mod', 'abs', 'round',
  'floor', 'ceil', 'sum', 'average', 'smallest', 'largest', 'degrees', 'degree', 'group', 'called', 'into', 'hide', 'show', 'all', 'shapes', 'left', 'right', 'top', 'bottom', 'the', 'by']);
const COMPARATOR = /\s+(?:is not a number|is a number|is not a color|is a color|is not touching|is touching|is not|is|contains letters|does not contain|contains|starts with|ends with|does not exist|exists|touches)\b|\s*(?:<\s*or\s*=|>\s*or\s*=|<=|>=|!=|<|>|=)/;

function expressionParts(text) {
  // returns [{ expr, offset, target? }] for the parts of a line that read values
  const parts = [];
  let m;
  if ((m = /^say\s+/.exec(text))) {
    let rest = text.slice(m[0].length).replace(/\s+and wait for input.*$/, '');
    const c = /\s+in\s+(?:"#[0-9A-Fa-f]{6}"|[A-Za-z]+)$/.exec(rest);
    if (c && (rest.slice(0, c.index).match(/"/g) || []).length % 2 === 0) rest = rest.slice(0, c.index);
    parts.push({ expr: rest, offset: m[0].length });
  } else if ((m = /^set\s+(?:opacity|x|y|rotation)\s+of\s+\S+\s+to\s+(.+)$/.exec(text))) {
    parts.push({ expr: m[1], offset: text.length - m[1].length });
  } else if ((m = /^set\s+(\w+)(?:\[(.+?)\])?\s+to\s+(.+)$/.exec(text))) {
    parts.push({ expr: m[3], offset: text.length - m[3].length });
    if (m[2]) parts.push({ expr: m[2], offset: text.indexOf('[') + 1 });
  } else if ((m = /^change\s+(?:(\w+)\s+of\s+)?(\w+)(?:\[.+?\])?\s+by\s+(.+)$/.exec(text))) {
    parts.push({ expr: m[3], offset: text.length - m[3].length });
    if (!m[1]) parts.push({ expr: m[2], offset: text.indexOf(m[2], 7) });
  } else if ((m = /^(?:(?:but )?if|as long as|until)\s+/.exec(text))) {
    const cond = text.slice(m[0].length).replace(/\s*,?\s*(?:then )?do:?$/, '').replace(/\s*,?\s*then do:?$/, '');
    if (!/\b(?:touches|touching)\b/.test(cond)) {
      const masked = cond.replace(/"[^"]*"/g, (q) => ' '.repeat(q.length)).replace(/random number between\s+\S+\s+and\s+\S+/g, (q) => q.replace(' and ', ' xxx '));
      const re = /\s+(?:and|or)\s+/g;
      const segs = [];
      let start = 0;
      let sm;
      while ((sm = re.exec(masked))) { segs.push([start, sm.index]); start = sm.index + sm[0].length; }
      segs.push([start, cond.length]);
      for (const [a, b] of segs) {
        let seg = cond.slice(a, b);
        let off = m[0].length + a;
        const neg = /^not\s+/.exec(seg);
        if (neg) { seg = seg.slice(neg[0].length); off += neg[0].length; }
        if (/^file\s/.test(seg)) continue;
        const c = COMPARATOR.exec(seg);
        parts.push({ expr: c ? seg.slice(0, c.index) : seg, offset: off });
      }
    }
  } else if ((m = /^position\s+from\s+(?:the\s+)?\w+\s+(?:is|are)\s+(.+)$/i.exec(text))) {
    const expr = m[1].replace(/\s*(?:pixels?|px)$/i, '');
    parts.push({ expr, offset: text.length - m[1].length });
  } else if ((m = /^position\s+is\s+(.+\bfrom\b.+)$/i.exec(text))) {
    const base = text.length - m[1].length;
    const val = m[1];
    const cuts = [];
    const cre = /\s*,\s*|\s+and\s+/g;
    let start = 0;
    let pm;
    while ((pm = cre.exec(val))) { cuts.push([start, pm.index]); start = pm.index + pm[0].length; }
    cuts.push([start, val.length]);
    for (const [a, b] of cuts) {
      const piece = val.slice(a, b);
      const pp = /^(?:at\s+)?(.+?)\s*(?:pixels?|px)?\s+from\s+(?:the\s+)?(?:left|right|top|bottom)$/i.exec(piece);
      if (pp) parts.push({ expr: pp[1], offset: base + a + piece.indexOf(pp[1]) });
    }
  } else if ((m = /^(?:every|after)\s+(.+?)\s*seconds?\s*,?\s*do:?$/.exec(text))) {
    parts.push({ expr: m[1], offset: text.indexOf(m[1]) });
  } else if ((m = /^repeat\s+(.+?)(?:\s+times)?\s*:?$/.exec(text))) {
    parts.push({ expr: m[1], offset: 7 });
  } else if ((m = /^wait\s+(.+?)\s*seconds?$/.exec(text))) {
    parts.push({ expr: m[1], offset: 5 });
  } else if ((m = /^give back\s+(.+)$/.exec(text))) {
    parts.push({ expr: m[1], offset: 10 });
  } else if ((m = /^add\s+(.+?)\s+to\s+(\w+)$/.exec(text))) {
    parts.push({ expr: m[1], offset: 4 });
    parts.push({ expr: m[2], offset: text.length - m[2].length });
  }
  return parts;
}

function unsetVariableWarnings(doc) {
  const info = analyze(doc);
  const fromModules = moduleProvides(doc);
  const known = new Set([...info.variables.keys(), ...info.elements.keys(), ...info.params.keys(), ...fromModules.variables.keys(), ...fromModules.elements.keys(), ...info.instructions.keys(), ...fromModules.instructions.keys()]);
  const out = [];
  for (let i = 0; i < doc.lineCount; i++) {
    const raw = doc.lineAt(i).text;
    const text = strip(raw);
    if (!text) continue;
    const lead = raw.length - raw.trimStart().length;
    for (const part of expressionParts(text)) {
      const masked = part.expr.replace(/"[^"]*"/g, (q) => ' '.repeat(q.length)).replace(/\b3rt\b/g, '   ');
      const re = /[A-Za-z_]\w*/g;
      let w;
      while ((w = re.exec(masked))) {
        const word = w[0];
        if (NOT_VARIABLES.has(word) || known.has(word)) continue;
        const before = masked.slice(0, w.index);
        const after = masked.slice(w.index + word.length);
        if (/\b(?:of|run|perform|that|display)\s+$/.test(before) || /^\s*of\b/.test(after)) continue;
        const start = lead + part.offset + w.index;
        out.push({ line: i, start, end: start + word.length, name: word });
      }
    }
  }
  return out;
}

// --------------------------------------------------------------------- rename

const RESERVED = new Set([...KEYWORD_INDEX.keys(), ...NOT_VARIABLES, ...COLORS, 'details', 'text', 'image', 'shape', 'list', 'grid', 'character', 'sound', 'particles', 'input', 'end', 'set', 'say', 'change', 'move', 'play', 'loop', 'make', 'stop', 'clear', 'screen']);

function renameTarget(doc, pos) {
  const w = wordAt(doc, pos);
  if (!w) return null;
  const before = w.line.slice(0, w.start);
  if (insideString(before) || (commentStart(w.line) >= 0 && commentStart(w.line) <= w.start)) return null;
  const info = analyze(doc);
  if (!(info.variables.has(w.word) || info.elements.has(w.word) || info.instructions.has(w.word) || info.params.has(w.word))) return null;
  return { ...w, info };
}

function prepareRename(doc, pos) {
  const t = renameTarget(doc, pos);
  if (!t) throw new Error('You can rename variables, elements, instructions and instruction inputs.');
  return { range: new Range(pos.line, t.start, pos.line, t.end), placeholder: t.word };
}

function provideRenameEdits(doc, pos, newName) {
  const t = renameTarget(doc, pos);
  if (!t) throw new Error('You can rename variables, elements, instructions and instruction inputs.');
  if (!/^[A-Za-z_]\w*$/.test(newName)) throw new Error('Use letters, numbers and _, starting with a letter.');
  if (RESERVED.has(newName)) throw new Error(`'${newName}' is a Crim+ word, so it can't be a name.`);
  const info = t.info;
  if (newName !== t.word && (info.variables.has(newName) || info.elements.has(newName) || info.instructions.has(newName) || info.params.has(newName))) {
    throw new Error(`'${newName}' is already used in this file.`);
  }
  const edit = new vscode.WorkspaceEdit();
  const wordRe = new RegExp(`\\b${t.word}\\b`, 'g');
  for (let i = 0; i < doc.lineCount; i++) {
    const raw = doc.lineAt(i).text;
    const cEnd = commentStart(raw) >= 0 ? commentStart(raw) : raw.length;
    let m;
    wordRe.lastIndex = 0;
    while ((m = wordRe.exec(raw)) && m.index < cEnd) {
      if (insideString(raw.slice(0, m.index))) continue;
      if (/^\s+of\b/.test(raw.slice(m.index + t.word.length))) continue; // a property name, not this thing
      if (!info.elements.has(t.word) && new RegExp(`^\\s*${t.word}\\s+(?:is|are|says)\\s`).test(raw) && m.index === raw.length - raw.trimStart().length) continue; // a property being described
      edit.replace(doc.uri, new Range(i, m.index, i, m.index + t.word.length), newName);
    }
  }
  return edit;
}

// ----------------------------------------------------------------- formatting

function provideFormattingEdits(doc, options) {
  const unit = options && options.insertSpaces === false ? '\t' : ' '.repeat((options && options.tabSize) || 4);
  const stack = [];
  const edits = [];
  for (let i = 0; i < doc.lineCount; i++) {
    const raw = doc.lineAt(i).text;
    const trimmed = raw.trim();
    let level;
    const code = strip(raw);
    if (!trimmed) {
      level = null;
    } else if (!code) {
      level = stack.length;
    } else if (END_NAMED.test(code)) {
      if (stack.length && stack[stack.length - 1] === 'click') stack.pop();
      if (stack.length && stack[stack.length - 1] === 'element') stack.pop();
      level = stack.length;
    } else if (END_ANY.test(code)) {
      stack.pop();
      level = stack.length;
    } else if (/^(?:but if\b|anything else\b)/.test(code)) {
      level = Math.max(stack.length - 1, 0);
    } else if (DECL.test(code)) {
      level = stack.length;
      stack.push('element');
    } else if (/^when\s+clicked\b/.test(code) && stack[stack.length - 1] === 'element') {
      level = stack.length;
      stack.push('click');
    } else {
      level = stack.length;
      if (DEFINE.test(code)) stack.push('instruction');
      else if (openerType(code)) stack.push(openerType(code));
    }
    const wanted = level === null ? '' : unit.repeat(level) + trimmed;
    if (wanted !== raw) edits.push(vscode.TextEdit.replace(new Range(i, 0, i, raw.length), wanted));
  }
  return edits;
}

// ------------------------------------------------------------ CDSL (.cdsl level files)

function cdslKinds(doc) {
  // shapes / images described in the .crim files next to this level file
  const fs = require('fs');
  const path = require('path');
  const found = new Set();
  try {
    const dir = path.dirname(doc.uri.fsPath);
    for (const f of fs.readdirSync(dir)) {
      if (!f.toLowerCase().endsWith('.crim')) continue;
      const text = fs.readFileSync(path.join(dir, f), 'utf8');
      const re = /^\s*(\w+)\s+is\s+(?:shape|image)\s*,\s*details are/gm;
      let m;
      while ((m = re.exec(text))) found.add(m[1]);
    }
  } catch (e) { /* no folder access: just offer the basics */ }
  return [...found];
}

function provideCdslCompletions(doc, pos) {
  const CK = vscode.CompletionItemKind;
  const prefix = doc.lineAt(pos.line).text.slice(0, pos.character);
  const text = doc.getText();
  const out = [];
  const add = (label, kind, snippet, detail, documentation) => {
    const it = new vscode.CompletionItem(label, kind);
    it.insertText = new vscode.SnippetString(snippet);
    it.detail = detail;
    if (documentation) it.documentation = new vscode.MarkdownString(documentation);
    out.push(it);
  };
  const kinds = cdslKinds(doc);
  let m;
  if ((m = /^\s*multiple\s+(\w*)$/.exec(prefix))) {
    for (const k of kinds) add(k + 's', CK.Class, k + 's from (${1:0}, ${2:0}) to (${3:5}, ${4:0})', 'a rectangle of ' + k + ' cells');
    if (!kinds.length) add('spikes', CK.Class, 'spikes from (${1:0}, ${2:0}) to (${3:5}, ${4:0})', 'a rectangle of cells');
    return out;
  }
  if ((m = /^\s*(?:multiple\s+\w+\s+from\s*\(.*\)\s*to\s*\(.*\)|\w+\s+at\s*\(.*\))\s+(\w*)$/.exec(prefix))) {
    add('rotated', CK.Keyword, 'rotated ${1:90} degrees', 'turn the object', 'Turns the object(s). Blocks and slabs can only turn in multiples of 90 degrees.');
    return out;
  }
  if (!/^\s*\w*$/.test(prefix)) return out;
  const open = /^\s*info\s+of\s+(\w+)\s*:/im.exec(text);
  const closed = /^\s*end\s+\w+\s+info\b/im.test(text);
  if (!open) add('info of level', CK.Snippet, 'info of ${1:level}:\n\t$0\nend ${1:level} info', 'start a level', 'Everything in a level file goes between `info of level:` and `end level info`.');
  if (open && !closed) add('end ' + open[1] + ' info', CK.Keyword, 'end ' + open[1] + ' info', 'close the level');
  if (open && !closed) {
    add('multiple', CK.Keyword, 'multiple ', 'a rectangle of objects', '`multiple spikes from (4, 0) to (9, 0)` fills every cell from the first corner to the second.');
    for (const k of kinds) add(k, CK.Class, k + ' at (${1:0}, ${2:0})', 'one ' + k + ' (x across, y up from the ground)');
    if (!kinds.length) add('spike', CK.Class, 'spike at (${1:0}, ${2:0})', 'one object (x across, y up from the ground)');
  }
  return out;
}

function register(context) {
  const sel = { language: 'crim' };
  context.subscriptions.push(
    vscode.languages.registerCompletionItemProvider({ language: 'cdsl' }, { provideCompletionItems: provideCdslCompletions }, ' '),
    vscode.languages.registerCompletionItemProvider(sel, { provideCompletionItems }, ' '),
    vscode.languages.registerHoverProvider(sel, { provideHover }),
    vscode.languages.registerDefinitionProvider(sel, { provideDefinition }),
    vscode.languages.registerDocumentSymbolProvider(sel, { provideDocumentSymbols: provideSymbols }),
    vscode.languages.registerRenameProvider(sel, { prepareRename, provideRenameEdits }),
    vscode.languages.registerDocumentFormattingEditProvider(sel, { provideDocumentFormattingEdits: provideFormattingEdits })
  );

  // warnings for names that are used but never given a value
  const hints = vscode.languages.createDiagnosticCollection('crim-hints');
  const timers = new Map();
  const refresh = (doc) => {
    if (!doc || doc.languageId !== 'crim') return;
    if (!vscode.workspace.getConfiguration('crim').get('diagnostics.warnUnsetVariables', true)) { hints.delete(doc.uri); return; }
    hints.set(doc.uri, unsetVariableWarnings(doc).map((w) => {
      const d = new vscode.Diagnostic(new Range(w.line, w.start, w.line, w.end),
        `'${w.name}' is never given a value in this file. Check the spelling, or set it first.`, vscode.DiagnosticSeverity.Warning);
      d.source = 'Crim+';
      return d;
    }));
  };
  const later = (doc) => { const k = doc.uri.toString(); clearTimeout(timers.get(k)); timers.set(k, setTimeout(() => refresh(doc), 600)); };
  context.subscriptions.push(
    hints,
    vscode.workspace.onDidOpenTextDocument(refresh),
    vscode.workspace.onDidChangeTextDocument((e) => later(e.document)),
    vscode.workspace.onDidCloseTextDocument((d) => hints.delete(d.uri)),
    vscode.workspace.onDidChangeConfiguration((e) => { if (e.affectsConfiguration('crim')) vscode.workspace.textDocuments.forEach(refresh); })
  );
  vscode.workspace.textDocuments.forEach(refresh);
}

module.exports = { register, moduleProvides, provideCompletionItems, provideHover, provideDefinition, provideSymbols, analyze, unsetVariableWarnings, prepareRename, provideRenameEdits, provideFormattingEdits };
