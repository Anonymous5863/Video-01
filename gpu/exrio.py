import OpenEXR, numpy as np
def read(path):
    f=OpenEXR.File(path)
    out={}
    for part in f.parts:
        for name,ch in part.channels.items():
            out[name]=np.asarray(ch.pixels)
    return out
def beauty_depth(path):
    d=read(path)
    keys=list(d)
    rgb=None; z=None
    for k in keys:
        if k.endswith('Combined.RGBA') or k.endswith('Combined') or k=='RGBA': rgb=d[k]
        if 'Depth' in k or k.endswith('.Z') or k=='Z': z=d[k]
    if rgb is None:
        cand=[k for k in keys if 'Combined' in k]
        if cand and d[cand[0]].ndim==2: rgb=np.stack([d[c] for c in sorted(cand) if c.endswith(('R','G','B'))],-1)
    return rgb,z,keys
