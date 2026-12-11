"""systemtools - ask the computer about itself (a CrimCobra module).

Use it with:   use systemtools
    say os_name                          Windows, Linux or Darwin
    say today, then " ", then now        2026-11-20 14:03:09
    say cpu_count                        how many processors
    set path to env_var with "PATH"      an environment variable ("" if it isn't set)
    set ok to open_web_page with "https://example.com"     opens the browser (1 if it worked)
    beep                                 the terminal bell
"""
import os
import platform
import time
import webbrowser


def os_name():
    return platform.system()


def python_version():
    return platform.python_version()


def today():
    return time.strftime("%Y-%m-%d")


def now():
    return time.strftime("%H:%M:%S")


def timestamp():
    return time.time()


def cpu_count():
    return os.cpu_count() or 1


def env_var(name, default=""):
    return os.environ.get(str(name), default)


def open_web_page(url):
    url = str(url).strip()
    if not url.lower().startswith(("http://", "https://")):
        return 0
    return 1 if webbrowser.open(url) else 0


def beep():
    print("\a", end="", flush=True)
