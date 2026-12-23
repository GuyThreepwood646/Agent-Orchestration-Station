"""The setup tasks of a New project plan that AOS can check itself: "tool:<program>", there on PATH, and
"disk:<GB>", free on the project's drive. Anything else waits for the user's own tick. Standard library only."""
import shutil


def met(check, repo):
    """Whether the task's check passes now. False for one it does not know."""
    kind, _, value = str(check or "").partition(":")
    if kind == "tool":
        return bool(value) and shutil.which(value) is not None
    if kind == "disk" and value.isdigit():
        return shutil.disk_usage(repo).free >= int(value) * 1024 ** 3
    return False
