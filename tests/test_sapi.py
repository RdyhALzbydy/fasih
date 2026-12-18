"""Fasih in other programs (SAPI5): the speech host (run like fasih_sapi.dll runs it) and the setup's pure parts.
The host test needs a Linux build of RHVoice (FASIH_TEST_RHVOICE_LIB) and an unpacked add-on (FASIH_TEST_ADDON); it is
skipped without them. The DLL itself is tested under Wine with sapi/src/test_client.cpp and test_list.cpp."""
import json, os, shutil, struct, subprocess, sys, tempfile, types

HERE = os.path.dirname(os.path.abspath(__file__))
SAPI = os.path.join(HERE, "..", "addon_src", "sapi")
fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


# ---------- the setup: commands, voice list ----------
sys.modules["winreg"] = types.SimpleNamespace()
sys.modules["globalVars"] = types.SimpleNamespace(appArgs=types.SimpleNamespace(configPath="C:\\cfg"))
sys.path.insert(0, SAPI)
import fasih_sapi_setup as st
check("Python: Fasih's own, never the trainer's", "Trainer" not in (st.python_exe() or ""))
# the elevated part, run with a stand-in registry: every step done, and a failure reported with its step and reason
_reg = {}
class _Key:
    def __init__(s, path, view): s.path, s.view = path, view
    def __enter__(s): return s
    def __exit__(s, *a): pass
_fake = types.SimpleNamespace(HKEY_LOCAL_MACHINE=1, KEY_WRITE=2, KEY_ALL_ACCESS=4, KEY_READ=8, KEY_WOW64_64KEY=256,
    KEY_WOW64_32KEY=512, REG_SZ=1, CreateKeyEx=lambda root, path, r, acc: _Key(path, acc & 768),
    SetValueEx=lambda k, n, r, t, v: _reg.__setitem__((k.view, k.path, n), v))
sys.modules["winreg"] = _fake
import importlib, fasih_sapi_elevated as el
importlib.reload(el)
_w = tempfile.mkdtemp()
_here = os.path.join(_w, "addon", "sapi"); os.makedirs(_here)
for n in ("fasih_sapi_x64.dll", "fasih_sapi_x86.dll", "fasih_sapi_host.py"):
    open(os.path.join(_here, n), "w").write(n)
os.makedirs(os.path.join(_w, "addon", "synthDrivers", "fasih")); open(os.path.join(_w, "addon", "synthDrivers", "fasih", "__init__.py"), "w").write("x")
os.makedirs(os.path.join(_w, "py")); open(os.path.join(_w, "py", "python.exe"), "w").write("py")
_job = {"install": True, "here": _here, "addon": os.path.join(_w, "addon"), "shared": os.path.join(_w, "Shared"),
        "runtime": os.path.join(_w, "Shared", "host"), "python_dir": os.path.join(_w, "py"), "stamp": "abc",
        "clsid_voice": st.CLSID_VOICE, "clsid_list": st.CLSID_LIST, "enum_key": st.ENUM_KEY}
def _run_job(j):
    import base64
    j = dict(j, result=os.path.join(_w, "res.json"))
    sys.argv = ["x", base64.b64encode(json.dumps(j).encode()).decode()]
    el.step = "starting"; el.main(); return json.load(open(j["result"]))
_res = _run_job(_job)
_rt = _job["runtime"]
check("elevated install: succeeds", _res == {"ok": True})
check("elevated install: DLLs, driver, host and Python copied", all(os.path.isfile(os.path.join(_job["shared"], n)) for n in ("fasih_sapi_x64.dll", "fasih_sapi_x86.dll"))
      and os.path.isfile(os.path.join(_rt, "addon", "synthDrivers", "fasih", "__init__.py")) and os.path.isfile(os.path.join(_rt, "python", "python.exe"))
      and os.path.isfile(os.path.join(_rt, "addon", "sapi", "fasih_sapi_host.py")) and open(os.path.join(_rt, "stamp.txt")).read().strip() == "abc")
