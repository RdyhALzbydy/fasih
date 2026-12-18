"""The native output stage (fasih_audio) gives the same samples as loudness.py's Python code."""
import sys, os, random, array, importlib.util, time
spec=importlib.util.spec_from_file_location("ld",os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","addon_src","loudness.py")); L=importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
if not L._get_native():
    print("skipped: build fasih_audio first (FASIH_AUDIO_LIB)"); sys.exit(0)
random.seed(1)
def sig(n):
    a=array.array("h"); ph=0
    for i in range(n):
        ph+=random.random()*0.3; v=int(32767*random.choice([0.01,0.5,1.0,1.4])*__import__('math').sin(ph)) if i%5000>300 else 0
        a.append(max(-32768,min(32767,v)))
    return a
tot=0
for trial in range(30):
    a=sig(random.randint(1,30000)); data=a.tobytes()
    outs=[]
    for native in (True, False):
        o=L.Output(random.choice([0,6.0,9.0]) if False else 6.0)
        if not native: o._n=None; o.reset()
        o.trim_enabled=False; res=b""; i=0
        cuts=random.Random(trial)
        while i<len(data):
            k=cuts.randint(1,9000)*2; res+=o.process(data[i:i+k]); i+=k
            if cuts.random()<0.1: res+=o.flush()
        res+=o.flush(); outs.append(res)
    assert outs[0]==outs[1], trial; tot+=len(outs[0])
print("identical over",tot//2,"samples")
