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

# 2.22: the add-on carries each bundled voice once, as variants/<voice>/base.data; when NVDA's Fasih starts (only the
# packs checked, packs_only), a bundled voice without voice.data gets one, the same bytes as its base with the built
# settings, and a voice that has one is not rewritten
import shutil, tempfile, time, types
tmp = tempfile.mkdtemp()
data = os.path.join(tmp, "data")
for v, size in (("Aseel", 4000), ("Riad", 3000)):
    os.makedirs(os.path.join(data, "voices", v, "24000")); os.makedirs(os.path.join(data, "variants", v))
    open(os.path.join(data, "variants", v, "base.data"), "wb").write(bytes(range(256)) * (size // 256))
    open(os.path.join(data, "variants", v, "ms_gain.txt"), "w").write("1 1\n")
os.makedirs(os.path.join(data, "voices", "Bdl", "24000"))
open(os.path.join(data, "voices", "Bdl", "24000", "voice.data"), "wb").write(b"bdl")
open(os.path.join(data, "quality.txt"), "w").write("clarity=50\nbreathiness=b0\nsharpening=0\nrepair=0\nms=1\n")
open(os.path.join(data, "voices", "Riad", "24000", "voice.data"), "wb").write(b"tuned")
log = types.SimpleNamespace(error=lambda *a, **k: None)
ns = {"os": os, "time": time, "struct": struct, "log": log, "data_dir": data,
      "addonHandler": types.SimpleNamespace(getRunningAddons=lambda: [])}
exec(SRC[SRC.index("def _atomic_write("):SRC.index("\ndef _migrate_diacritizer(")], ns)
ns["_apply_quality"](ns["_quality_file_state"](), packs_only=True)
aseel = os.path.join(data, "voices", "Aseel", "24000", "voice.data")
check("NVDA's Fasih writes a bundled voice that has no voice.data, the same as its base",
      os.path.isfile(aseel) and open(aseel, "rb").read() == open(os.path.join(data, "variants", "Aseel", "base.data"), "rb").read())
check("with its modulation postfilter beside it", os.path.isfile(os.path.join(data, "voices", "Aseel", "24000", "ms_gain.txt")))
check("and its parameters", "beta=0.300" in open(os.path.join(data, "voices", "Aseel", "voice.params")).read())
check("a bundled voice that has voice.data is not rewritten at start", open(os.path.join(data, "voices", "Riad", "24000", "voice.data"), "rb").read() == b"tuned")
check("the English voice keeps its own files", open(os.path.join(data, "voices", "Bdl", "24000", "voice.data"), "rb").read() == b"bdl")
os.remove(aseel)
ns["_fill_missing_packs"](ns["_quality_file_state"]())
check("the SAPI5 host writes a missing bundled voice too", os.path.isfile(aseel))
shutil.rmtree(tmp, ignore_errors=True)

# 2.23: Breathiness is computed from the base: it must give exactly the voice the b6, b12 and b20 patches give
import re as _re
_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src = open(os.path.join(_root, "addon_src", "synthDrivers", "fasih", "__init__.py"), encoding="utf-8").read()
_ns = {"re": _re, "sys": sys}
exec(_src[_src.index("BREATHINESS_DB = "):_src.index("def _write_voice(")], _ns)
for _v in ("Aseel", "Elise", "Riad"):
    _d = os.path.join(_root, "voices", _v, "variants")
    if not os.path.isfile(os.path.join(_d, "base.data")):
        continue
    _raw = open(os.path.join(_d, "base.data"), "rb").read()
    for _name, _db in _ns["BREATHINESS_DB"].items():
        _pp = os.path.join(_d, _name + ".patch")
        if not os.path.isfile(_pp):
            continue
        _pd = open(_pp, "rb").read(); _want = bytearray(_raw); _n = struct.unpack_from("<I", _pd, 4)[0]; _i = 8
        for _k in range(_n):
            _off, _ln = struct.unpack_from("<QI", _pd, _i); _i += 12; _want[_off:_off + _ln] = _pd[_i:_i + _ln]; _i += _ln
        _got = bytearray(_raw)
        check("breathiness %s %s computed exactly" % (_v, _name), _ns["_breathiness"](_got, _db) and _got == _want)

print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
