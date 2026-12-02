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

def vectors(path):
    """Cycles Vector pass -> (H,W,2) screen-space motion toward the NEXT frame, in pixels (x right, y down)."""
    d = read(path); k = [x for x in d if 'Vector' in x]
    if not k: return None
    if d[k[0]].ndim == 3: v = d[k[0]]
    else:
        ch = {x.rsplit('.', 1)[-1]: d[x] for x in k}; v = np.stack([ch['X'], ch['Y'], ch['Z'], ch['W']], -1)
    # Cycles stores (to-prev.x, to-prev.y, to-next.x, to-next.y) in pixels, y up; use the average velocity
    vx = (v[..., 2] - v[..., 0]) * 0.5; vy = -(v[..., 3] - v[..., 1]) * 0.5
    return np.stack([vx, vy], -1).astype(np.float32)
