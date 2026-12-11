"""Entry point used to build crim.exe with PyInstaller (see build_installer.bat)."""
import CrimInterpreter

if __name__ == "__main__":
    CrimInterpreter.GENERIC_FROZEN = True   # this exe is the general Crim+ interpreter, so 'run file' can start copies of it
    CrimInterpreter.main()
