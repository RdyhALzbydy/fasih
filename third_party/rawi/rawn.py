import struct, numpy as np, sys

def read_rawn(path):
    """Return dict of arrays + header for a RAWN container (ver 1 fp32 / 2 fp16)."""
    d = {}
    with open(path,'rb') as f:
        assert f.read(4)==b'RAWN'
        ver,V,E,H,L,D = struct.unpack('<6I', f.read(24))
        d['ver'],d['V'],d['E'],d['H'],d['L'],d['D']=ver,V,E,H,L,D
        dt = '<f4' if ver==1 else '<f2'
        def rd(n):
            a=np.frombuffer(f.read(n*np.dtype(dt).itemsize),dtype=dt).astype(np.float32)
            assert a.size==n, (n,a.size)
            return a
        W={}
        W['emb']=rd(V*E).reshape(V,E)
        for l in range(L):
            for s,sfx in ((0,''),(1,'_reverse')):
                W[f'wih{l}{sfx}']=rd(4*H*E if l==0 else 4*H*2*H).reshape(4*H, E if l==0 else 2*H)
                W[f'whh{l}{sfx}']=rd(4*H*H).reshape(4*H,H)
                W[f'b{l}{sfx}']=rd(4*H)
        W['pw']=rd(2*H); W['pb']=rd(1); W['vw']=rd(D*2*H).reshape(D,2*H); W['vb']=rd(D)
    return d,W

if __name__=='__main__':
    d,W=read_rawn(sys.argv[1])
    print('header', {k:d[k] for k in ('ver','V','E','H','L','D')})
    tot=0
    for k,a in W.items():
        b=a.size*4; tot+=b
        print('%-14s %-10s %9d floats %9d B  absmax %.4f  mean|w| %.5f  frac|w|<1e-3 %.4f' % (k,a.shape,a.size,b,np.abs(a).max(),np.abs(a).mean(),(np.abs(a)<1e-3).mean()))
    print('total floats bytes', tot)