check("elevated install: both classes in both views, and TokenEnums", sum(1 for k in _reg if k[1].endswith("InprocServer32") and k[2] == "") == 4
      and any(k[0] == 512 and v.endswith("x86.dll") for k, v in _reg.items()) and sum(1 for k in _reg if k[2] == "CLSID") == 2)
check("elevated install: runs again over an earlier setup", _run_job(_job) == {"ok": True})
os.remove(os.path.join(_here, "fasih_sapi_x86.dll"))
_res = _run_job(_job)
check("elevated install: a failure names its step and reason", not _res["ok"] and _res["step"] == "copying fasih_sapi_x86.dll" and "No such file" in _res["error"])
shutil.rmtree(_w, ignore_errors=True)
root = tempfile.mkdtemp()
addon = os.path.join(root, "addons", "fasih")
for d, info in (("synthDrivers/fasih/data/voices/Riad", "name=Riad\nlanguage=Arabic\ngender=male\n"),
                ("synthDrivers/fasih/data/voices/Bdl", "name=Bdl\nlanguage=English\n"),
                ("../RHVoice-voice-fasih-nour/data", "name=Nour\nlanguage=Arabic\ngender=female\n"),
                ("../RHVoice-voice-fasih-bassam/data", "name=Bassam\nlanguage=ArabicEnglish\ngender=male\n"),
                ("../RHVoice-voice-fasih-gone/data", "name=Gone\nlanguage=Arabic\n")):
    p = os.path.normpath(os.path.join(addon, d))
    os.makedirs(p)
    open(os.path.join(p, "voice.info"), "w").write(info)
open(os.path.join(root, "addons", "RHVoice-voice-fasih-gone", "pendingRemove"), "w").close()
os.makedirs(os.path.join(root, "addons", "RHVoice-voice-fasih-nour.pendingInstall", "data"))
st.ADDON = addon
v = st.fasih_voices()
check("voices: Arabic and bilingual ones, bundled and installed, not English, not pending removal: %s" % v,
      v == [("Bassam", "ArabicEnglish", "male"), ("Nour", "Arabic", "female"), ("Riad", "Arabic", "male")])
check("bilingual voices are listed as Arabic and English", st.LCID["ArabicEnglish"] == "401;409")
shutil.rmtree(root)

# ---------- the host ----------
# 2.22: before the machine-wide copy is made, a bundled voice still without voice.data gets one from its base, but only
# with the settings the add-on was built with; a voice that has one is left alone
_fake = tempfile.mkdtemp()
_fd = os.path.join(_fake, "synthDrivers", "fasih", "data")
for _v, _have in (("A", False), ("B", True)):
    os.makedirs(os.path.join(_fd, "voices", _v, "24000")); os.makedirs(os.path.join(_fd, "variants", _v))
    open(os.path.join(_fd, "variants", _v, "base.data"), "wb").write(b"base-" + _v.encode())
    if _have:
        open(os.path.join(_fd, "voices", _v, "24000", "voice.data"), "wb").write(b"tuned")
os.makedirs(os.path.join(_fd, "voices", "Bdl", "24000"))
_q = os.path.join(_fd, "quality.txt")
_old_addon = st.ADDON
st.ADDON = _fake
open(_q, "w").write("clarity=60\nbreathiness=b0\nsharpening=0\nrepair=0\nms=1\n")
st.complete_voices()
check("other settings: nothing written for other programs", not os.path.exists(os.path.join(_fd, "voices", "A", "24000", "voice.data")))
open(_q, "w").write("clarity=50\nbreathiness=b0\nsharpening=0\nrepair=0\nms=1\n")
st.complete_voices()
check("built settings: a missing voice is written from its base",
      open(os.path.join(_fd, "voices", "A", "24000", "voice.data"), "rb").read() == b"base-A")
check("a voice that has its file keeps it", open(os.path.join(_fd, "voices", "B", "24000", "voice.data"), "rb").read() == b"tuned")
check("a voice without a base is left alone", not os.listdir(os.path.join(_fd, "voices", "Bdl", "24000")))
st.ADDON = _old_addon
shutil.rmtree(_fake, ignore_errors=True)

