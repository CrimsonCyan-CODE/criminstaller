"""webtools - get things from the internet (a CrimCobra module).

Use it with:   use webtools
    set page to fetch_text with "https://example.com"          the page as text
    set data to fetch_json with "https://api.example.com/x"    a dictionary or list: name of data, item 0 of data ...
    set safe to url_encode with "tea & cake"                   tea%20%26%20cake

A second input is a time limit in seconds (10 if you leave it out):  fetch_text with "https://example.com" and 3
Only http:// and https:// addresses work, and pages bigger than 5 MB are refused.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

import crimcobra

LIMIT = 5_000_000


def _download(url, seconds):
    url = str(url).strip()
    if not url.lower().startswith(("http://", "https://")):
        crimcobra.error("web addresses have to start with http:// or https://")
    request = urllib.request.Request(url, headers={"User-Agent": "Crim+ webtools"})
    try:
        with urllib.request.urlopen(request, timeout=float(seconds)) as response:
            data = response.read(LIMIT + 1)
    except urllib.error.HTTPError as e:
        crimcobra.error(f"the website answered {e.code} ({e.reason}) for {url}")
    except (urllib.error.URLError, OSError) as e:
        crimcobra.error(f"I couldn't reach {url} ({getattr(e, 'reason', e)}).")
    if len(data) > LIMIT:
        crimcobra.error("that page is bigger than 5 MB, so I stopped.")
    return data


def fetch_text(url, seconds=10):
    return _download(url, seconds).decode("utf-8", errors="replace")


def fetch_json(url, seconds=10):
    try:
        return json.loads(_download(url, seconds).decode("utf-8", errors="replace"))
    except ValueError:
        crimcobra.error("that page isn't JSON.")


def url_encode(text):
    return urllib.parse.quote(str(text), safe="")
