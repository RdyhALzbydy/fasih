"""Check for updates (2.22): versions sort the way releases are numbered, a release without a checksum is not installed,
and the downloaded file must be Fasih of the advertised version. Runs without NVDA: the functions are taken from the
plugin's source."""
import os, re, sys, tempfile, zipfile, shutil
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(REPO, "addon_src", "globalPlugins", "fasihVoices.py"), encoding="utf-8").read()
fails = 0


def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra)))
    fails += not ok


def piece(start, end):
    a = src.index(start)
    return src[a:src.index(end, a)]


ns = {"re": re, "zipfile": zipfile, "_": lambda t: t}
exec(piece("def _vkey(v):", "def _is_prerelease_version"), ns)
exec(piece("def _newer(available, installed):", "def _sample(bundle)"), ns)
exec(piece("def _check_update_bundle(path, version):", "class _UpdateDownloader"), ns)
vkey, newer, bundle = ns["_vkey"], ns["_newer"], ns["_check_update_bundle"]

# audit H7: versions are compared as whole numbers, so after 2.21 a "2.3" would never be offered
check("2.22 is newer than 2.21", vkey("2.22") > vkey("2.21"))
check("3.0 is newer than 2.22", vkey("3.0") > vkey("2.22"))
check("2.3 sorts below 2.21 (so the release after 2.21 must be 2.22 or 3.0)", vkey("2.3") < vkey("2.21"))
vers = re.findall(r"^## *([0-9][0-9.]*)\s*$", open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8").read(), re.M)
bad = [(a, b) for a, b in zip(vers, vers[1:]) if not vkey(a) > vkey(b)]
check("every version in the changelog sorts above the one before it, so each was offered as an update", vers and not bad, bad)
check("a voice pack 1.3.0 is not newer than 1.3", not newer("1.3.0", "1.3"))
check("a voice pack 1.3.1 is newer than 1.3", newer("1.3.1", "1.3"))

# audit H4: the downloaded add-on is checked before NVDA's installer gets it
tmp = tempfile.mkdtemp()


def addon(name, manifest):
    p = os.path.join(tmp, name)
    with zipfile.ZipFile(p, "w") as z:
        if manifest is not None:
            z.writestr("manifest.ini", manifest)
    return p


check("Fasih of the advertised version is accepted", bundle(addon("a", 'name = fasih\nsummary = "x"\nversion = 2.22\n'), "2.22") is None)
check("another add-on is refused", bundle(addon("b", "name = other\nversion = 2.22\n"), "2.22") is not None)
check("Fasih of another version is refused", bundle(addon("c", "name = fasih\nversion = 2.21\n"), "2.22") is not None)
check("a zip with no manifest is refused", bundle(addon("d", None), "2.22") is not None)
open(os.path.join(tmp, "e"), "wb").write(b"not a zip")
check("a file that is not a zip is refused", bundle(os.path.join(tmp, "e"), "2.22") is not None)
shutil.rmtree(tmp)
run = piece("	def run(self):\n		import os\n		err = None", "	def _finish(")
check("a release with no SHA-256 is refused before anything is downloaded",
      run.index("this release has no checksum") < run.index("requests.get"))
check("the update is not written to a fixed name in the temp folder", "mkdtemp" in run and "gettempdir" not in run)
# 2.22: a catalogue id cannot steer the install folder; uninstalling Fasih removes its language packs too
ns2 = {"re": re}
exec(src[src.index("def _safe_id("):src.index("def _size(n):")], ns2)
check("ids of the published catalogue are kept", all(ns2["_safe_id"](x) == x for x in ("nour", "gilles-premium", "rawan-premium", "german")))
check("a path in an id is made harmless", "/" not in ns2["_safe_id"]("../../x") and ".." not in ns2["_safe_id"]("../../x") and "\\" not in ns2["_safe_id"]("a\\b"))
check("every add-on name built from a catalogue id is sanitised", len(re.findall(r'%s" % _safe_id\(', src)) == 2 and "_safe_id(lang[\"id\"])" in src)
INSTALL = open(os.path.join(REPO, "addon_src", "install.py"), encoding="utf-8").read()
check("uninstall removes language packs too", '"RHVoice-language-fasih-"' in INSTALL[INSTALL.index("def onUninstall"):])

print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
