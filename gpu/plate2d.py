"""2.5D camera projection: animate a small camera move from ONE path-traced plate (RGB + depth).

The plate is rendered larger than the output (e.g. 4K with overscan for a 1080p shot). Every plate pixel is
lifted to 3D with its depth, re-projected into each frame's camera, and splatted back-to-front, so nearer
surfaces win. Because the plate has ~4 samples per output pixel, holes are rare; the few disocclusion gaps
are filled from their surroundings. Camera conventions match bshot/bcity (engine coords, y up).
"""
import numpy as np, cv2


def basis(eye, tgt):
    e = np.asarray(eye, np.float64); f = np.asarray(tgt, np.float64) - e; f /= np.linalg.norm(f)
    r = np.cross(f, [0.0, 1.0, 0.0]); r /= np.linalg.norm(r); u = np.cross(r, f)
    return e, r, u, f


def focal(fov_deg, H):
    return (H / 2.0) / np.tan(np.radians(fov_deg) / 2.0)


class Plate:
    def __init__(self, rgb, z, eye, tgt, fov):
        """rgb (H,W,3) linear, z (H,W) planar depth from Cycles, camera that rendered it (fov = vertical, degrees)."""
        H, W = z.shape; self.H, self.W = H, W
        e, r, u, f = basis(eye, tgt); F = focal(fov, H)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        zz = np.minimum(z.astype(np.float32), 30000.0)
        x = (xx + 0.5 - W / 2) / F * zz; y = -(yy + 0.5 - H / 2) / F * zz
        P = e[None] + x.reshape(-1, 1) * r + y.reshape(-1, 1) * u + zz.reshape(-1, 1) * f
        order = np.argsort(-zz.reshape(-1), kind='stable')       # far -> near: painter's order, valid for small moves
        self.P = P[order].astype(np.float32); self.C = rgb[..., :3].reshape(-1, 3)[order].astype(np.float32)
        self.sky = (zz.reshape(-1)[order] >= 29999.0)

    def view(self, eye, tgt, fov, W, H):
        e, r, u, f = basis(eye, tgt); F = focal(fov, H)
        d = self.P - e.astype(np.float32)
        cx, cy, cz = d @ r.astype(np.float32), d @ u.astype(np.float32), d @ f.astype(np.float32)
        ok = cz > 0.05
        px = (cx[ok] / cz[ok] * F + W / 2).astype(np.int32); py = (-cy[ok] / cz[ok] * F + H / 2).astype(np.int32)
        ins = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        idx = (py[ins] * W + px[ins])
        zc = cz[ok][ins]; col = self.C[ok][ins]
        front = np.full(H * W, np.inf, np.float32); front[idx] = zc          # painter's order: last write = nearest
        keep = zc <= front[idx] * 1.03 + 0.05                                  # every sample on the front surface
        n = np.bincount(idx[keep], minlength=H * W).astype(np.float32); hit = n > 0
        img = np.stack([np.bincount(idx[keep], col[keep, c], minlength=H * W) for c in range(3)], -1) / np.maximum(n, 1)[:, None]
        dep = np.where(hit, front, 0.0).astype(np.float32)
        img = img.astype(np.float32).reshape(H, W, 3); dep = dep.reshape(H, W); hole = ~hit.reshape(H, W)
        if hole.any():  # fill the few gaps from their neighbourhood (push-pull: blur of valid pixels / blur of mask)
            m = (~hole).astype(np.float32)
            for s in (1.0, 2.5, 6.0):
                num = cv2.GaussianBlur(img * m[..., None], (0, 0), s); den = cv2.GaussianBlur(m, (0, 0), s)
                fill = num / np.maximum(den[..., None], 1e-6)
                dnum = cv2.GaussianBlur(dep * m, (0, 0), s); dfill = dnum / np.maximum(den, 1e-6)
                g = hole & (den > 0.05)
                img[g] = fill[g]; dep[g] = dfill[g]; m = np.maximum(m, g.astype(np.float32)); hole &= ~g
                if not hole.any(): break
        return img, dep, float((~hit).mean())
