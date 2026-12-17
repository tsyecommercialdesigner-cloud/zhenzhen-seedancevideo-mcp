"""Compare the installed executable and package against caller-supplied expectations."""

import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.ci_platform import require
else:
    from .ci_platform import require

from .maintenance_release import clean, run, version

CHECK = r"""
import sys,importlib.metadata as md
from pathlib import Path
import zhenzhen_seedance_video as package
from zhenzhen_seedance_video import cli
root=Path(sys.argv[1])
venv=root/'.venv'
dist=md.distribution('zhenzhen-seedancevideo-mcp')
entry,=[e for e in dist.entry_points if e.group=='console_scripts'
        and e.name=='zhenzhen-seedance-video']
src=root/'src/zhenzhen_seedance_video'
if not (sys.version_info[:3]==(3,12,14) and Path(sys.prefix)==venv
        and Path(sys.executable)==venv/'Scripts/python.exe'
        and Path(package.__file__).resolve()==src/'__init__.py'
        and Path(cli.__file__).resolve()==src/'cli.py'
        and Path(dist.locate_file('')).resolve()==venv/'Lib/site-packages'
        and dist.version==package.__version__==sys.argv[2]
        and entry.value=='zhenzhen_seedance_video.cli:main' and entry.load() is cli.main):
    sys.exit(2)
print("IDENTITY_OK")
"""


def verify(root, expected, commit):
    require(clean(root) == commit and version(root, commit) == expected, "source")
    scripts = root / ".venv/Scripts"
    python = scripts / "python.exe"
    exe = scripts / "zhenzhen-seedance-video.exe"
    require(
        run(root, python, "-I", "-B", "-c", CHECK, root, expected) == "IDENTITY_OK"
        and str(python).lower().encode() in exe.read_bytes().lower()
        and run(root, exe, "--version") == expected,
        "entry",
    )


if __name__ == "__main__":
    try:
        verify(Path(sys.argv[1]), *sys.argv[2:])
        print("VERSION_OK")
    except Exception:
        sys.exit("VERSION_FAILED")
