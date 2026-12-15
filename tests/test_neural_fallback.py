"""English neural voices (2.2): when the chosen English neural voice cannot start (its text reader or model missing or
damaged), the Latin text is read by Fasih's own English voice instead of being left out, and an English neural voice
is never taken as the main voice. Needs FASIH_TEST_RHVOICE_LIB (a Linux libRHVoice.so) and FASIH_TEST_ADDON (an
unpacked add-on); skipped otherwise."""
import os, sys, types, threading, importlib, tempfile, json, time, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
rl, ad = os.environ.get("FASIH_TEST_RHVOICE_LIB"), os.environ.get("FASIH_TEST_ADDON")
if not (rl and ad):
    print("skipped (FASIH_TEST_RHVOICE_LIB or FASIH_TEST_ADDON missing)"); sys.exit(0)
fails = 0
def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra))); fails += not ok
tmp=tempfile.mkdtemp(); nb=os.path.join(tmp,"cfg","Fasih-config","neural")
for d in ("text","models","vocoders","espeak/espeak-ng-data"): os.makedirs(os.path.join(nb,d),exist_ok=True)
files={"libonnxruntime.so":"bogus","text/__init__.py":"","models/en-mixer128.onnx":"x","models/en-mixer128.json":json.dumps({"phoneme_id_map":{}}),
       "vocoders/v.onnx":"x","espeak/espeak-ng.dll":"x","espeak/espeak-ng-data/phontab":"x"}
for f,c in files.items(): open(os.path.join(nb,f),"w").write(c)
sys.path.insert(0,os.path.join(REPO,"addon_src","synthDrivers","fasih"))
import neural
neural.write_manifest(nb,{"runtime":{"files":["libonnxruntime.so","text/__init__.py"],"library":"libonnxruntime.so"},
  "espeak":{"files":["espeak/espeak-ng.dll","espeak/espeak-ng-data/phontab"],"library":"espeak/espeak-ng.dll","folder":"espeak"},
  "models":{"en-mixer128":{"files":["models/en-mixer128.onnx","models/en-mixer128.json"],"speakers":["LJ"],"short":"Mixer English","lang":"en","symbols":"models/en-mixer128.json"}},
  "vocoders":{"v":{"files":["vocoders/v.onnx"],"rate":22050}}})
os.environ["FASIH_NEURAL_HOST"]=os.path.join(REPO,"addon_src","neural_host","neural_host")
os.environ["FASIH_NVDA_CONFIG"]=os.path.join(tmp,"cfg"); os.environ["LOCALAPPDATA"]=tmp
sys.path.insert(0,os.path.join(ad,"sapi"))
import fasih_sapi_host as h
h.install_stand_ins()
class Point:
    def __init__(self): self.handlers=[]
    def register(self,f): self.handlers.append(f)
    def unregister(self,f): self.handlers.remove(f)
    def notify(self,**kw):
        for f in list(self.handlers): f(**kw)
done=Point(); sys.modules["synthDriverHandler"].synthDoneSpeaking=done
pkg=types.ModuleType("synthDrivers"); pkg.__path__=[os.path.join(ad,"synthDrivers")]; sys.modules["synthDrivers"]=pkg
fasih=importlib.import_module("synthDrivers.fasih"); fasih.getLibraryPaths=lambda:[rl]; fasih._apply_quality=lambda st,packs_only=False:None
convert=importlib.import_module("synthDrivers.fasih.convert")
t=convert.Target(); s=convert.new_synth(t)
s._neural.base=nb
def speak(text,sec):
    ev=threading.Event(); convert.configure(s,"Aseel",sec,50,50,50)
    p=s._SynthDriver__player; rates=[]; o=p.set_sample_rate; p.set_sample_rate=lambda r:(rates.append(r),o(r))
    f=lambda synth=None: ev.set(); done.register(f); t0=time.time(); s.speak([text]); ok=ev.wait(60); done.unregister(f); p.set_sample_rate=o
    return ok, rates, round(time.time()-t0,2), s._secondary_profile()
en = "neural:en-mixer128:0"
check("the English neural voice is offered as a secondary voice", en in s._get_availableSecondaryvoices())
for i in range(2):
    ok, rates, secs, sec = speak("ذهب الطالب إلى المدرسة، وقال: Hello my friend.", en)
    check("a broken English neural voice: the sentence ends and its Latin text is read by the English voice: %s" % rates,
          ok and sec == en and 22050 not in rates and len(rates) >= 2)
s._set_voice(en)
check("an English neural voice is not taken as the main voice", s._get_voice() != en)
s.terminate()
shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
