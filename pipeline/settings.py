"""Where the game, the extractor and the work folder are.

Read from settings.json at the repository root (not in git; copy
settings.example.json), then overridden by environment variables:

    GTA6_GAME     the game folder (Xbox Series build: *.rpf, game_scarlett_master.exe)
    DRESSUP_WORK  work folder: SixNG indexes, raw exports, the app's data (tens of GB)
    SIXNG         the patched sixng binary (see extractor/README.md)
    SIXNG_EXE     the same, built for Windows x64: it alone reads the archive's
                  table of contents (exact hair links, hair colours, shop
                  prices). On Linux it runs under Wine.
    WINEPREFIX    the Wine prefix for it (default: ./wineprefix)
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_file = ROOT / 'settings.json'
_conf = json.loads(_file.read_text()) if _file.exists() else {}


def _path(env, key, default):
    v = os.environ.get(env) or _conf.get(key)
    if not v:
        return default
    p = Path(v).expanduser()
    return p if p.is_absolute() else ROOT / p


GAME = _path('GTA6_GAME', 'game', None)
WORK = _path('DRESSUP_WORK', 'work', ROOT / 'work')
SIXNG = _path('SIXNG', 'sixng', ROOT / 'SixNG' / 'target' / 'release' / 'sixng')
SIXNG_EXE = _path('SIXNG_EXE', 'sixng_exe', ROOT / 'SixNG' / 'target' / 'x86_64-pc-windows-gnu' / 'release' / 'sixng.exe')
WINEPREFIX = _path('WINEPREFIX', 'wineprefix', ROOT / 'wineprefix')
APP = ROOT / 'app'
RAW = WORK / 'dressup-raw'
DATA = WORK / 'dressup-data'


def sixng_env():
    if GAME is None:
        raise SystemExit('Set the game folder: "game" in settings.json or GTA6_GAME (see settings.example.json).')
    return dict(os.environ, SIXNG_GAME=str(GAME), SIXNG_WORK=str(WORK))


def windows_cmd():
    """How to run the Windows build: directly on Windows, else through Wine (None when absent)."""
    if not SIXNG_EXE.exists():
        return None
    if os.name == 'nt':
        return [str(SIXNG_EXE)], {}
    return ['wine', str(SIXNG_EXE)], {'WINEPREFIX': str(WINEPREFIX), 'WINEDEBUG': '-all'}


def windows_path(p):
    """A path as the Windows build sees it (Wine maps / to Z:)."""
    return str(p) if os.name == 'nt' else 'Z:' + str(Path(p).resolve())
