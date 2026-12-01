"""
sysagent.py - local system integration for SK7LD-AI's built-in agent.

The "easy tier" of agent actions, all local and cross-platform:

  * open_app(name)      - launch a program / tool by name (Firefox, Wireshark,
                          Burp, a terminal, the file manager, ...).
  * web_search(query)   - open the default browser on a search for `query`.
  * open_url(url)       - open a URL in the default browser.
  * open_mail()         - open the default mail client (mailto handler).
  * compose_mail(...)   - open a pre-filled "new mail" window via mailto:.
  * open_calendar()     - open a calendar app, else web calendar.

Every function returns (ok: bool, message: str). The CALLER is responsible for
asking the operator to confirm first - SK7LD-AI always confirms before acting.

Nothing here needs third-party packages (uses webbrowser + the OS 'open'
handler). Best-effort: a missing app yields (False, reason), never an exception.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import webbrowser
from typing import Tuple
from urllib.parse import quote

Result = Tuple[bool, str]


import re as _re

# polite / wake-word lead that can precede a command
_LEAD = (r"^\s*(?:hey\s+scot|scot)?[\s,:]*"
         r"(?:can|could|would|will)?\s*(?:you|u)?\s*(?:please|pls|kindly)?\s*")


def parse_intent(text: str):
    """
    Rule-based detection of a system-agent command. Returns a dict describing
    the action, or None if the text isn't an agent command.

      {"kind": "mail",     "desc": "open your mail client"}
      {"kind": "calendar", "desc": "open your calendar"}
      {"kind": "search",   "query": "...", "desc": '...search for "..."'}
      {"kind": "app",      "name": "firefox", "desc": "open firefox"}

    The caller must confirm with the operator before running the action.
    """
    t = (text or "").strip()
    if not t:
        return None

    # mail (open / check / compose)
    if _re.search(_LEAD + r"(?:open|launch|start|check|show|go to)\s+(?:my\s+|the\s+)?"
                  r"(?:e-?mail|mail|inbox|mailbox)\b", t, _re.I) or \
       _re.search(_LEAD + r"(?:compose|write|send|new)\s+(?:an?\s+)?(?:e-?mail|mail)\b",
                  t, _re.I):
        return {"kind": "mail", "desc": "open your mail client"}

    # calendar / agenda
    if _re.search(_LEAD + r"(?:open|launch|start|check|show|go to)\s+(?:my\s+|the\s+)?"
                  r"(?:calendar|agenda|schedule|diary)\b", t, _re.I):
        return {"kind": "calendar", "desc": "open your calendar"}

    # web search
    m = _re.search(_LEAD + r"(?:search(?:\s+the\s+web)?(?:\s+for)?|look\s+up|"
                   r"google|web\s*search|find(?:\s+me)?(?:\s+info(?:rmation)?\s+"
                   r"(?:on|about))?)\s+(.+)", t, _re.I)
    if m:
        q = m.group(1).strip().strip(".!?,").strip()
        q = _re.sub(r"\b(for me|please|online)\b", "", q, flags=_re.I).strip()
        if q:
            return {"kind": "search", "query": q,
                    "desc": f'open the browser and search for "{q}"'}

    # open an app / program / tool
    m = _re.search(_LEAD + r"(?:open|launch|start|run|fire\s*up|boot\s*up|"
                   r"bring\s*up)\s+(?:the\s+|my\s+|an?\s+)?(.+)", t, _re.I)
    if m:
        name = m.group(1).strip().strip(".!?,")
        name = _re.sub(r"\b(for me|please|now|app|application|program|tool|"
                       r"the program|the tool)\b", "", name, flags=_re.I).strip()
        name = name.strip(".!?, ")
        if name:
            return {"kind": "app", "name": name, "desc": f"open {name}"}
    return None


def run_intent(intent: dict) -> Result:
    """Execute a parsed intent (AFTER the caller has confirmed)."""
    kind = intent.get("kind")
    if kind == "mail":
        return open_mail()
    if kind == "calendar":
        return open_calendar()
    if kind == "search":
        return web_search(intent.get("query", ""))
    if kind == "app":
        return open_app(intent.get("name", ""))
    return False, "unknown action"


def _is_windows() -> bool:
    return os.name == "nt"


def _is_mac() -> bool:
    return sys.platform == "darwin"


# ── app-name -> binary, for apps whose command differs from the spoken name ──
_ALIASES = {
    "chrome": "google-chrome", "google chrome": "google-chrome",
    "chromium": "chromium", "edge": "microsoft-edge",
    "vs code": "code", "vscode": "code", "visual studio code": "code",
    "burp": "burpsuite", "burp suite": "burpsuite",
    "metasploit": "msfconsole", "msf": "msfconsole",
    "wire shark": "wireshark",
}

# candidate binaries for generic categories (first that exists wins)
_BROWSERS = ["firefox", "google-chrome", "chromium", "chromium-browser",
             "brave-browser", "microsoft-edge"]
_TERMINALS = ["x-terminal-emulator", "gnome-terminal", "konsole",
              "xfce4-terminal", "mate-terminal", "tilix", "alacritty", "xterm"]
_FILEMGRS = ["xdg-open-home", "nautilus", "dolphin", "thunar", "nemo", "pcmanfm",
             "caja"]
_CALENDARS = ["gnome-calendar", "korganizer", "evolution", "thunderbird"]

# CLI tools that should open *inside a terminal* rather than detached with no window
_CLI_TOOLS = {"msfconsole", "nmap", "sqlmap", "nikto", "hydra", "john",
              "hashcat", "aircrack-ng", "airodump-ng", "tcpdump", "htop",
              "nano", "vim", "vi", "tmux", "python3", "ipython", "recon-ng",
              "setoolkit", "responder", "bettercap"}

GENERIC_BROWSER = {"browser", "web browser", "the browser", "internet"}
GENERIC_TERMINAL = {"terminal", "shell", "console", "command line", "cmd"}
GENERIC_FILES = {"files", "file manager", "file browser", "explorer",
                 "file explorer", "my files"}


def _first_on_path(cands) -> str:
    for c in cands:
        if c == "xdg-open-home":          # pseudo-entry handled by caller
            continue
        if shutil.which(c):
            return c
    return ""


def _launch_detached(argv) -> None:
    kw = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              stdin=subprocess.DEVNULL)
    if _is_windows():
        subprocess.Popen(argv, **kw)
    else:
        subprocess.Popen(argv, start_new_session=True, **kw)


def _os_open(target: str) -> Result:
    """Hand a URL / mailto / path to the OS default handler."""
    try:
        if _is_windows():
            os.startfile(target)  # type: ignore[attr-defined]
        elif _is_mac():
            _launch_detached(["open", target])
        else:
            if not shutil.which("xdg-open"):
                return False, "xdg-open missing (install: sudo apt install xdg-utils)"
            _launch_detached(["xdg-open", target])
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


# ════════════════════════════════════════════════════════════════════════
#  open a program / tool
# ════════════════════════════════════════════════════════════════════════
def open_app(name: str) -> Result:
    raw = (name or "").strip().strip(".!?,")
    key = raw.lower()
    if not key:
        return False, "no app name given"

    # generic categories first
    if key in GENERIC_BROWSER:
        try:
            webbrowser.open("about:blank")
            return True, "Opening your web browser."
        except Exception:
            exe = _first_on_path(_BROWSERS)
            if exe:
                _launch_detached([exe])
                return True, f"Opening {exe}."
            return False, "no browser found"
    if key in GENERIC_TERMINAL:
        if _is_windows():
            _launch_detached(["cmd.exe"])
            return True, "Opening a terminal (cmd)."
        term = _first_on_path(_TERMINALS)
        if term:
            _launch_detached([term])
            return True, f"Opening a terminal ({term})."
        return False, "no terminal emulator found"
    if key in GENERIC_FILES:
        if _is_windows():
            _launch_detached(["explorer.exe"])
            return True, "Opening File Explorer."
        if _is_mac():
            _launch_detached(["open", os.path.expanduser("~")])
            return True, "Opening Finder."
        fm = _first_on_path(_FILEMGRS)
        if fm:
            _launch_detached([fm, os.path.expanduser("~")])
            return True, f"Opening the file manager ({fm})."
        return _os_open(os.path.expanduser("~"))

    binary = _ALIASES.get(key, key)

    # Windows: try PATH, then the shell 'start' resolver (Start-menu / aliases)
    if _is_windows():
        exe = shutil.which(binary) or shutil.which(raw)
        if exe:
            try:
                os.startfile(exe)  # type: ignore[attr-defined]
                return True, f"Opening {raw}."
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)
        try:
            subprocess.Popen(["cmd", "/c", "start", "", binary],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True, f"Trying to open {raw}..."
        except Exception:
            return False, f"couldn't find '{raw}' - is it installed / on PATH?"

    # Linux / mac
    exe = shutil.which(binary) or shutil.which(raw)
    if not exe:
        return False, (f"couldn't find '{raw}' on PATH. Install it, or it may be "
                       f"a GUI app launched differently.")
    if binary in _CLI_TOOLS or exe.split("/")[-1] in _CLI_TOOLS:
        if _is_mac():
            _launch_detached(["open", "-a", "Terminal", exe])
            return True, f"Opening {raw} in Terminal."
        term = _first_on_path(_TERMINALS)
        if term:
            # most terminals accept "-e <cmd>"
            _launch_detached([term, "-e", exe])
            return True, f"Opening {raw} in a terminal ({term})."
        # no terminal - just run it detached
        _launch_detached([exe])
        return True, f"Launching {raw}."
    _launch_detached([exe])
    return True, f"Opening {raw}."


# ════════════════════════════════════════════════════════════════════════
#  browser / web search
# ════════════════════════════════════════════════════════════════════════
def web_search(query: str, engine: str = "duckduckgo") -> Result:
    q = (query or "").strip()
    if not q:
        return False, "nothing to search for"
    engines = {
        "duckduckgo": "https://duckduckgo.com/?q=",
        "google": "https://www.google.com/search?q=",
        "bing": "https://www.bing.com/search?q=",
    }
    url = engines.get(engine, engines["duckduckgo"]) + quote(q)
    try:
        webbrowser.open(url)
        return True, f'Opening the browser - searching for "{q}".'
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def open_url(url: str) -> Result:
    url = (url or "").strip()
    if not url:
        return False, "no URL given"
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        webbrowser.open(url)
        return True, f"Opening {url}"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


# ════════════════════════════════════════════════════════════════════════
#  mail + calendar
# ════════════════════════════════════════════════════════════════════════
def open_mail() -> Result:
    ok, err = _os_open("mailto:")
    return (True, "Opening your mail client.") if ok else \
        (False, f"couldn't open a mail client: {err}")


def compose_mail(to: str = "", subject: str = "", body: str = "") -> Result:
    target = "mailto:" + quote(to or "")
    params = []
    if subject:
        params.append("subject=" + quote(subject))
    if body:
        params.append("body=" + quote(body))
    if params:
        target += "?" + "&".join(params)
    ok, err = _os_open(target)
    return (True, "Opening a new email.") if ok else \
        (False, f"couldn't open a mail client: {err}")


def open_calendar() -> Result:
    # prefer a native calendar app, else web calendar
    if not _is_windows() and not _is_mac():
        app = _first_on_path(_CALENDARS)
        if app:
            _launch_detached([app])
            return True, f"Opening your calendar ({app})."
    if _is_mac():
        _launch_detached(["open", "-a", "Calendar"])
        return True, "Opening Calendar."
    if _is_windows():
        ok, _ = _os_open("outlookcal:")
        if ok:
            return True, "Opening your calendar."
    try:
        webbrowser.open("https://calendar.google.com")
        return True, "Opening your web calendar (Google Calendar)."
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
