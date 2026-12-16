"""Fasih in other programs: the part that needs administrator rights (2.2).

Run by fasih_sapi_setup.run_elevated with Windows' permission, by Fasih's own Python:
    python.exe fasih_sapi_elevated.py JOB
JOB is the job in JSON, base64-encoded (or a path to a JSON file, for tests); the result is written to the job's
"result" file in ProgramData as {"ok": true} or {"ok": false, "step": ..., "error": ...}, so a failure is reported with its step and Windows' own reason.
Each step is done here in Python rather than by a batch file, so nothing depends on how cmd.exe parses a line."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import winreg

NO_WINDOW = 0x08000000
step = "starting"


def run(cmd):
    """A helper program whose failure is not fatal (stopping old hosts, tightening permissions)."""
    try:
        subprocess.run(cmd, creationflags=NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    except Exception:
        pass


def put_aside(path):
    """A file or folder in use (a program speaking with Fasih) cannot be replaced but can be renamed."""
    if not os.path.exists(path):
        return
    try:
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
        return
    except OSError:
        pass
    for i in range(1000):
        aside = "%s.%d.old" % (path, i)
        if not os.path.exists(aside):
            os.replace(path, aside)
            return


def clean_old(folder):
    """Removes what put_aside left there before, when nothing uses it any more."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for n in names:
        if n.endswith(".old"):
            p = os.path.join(folder, n)
            try:
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            except OSError:
                pass


def reg_set(path, name, value, view):
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_WRITE | view) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def reg_delete_tree(path, view):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_ALL_ACCESS | view) as k:
            while True:
                try:
                    sub = winreg.EnumKey(k, 0)
                except OSError:
                    break
                reg_delete_tree(path + "\\" + sub, view)
        winreg.DeleteKeyEx(winreg.HKEY_LOCAL_MACHINE, path, view, 0)
    except FileNotFoundError:
        pass


def tree_digest(root):
    """The same as fasih_sapi_setup.tree_digest: one SHA-256 over every file under root."""
    h = hashlib.sha256()
    for d, dirs, files in os.walk(root):
        dirs.sort()
        for n in sorted(files):
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                fh = hashlib.sha256(f.read()).hexdigest()
            h.update(("%s\0%s\n" % (os.path.relpath(p, root).replace(os.sep, "/"), fh)).encode("utf-8"))
    return h.hexdigest()


def file_digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def new_addon_path(runtime):
    return os.path.join(runtime, "addon.new")


def verified(path, want, what):
    """2.22: a copy now in the administrator-owned folder is what the user agreed to install, or it is removed."""
    if not want:
        return
    got = tree_digest(path) if os.path.isdir(path) else file_digest(path)
    if got != want:
        put_aside(path)
        raise RuntimeError("%s changed after Windows asked; nothing was installed" % what)


def write_stamp(runtime, stamp):
    """2.22: the stamp is written as a new file and put in place of the old one, which is never opened. Writing over the
    stamp an earlier install left was refused on Windows (Errno 13); the folder, which administrators own, still lets
    the old file be replaced, or put aside when something holds it."""
    path = os.path.join(runtime, "stamp.txt")
    new = path + ".new"
    put_aside(new)
    with open(new, "w", encoding="ascii") as f:
        f.write(stamp + "\n")
    last = None
    for attempt in range(5):
        try:
            os.replace(new, path)
            return
        except OSError as e:
            last = e
        try:
            put_aside(path)
        except OSError as e:
            last = e
        time.sleep(0.2 * (attempt + 1))
    put_aside(new)
    raise last


VIEWS = ((winreg.KEY_WOW64_64KEY, "fasih_sapi_x64.dll"), (winreg.KEY_WOW64_32KEY, "fasih_sapi_x86.dll"))


