import numpy as np, cv2
def agx(x):
    # AgX-like: log2 encode then sigmoid-ish contrast curve
    x=np.maximum(x,1e-10); mn,mx=-12.47393,4.026069
    l=np.clip((np.log2(x)-mn)/(mx-mn),0,1)
    y=l*l*l*(l*(l*6.0-15.0)+10.0)   # smootherstep contrast
    return np.clip(0.03+0.97*y,0,1)**1.12
def finish(rgb,z,env,fog=None,exposure=1.0,bloom=0.35,grade=None,vig=0.35,t=0.0,grain=0.012,seed=0):
    img=rgb[...,:3].astype(np.float32)*exposure
    H,W=img.shape[:2]
    if fog is not None and z is not None:
        col,dens,hgt=fog
        zz=np.minimum(z,20000.0)
        f=1-np.exp(-zz*dens)
        img=img*(1-f[...,None])+np.array(col,np.float32)*f[...,None]
    # bloom from bright areas (multi-scale)
    br=np.maximum(img-1.0,0)
    b=sum(cv2.GaussianBlur(br,(0,0),s)*w for s,w in [(W/240,0.5),(W/80,0.35),(W/30,0.25)])
    img=img+b*bloom
    out=np.clip((img*(2.51*img+0.03))/(img*(2.43*img+0.59)+0.14),0,1)
    if grade is None: grade=dict(lift=(0.004,0.007,0.012),gain=(1.0,0.98,0.94),sat=0.95)
    out=out**1.08
    l=out@np.array([0.2126,0.7152,0.0722],np.float32)
    out=l[...,None]+(out-l[...,None])*grade['sat']
    out=out*np.array(grade['gain'],np.float32)+np.array(grade['lift'],np.float32)*(1-out)
    yy,xx=np.ogrid[0:H,0:W]; r2=((xx-W/2)/(W/2))**2*0.55+((yy-H/2)/(H/2))**2*0.55
    out=out*(1-vig*np.clip(r2,0,1)**1.4)[...,None]
    if grain>0:
        rng=np.random.default_rng(seed); g=cv2.GaussianBlur(rng.standard_normal((H,W)).astype(np.float32),(0,0),0.6)
        out=out+g[...,None]*grain
    return np.clip(out*255+0.5,0,255).astype(np.uint8)

def vector_blur(rgb, vec, shutter=0.5, steps=12):
    """Per-pixel motion blur along Cycles motion vectors (shutter in frames). Gather-style, no holes."""
    H, W = rgb.shape[:2]; img = rgb[..., :3].astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    acc = np.zeros_like(img)
    for i in range(steps):
        t = (i / (steps - 1) - 0.5) * shutter
        acc += cv2.remap(img, xx + vec[..., 0] * t, yy + vec[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out = rgb.copy(); out[..., :3] = acc / steps; return out

TARGET = {'night': 0.10, 'interior': 0.13, 'dusk': 0.16, 'dawn': 0.17, 'golden': 0.18, 'overcast': 0.20, 'day': 0.20, 'storm': 0.12}
def auto_exposure(rgb, env, bias=1.0):
    """Camera-style exposure: scale so the scene's median luminance hits a per-lighting target.
    Measured on the linear render (before fog/tonemap); bright practicals stay bright, nothing gets blown wholesale."""
    L = rgb[..., :3].astype(np.float32) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    L = L[np.isfinite(L)]; med = float(np.median(L)) if L.size else 0.18
    return float(np.clip(TARGET.get(env, 0.16) / max(med, 1e-4), 0.05, 8.0)) * bias
