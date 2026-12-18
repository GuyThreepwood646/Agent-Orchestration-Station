"""The skip rule for tests that need a third-party application (Blender, Unity, node, Ollama, a Playwright
browser, a CLI such as claude). When the tool is missing, have() prints `SKIP: <tool> not found` and returns
False; the test then skips that check and the file still exits 0. Only the part that truly needs the tool is
skipped: stubs and fakes keep running. Python, git and the packages in requirements.txt are never skipped."""


def have(tool, found):
    """True when the tool is there (`found` is a path or True). Otherwise prints the SKIP line and returns False."""
    if found:
        return True
    print(f"SKIP: {tool} not found")
    return False