lib, ad = os.environ.get("FASIH_TEST_RHVOICE_LIB"), os.environ.get("FASIH_TEST_ADDON")
if lib and ad:
    cfg = tempfile.mkdtemp()
    dst = os.path.join(cfg, "addons", "fasih")
    shutil.copytree(ad, dst, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(dst, "manifest.ini"), "w").close()
    os.makedirs(os.path.join(dst, "sapi"), exist_ok=True)
    shutil.copy(os.path.join(SAPI, "fasih_sapi_host.py"), os.path.join(dst, "sapi"))
    open(os.path.join(cfg, "nvda.ini"), "w").write("[speech]\n    synth = fasih\n    [[fasih]]\n        readEmojis = False\n        rate = 10\n")
    p = subprocess.Popen([sys.executable, os.path.join(dst, "sapi", "fasih_sapi_host.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         env=dict(os.environ, FASIH_RHVOICE_LIB=lib, LOCALAPPDATA=cfg))

    def rd():
        h = p.stdout.read(5)
        return (h[:1], p.stdout.read(struct.unpack("<I", h[1:])[0])) if len(h) == 5 else (None, None)

    status = []

    def say(items, rid, cancel_at=0):
        p.stdin.write((json.dumps({"op": "speak", "id": rid, "rate": 50, "volume": 100, "items": items}) + "\n").encode()); p.stdin.flush()
        pcm, marks = b"", []
        while True:
            k, d = rd()
            if k is None:
                return None, marks
            if k == b"A":
                pcm += d
                if cancel_at and len(pcm) > cancel_at:
                    p.stdin.write(b'{"op":"cancel"}\n'); p.stdin.flush(); cancel_at = 0
            elif k == b"M":
                marks.append(struct.unpack("<i", d)[0])
            elif k == b"D":
                st = d[4] if len(d) > 4 else None
                status.append(st)
                return (pcm, marks) if struct.unpack("<i", d[:4])[0] == rid else (None, marks)

    k, d = rd()
    check("host starts and lists the voices", k == b"J" and json.loads(d)["voices"])
    check("host says its protocol version", json.loads(d).get("protocol") == 2)
    pcm, marks = say(["الله أكبر،", {"mark": 5}, "رسالة صوتية 0:05"], 1)
    check("speaks, with the mark in between", pcm and len(pcm) > 48000 and marks == [5])
    check("a spoken request ends with status 0", status[-1] == 0)
    pcm, _m = say(["هذا نص طويل جدا " * 30], 2, cancel_at=24000)
    check("a stop ends the request early", pcm is not None and len(pcm) < 48000 * 4)
    check("a stopped request ends with status 1", status[-1] == 1)
    pcm, _m = say(["مرحبا"], 3)
    check("speaks again after a stop", pcm and len(pcm) > 12000)
    log = open(os.path.join(cfg, "Fasih", "sapi", "host.log"), encoding="utf-8").read() if os.path.exists(os.path.join(cfg, "Fasih", "sapi", "host.log")) else ""
    check("what was read never reaches the host log", "مرحبا" not in log and "طويل" not in log)
    p.stdin.write(b'{"op":"quit"}\n'); p.stdin.flush()
    check("quits", p.wait(20) == 0)
    # 2.22: the add-on carries each bundled voice once (variants/<voice>/base.data); the host writes the missing voice.data
    vroot = os.path.join(dst, "synthDrivers", "fasih", "data")
    bundled = [v for v in os.listdir(os.path.join(vroot, "voices")) if os.path.isfile(os.path.join(vroot, "variants", v, "base.data"))]
    check("the host wrote each bundled voice from its base", bundled and all(
        open(os.path.join(vroot, "voices", v, "24000", "voice.data"), "rb").read() == open(os.path.join(vroot, "variants", v, "base.data"), "rb").read()
        for v in bundled))
    shutil.rmtree(cfg, ignore_errors=True)
else:
    print("skip the host (FASIH_TEST_RHVOICE_LIB and FASIH_TEST_ADDON not set)")

print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
