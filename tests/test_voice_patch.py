"""2.22: a voice pack's variant patch (FPAT) is checked before it is applied: an edit past the end of voice.data was
appended to it and a cut patch raised (on the SAPI5 path the host stopped), so a damaged pack made a corrupt voice."""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(os.path.dirname(HERE), "addon_src", "synthDrivers", "fasih", "__init__.py"), encoding="utf-8").read()
fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


ns = {"struct": struct}
exec(SRC[SRC.index("def _patch_edits("):SRC.index("\ndef _write_voice(")], ns)
edits = ns["_patch_edits"]


def patch(*items, count=None):
    body = b"".join(struct.pack("<QI", off, len(data)) + data for off, data in items)
    return b"FPAT" + struct.pack("<I", len(items) if count is None else count) + body


check("a good patch gives its edits", edits(patch((0, b"ab"), (8, b"xyz")), 16) == [(0, b"ab"), (8, b"xyz")])
check("an edit that ends at the end is fine", edits(patch((14, b"ab")), 16) == [(14, b"ab")])
check("an edit past the end is refused", edits(patch((15, b"ab")), 16) is None)
check("an offset far past the end is refused", edits(patch((1 << 40, b"a")), 16) is None)
check("a cut patch is refused", edits(patch((0, b"abcd"))[:-2], 16) is None)
check("a count larger than the patch is refused", edits(patch((0, b"a"), count=1 << 30), 16) is None)
check("bytes after the last edit are refused", edits(patch((0, b"a")) + b"junk", 16) is None)
check("a file that is not a patch is refused", edits(b"NOPE" + b"\0" * 8, 16) is None and edits(b"FP", 16) is None)
check("an empty patch has no edits", edits(patch(), 16) == [])
w = SRC[SRC.index("def _write_voice("):SRC.index("\ndef ", SRC.index("def _write_voice(") + 5)]
check("the voice writer leaves a damaged patch out and logs it", "_patch_edits(pd, len(b))" in w and "is damaged" in w)

print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
