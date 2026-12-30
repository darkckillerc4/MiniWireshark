"""The `miniwireshark` command of the pip install.

Run as a single file, MiniWireshark keeps its data and settings beside the
script. Installed with pip that would be inside site-packages, which an
upgrade or uninstall may wipe, so this points both at the per-user folder
and then starts the unchanged program.
"""
import os
import subprocess
import sys


def data_folder():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MiniWireshark")
    if sys.platform == "darwin":
        return os.path.expanduser(
            "~/Library/Application Support/MiniWireshark")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser(
        "~/.local/share")
    return os.path.join(base, "miniwireshark")


def main():
    folder = data_folder()
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.environ.setdefault("MINIWIRESHARK_DATA", folder)
    os.environ.setdefault(
        "MINIWIRESHARK_CONFIG",
        os.path.join(os.environ["MINIWIRESHARK_DATA"],
                     "miniwireshark_config.json"))
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "miniwireshark.py")
    command = [sys.executable, script] + sys.argv[1:]
    if os.name == "nt":
        sys.exit(subprocess.call(command))
    os.execv(sys.executable, command)
