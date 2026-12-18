"""2.22: long downloads and conversions say their progress (NVDA does not announce a progress bar or a changing read-only
text), and Install asks first, naming the voices, as Remove does. Runs without NVDA: the class is read from the source."""
import os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(os.path.dirname(HERE), "addon_src", "globalPlugins", "fasihVoices.py"), encoding="utf-8").read()
fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


a = SRC.find("class _SpokenProgress(")
check("the add-on has a progress speaker", a >= 0)
if a >= 0:
    ns = {"time": time}
    exec(SRC[a:SRC.index("\nclass DownloadDialog(")], ns)
    now = [0.0]
    sp = ns["_SpokenProgress"](clock=lambda: now[0])
    said = []
    for pct in range(0, 101):
        now[0] += 0.5
        if sp.due(pct):
            said.append(pct)
    check("said every ten percent (%s)" % said, said == [10, 20, 30, 40, 50, 60, 70, 80, 90])
    now[0] = 0.0
    sp = ns["_SpokenProgress"](clock=lambda: now[0])
    said = []
    for k in range(120):            # 60 s at 1% a minute: the time rule speaks
        now[0] += 0.5
        if sp.due(1):
            said.append(now[0])
    check("a slow download is said every fifteen seconds (%s)" % said, said == [15.0, 30.0, 45.0, 60.0])
    now[0] = 0.0
    sp = ns["_SpokenProgress"](clock=lambda: now[0])
    said = [t for t in range(1, 40) if (now.__setitem__(0, float(t)) or sp.due(None))]
    check("an unknown size is said every fifteen seconds", said == [15, 30])
    now[0] = 0.0
    sp = ns["_SpokenProgress"](clock=lambda: now[0])
    check("nothing said at the start", not sp.due(0))
    check("a jump of several steps is one line", sp.due(55) and not sp.due(57) and sp.due(60))


def body(start, end):
    i = SRC.index(start)
    return SRC[i:SRC.index(end, i)]


dl = body("class DownloadDialog(", "\ndef _installed_version(")
check("the voice download says its progress", "ui.message(self._spoken_line(pct))" in dl)
conv = body("	def _progress(self, pct, left):", "	def _finished(")
check("Convert text to audio says its progress", "ui.message(line)" in conv)
upd = body("class _UpdateDownloader(", "class _UpdateRefused(")
check("the update download says its progress", "_spoken.due(pct)" in upd and "ui.message" in upd)
check("the update says it is downloaded before NVDA's install question", upd.index("is downloaded and checked") < upd.index("_install_addon_file(path)"))
inst = body("	def onInstall(self, evt):\n		todo = [(i, b) for i, b in self.targets() if self._installable(b)]", "	def _download(")
check("Install asks first, naming the voices", "Install voices" in inst and inst.index("messageBox(ask") < inst.index("self._installOne("))

# 2.23: said only while its window is in front
front = [True]; now = [0.0]
sp = ns["_SpokenProgress"](clock=lambda: now[0], focused=lambda: front[0])
front[0] = False
check("nothing is said while another window is in front", not any(sp.due(p) for p in (10, 20, 30)))
front[0] = True
check("back in front, the next line says where it is", sp.due(35) and not sp.due(36))
check("every progress window passes itself, so only it in front is spoken to",
      SRC.count("_SpokenProgress(window=self)") == 3 and "_SpokenProgress(window=self.dlg)" in SRC)

print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