def install(j):
    global step
    shared, runtime = j["shared"], j["runtime"]
    step = "making " + shared
    os.makedirs(shared, exist_ok=True)
    clean_old(shared)
    clean_old(os.path.dirname(runtime))
    step = "stopping old hosts"
    run(["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.Path -like '%s\\*' } | Stop-Process -Force" % runtime])
    # only administrators and the system may change the folder; users and programs read and run it
    run(["icacls", shared, "/inheritance:r", "/grant:r", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F",
         "*S-1-5-32-545:(OI)(CI)RX", "/T", "/Q", "/C"])
    # 2.22: everything is copied under a new name first and checked there (the folder only administrators can change),
    # and put in place only when it is what the user agreed to install
    dg = j.get("digests") or {}
    staged = []
    try:
        for _view, dll in VIEWS:
            step = "copying " + dll
            new = os.path.join(shared, dll + ".new")
            put_aside(new)
            shutil.copy2(os.path.join(j["here"], dll), new)
            verified(new, (dg.get("dlls") or {}).get(dll), dll)
            staged.append((new, os.path.join(shared, dll)))
        step = "copying the driver"
        os.makedirs(runtime, exist_ok=True)
        new_addon = new_addon_path(runtime)
        put_aside(new_addon)
        shutil.copytree(os.path.join(j["addon"], "synthDrivers"), os.path.join(new_addon, "synthDrivers"))
        verified(os.path.join(new_addon, "synthDrivers"), dg.get("driver"), "the driver")
        os.makedirs(os.path.join(new_addon, "sapi"), exist_ok=True)
        shutil.copy2(os.path.join(j["here"], "fasih_sapi_host.py"), os.path.join(new_addon, "sapi", "fasih_sapi_host.py"))
        verified(os.path.join(new_addon, "sapi", "fasih_sapi_host.py"), dg.get("host"), "the host")
        staged.append((new_addon, os.path.join(runtime, "addon")))
        step = "copying Python"
        new_py = os.path.join(runtime, "python.new")
        put_aside(new_py)
        shutil.copytree(j["python_dir"], new_py)
        verified(new_py, dg.get("python"), "Python")
        staged.append((new_py, os.path.join(runtime, "python")))
    except BaseException:
        for new, _dst in staged:
            put_aside(new)          # nothing half-checked is left beside the installed files
        for new in [os.path.join(shared, dll + ".new") for _v, dll in VIEWS] + [new_addon_path(runtime), os.path.join(runtime, "python.new")]:
            put_aside(new)
        raise
    step = "putting the new files in place"
    for new, dst in staged:
        put_aside(dst)
        os.replace(new, dst)
    step = "writing the version stamp"
    write_stamp(runtime, j["stamp"])
    step = "registry"
    reg_set(r"SOFTWARE\Fasih\SAPI", "Python", os.path.join(runtime, "python", "python.exe"), winreg.KEY_WOW64_64KEY)
    reg_set(r"SOFTWARE\Fasih\SAPI", "Host", os.path.join(runtime, "addon", "sapi", "fasih_sapi_host.py"), winreg.KEY_WOW64_64KEY)
    for view, dll in VIEWS:
        for clsid in (j["clsid_voice"], j["clsid_list"]):
            base = "SOFTWARE\\Classes\\CLSID\\" + clsid
            reg_set(base, "", "Fasih", view)
            reg_set(base + "\\InprocServer32", "", os.path.join(shared, dll), view)
            reg_set(base + "\\InprocServer32", "ThreadingModel", "Both", view)
        reg_set(j["enum_key"], "CLSID", j["clsid_list"], view)


def remove(j):
    global step
    step = "registry"
    for view, _dll in VIEWS:
        for clsid in (j["clsid_voice"], j["clsid_list"]):
            reg_delete_tree("SOFTWARE\\Classes\\CLSID\\" + clsid, view)
        reg_delete_tree(j["enum_key"], view)
    reg_delete_tree(r"SOFTWARE\Fasih\SAPI", winreg.KEY_WOW64_64KEY)
    step = "removing the host copy"
    run(["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.Path -like '%s\\*' } | Stop-Process -Force" % j["runtime"]])
    put_aside(j["runtime"])


def main():
    import base64
    arg = sys.argv[1]
    result = {"ok": False, "step": step, "error": "did not finish"}
    j = {}
    try:
        if os.path.isfile(arg):
            with open(arg, encoding="utf-8") as f:
                j = json.load(f)
        else:
            j = json.loads(base64.b64decode(arg).decode("utf-8"))
        (install if j["install"] else remove)(j)
        result = {"ok": True}
    except BaseException as e:
        result = {"ok": False, "step": step, "error": "%s: %s" % (type(e).__name__, e), "trace": traceback.format_exc()}
    for path in (j.get("result"), j.get("result_fallback")):
        if not path:
            continue
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(result, f)
            break
        except OSError:
            pass
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
