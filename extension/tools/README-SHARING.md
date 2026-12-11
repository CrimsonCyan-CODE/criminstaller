# Sharing your Crim+ programs

`crim_build.py` (in this folder) packages a `.crim` program for other people. In VS Code you can also
right-click a `.crim` file and choose **Share Crim+ Program...**, which runs the same tool for you.

| You want to send...                     | Command                                           | Your friend needs      |
|-----------------------------------------|---------------------------------------------------|------------------------|
| A web page (games)                      | `python crim_build.py web game.crim`              | a browser              |
| A zip with a double-click `play.bat`    | `python crim_build.py zip game.crim`              | Python                 |
| One `.exe` file                         | `python crim_build.py game game.crim --name "My Game"` | nothing           |
| The interpreter as `crim.exe`           | `python crim_build.py exe`                        | nothing (runs any .crim) |

Add `--interpreter C:\path\to\CrimInterpreter.py` if the tool can't find your interpreter.
Programs with mistakes are refused, so you never ship something broken.

## Making the .exe (one-time setup, on Windows)

1. Install Python 3 from python.org (tick "Add Python to PATH").
2. Install the build tools, plus what your game uses:
   ```
   python -m pip install pyinstaller
   python -m pip install pygame        (if your program says "use display" or "use sound")
   python -m pip install pydub         (if it uses sound effects like speed/pitch)
   ```
3. Build:
   ```
   python crim_build.py game mygame.crim --name "My Game"
   ```
   The result is `dist\My Game.exe`. Send that one file.

Things to know:
- Everything in the game's folder (images, sounds, data files) is packed inside the `.exe`.
- A Windows `.exe` has to be built on Windows (same for Mac/Linux).
- Add `--windowed` for games that only use the display (no console window). Text programs need the console.
- Saved files (`write ... to file`, `add ... to file`) go to `%APPDATA%\CrimGames\<name>` so they survive between runs.
- The first launch is a little slow while it unpacks, and some antivirus programs distrust brand-new single-file
  `.exe`s. If that happens, the zip option avoids it.
- `--dry-run` shows what would be built without building anything.
