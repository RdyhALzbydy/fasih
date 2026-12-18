"""The administrator step of Fasih in other programs (2.22, audit H5): the setup script runs only if it is the one checked
when Windows asked, and files changed after that are not put in place. Runs on any system: the registry and the helper
programs are stood in for."""
import os, sys, types, json, base64, hashlib, subprocess, tempfile, shutil, importlib.util
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAPI = os.path.join(REPO, "addon_src", "sapi")
fails = 0


def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra)))
    fails += not ok


reg = {}
wr = types.ModuleType("winreg")
for n, v in dict(HKEY_LOCAL_MACHINE=1, HKEY_CURRENT_USER=2, KEY_WRITE=4, KEY_ALL_ACCESS=8, KEY_WOW64_64KEY=16,
                 KEY_WOW64_32KEY=32, REG_SZ=1).items():
    setattr(wr, n, v)


class _Key:
    def __init__(self, path): self.path = path
    def __enter__(self): return self
    def __exit__(self, *a): return False


wr.CreateKeyEx = lambda root, path, res, acc: _Key(path)
wr.SetValueEx = lambda k, name, res, typ, value: reg.__setitem__((k.path, name), value)
sys.modules["winreg"] = wr


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SAPI, name + ".py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


el = load("fasih_sapi_elevated")
el.run = lambda cmd: None
setup_src = open(os.path.join(SAPI, "fasih_sapi_setup.py"), encoding="utf-8").read()
ns = {"os": os, "hashlib": hashlib}
a = setup_src.index("def tree_digest(root):"); b = setup_src.index("def run_elevated(install):")
exec(setup_src[a:b], ns)

tmp = tempfile.mkdtemp()
src = os.path.join(tmp, "src"); here = os.path.join(src, "sapi"); addon = src; pydir = os.path.join(tmp, "py")
for d in (here, os.path.join(addon, "synthDrivers", "fasih", "data"), pydir):
    os.makedirs(d)
for f, c in {os.path.join(here, "fasih_sapi_x64.dll"): "x64", os.path.join(here, "fasih_sapi_x86.dll"): "x86",
             os.path.join(here, "fasih_sapi_host.py"): "host", os.path.join(addon, "synthDrivers", "fasih", "__init__.py"): "drv",
             os.path.join(addon, "synthDrivers", "fasih", "data", "v.bin"): "voice", os.path.join(pydir, "python.exe"): "py"}.items():
    open(f, "w").write(c)
check("both sides compute the same digest", ns["tree_digest"](os.path.join(addon, "synthDrivers")) == el.tree_digest(os.path.join(addon, "synthDrivers")))


def job(n):
    shared = os.path.join(tmp, "pd%d" % n)
    return {"install": True, "here": here, "addon": addon, "shared": shared, "runtime": os.path.join(shared, "host"),
            "python_dir": pydir, "stamp": "s", "clsid_voice": "{V}", "clsid_list": "{L}", "enum_key": "E",
            "digests": {"dlls": {d: ns["file_digest"](os.path.join(here, d)) for d in ("fasih_sapi_x64.dll", "fasih_sapi_x86.dll")},
                        "host": ns["file_digest"](os.path.join(here, "fasih_sapi_host.py")),
                        "driver": ns["tree_digest"](os.path.join(addon, "synthDrivers")), "python": ns["tree_digest"](pydir)}}


j = job(1); el.install(j)
rt = j["runtime"]
check("unchanged files are installed", open(os.path.join(rt, "addon", "synthDrivers", "fasih", "data", "v.bin")).read() == "voice"
      and open(os.path.join(j["shared"], "fasih_sapi_x64.dll")).read() == "x64" and os.path.isfile(os.path.join(rt, "python", "python.exe")))
j = job(2); reg.clear()
open(os.path.join(addon, "synthDrivers", "fasih", "__init__.py"), "w").write("changed after the user agreed")
try:
    el.install(j); err = None
except RuntimeError as e:
    err = str(e)
check("a driver changed after Windows asked is not installed", err and "driver" in err
      and not os.path.exists(os.path.join(j["runtime"], "addon")) and not reg, err)
open(os.path.join(addon, "synthDrivers", "fasih", "__init__.py"), "w").write("drv")
j = job(3); open(os.path.join(here, "fasih_sapi_x86.dll"), "w").write("swapped")
try:
    el.install(j); err = None
except RuntimeError as e:
    err = str(e)
check("a DLL changed after Windows asked is not put in place, and nothing is left beside it", err and not os.path.exists(os.path.join(j["shared"], "fasih_sapi_x86.dll")) and not [f for f in os.listdir(j["shared"]) if f.endswith(".new")] and not reg, (err, os.listdir(j["shared"])))

# installing again over an earlier install: the stamp it left could not be opened for writing on Windows (Errno 13),
# so it is replaced by a new file instead of being written over
j = job(4); el.install(j); reg.clear()
stamp = os.path.join(j["runtime"], "stamp.txt")
real_open = open


def no_overwrite(path, mode="r", *a, **k):
    if os.path.abspath(str(path)) == os.path.abspath(stamp) and "w" in mode:
        raise PermissionError(13, "Permission denied", path)
    return real_open(path, mode, *a, **k)


el.open = no_overwrite
j["stamp"] = "s2"
try:
    el.install(j); err = None
except Exception as e:
    err = "%s: %s" % (type(e).__name__, e)
del el.open
check("installing again replaces the stamp an earlier install left", err is None and open(stamp).read().strip() == "s2" and reg
      and not [f for f in os.listdir(j["runtime"]) if f.startswith("stamp.txt.")], (err, os.listdir(j["runtime"])))

# the command line's bootstrap runs the script only if it is the one checked
boot = ns.get("BOOTSTRAP") or ""
script = os.path.join(tmp, "s.py"); open(script, "w").write("import sys\nopen(sys.argv[1], 'w').write('ran')\n")
out = os.path.join(tmp, "out")
good = hashlib.sha256(open(script, "rb").read()).hexdigest()
r = subprocess.run([sys.executable, "-I", "-c", boot, script, good, out])
check("the checked setup script runs, with its own arguments", r.returncode == 0 and open(out).read() == "ran", r.returncode)
os.remove(out); open(script, "a").write("# replaced\n")
r = subprocess.run([sys.executable, "-I", "-c", boot, script, good, out])
check("a setup script changed after the check is not run", r.returncode == 3 and not os.path.exists(out), r.returncode)
check("the elevated command line uses the bootstrap", "-c \\\"%s\\\"" not in setup_src and '-c "%s"' in setup_src)
shutil.rmtree(tmp)
print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
