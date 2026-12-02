"""Physically based rain element, composited the way VFX houses do it.

Drops live in WORLD space (engine coords, y up) and fall at terminal velocity with wind, so camera moves give
true parallax. Each frame, every drop is projected through that frame's camera; it is drawn as the streak it
sweeps during the shutter (real motion blur), hidden where the scene is nearer than the drop (depth occlusion),
coloured by the light around it (it picks up neon and windows), and softened when close (defocus).
"""
import numpy as np, cv2
from plate2d import basis, focal


class Rain:
    def __init__(self, centre, extent=(60, 40, 60), n=90000, speed=9.0, wind=(1.2, 0.0), seed=1, corridor=None):
        rng = np.random.default_rng(seed); self.c = np.asarray(centre, np.float32); self.ext = np.asarray(extent, np.float32)
        self.p0 = (rng.random((n, 3)).astype(np.float32) - 0.5) * self.ext
        if corridor is not None:   # alleys: rain only exists between the walls (|x| < half width), along the corridor
            self.p0[:, 0] = (rng.random(n).astype(np.float32) - 0.5) * corridor
        self.v = np.array([wind[0], -speed, wind[1]], np.float32) * (0.85 + 0.3 * rng.random((n, 1)).astype(np.float32))
        self.size = (0.6 + 0.8 * rng.random(n)).astype(np.float32)

    def positions(self, t):
        p = self.p0 + self.v * t
        p[:, 1] = (p[:, 1] + self.ext[1] / 2) % self.ext[1] - self.ext[1] / 2     # recycle drops that hit the ground
        return p + self.c

    def render(self, img, depth, eye, tgt, fov, t, shutter=0.5 / 30, intensity=1.0, cam_prev=None):
        """img: (H,W,3) linear float; depth: (H,W) planar depth or None. Returns img with rain composited."""
        H, W = img.shape[:2]; F = focal(fov, H)
        e, r, u, f = basis(eye, tgt)
        a = self.positions(t - shutter / 2); b = self.positions(t + shutter / 2)
        def proj(P):
            d = P - e.astype(np.float32); cz = d @ f.astype(np.float32)
            return d @ r.astype(np.float32) / np.maximum(cz, 1e-3) * F + W / 2, -(d @ u.astype(np.float32)) / np.maximum(cz, 1e-3) * F + H / 2, cz
        ax, ay, az = proj(a); bx, by, bz = proj(b)
        ok = (az > 0.3) & (bz > 0.3) & (((ax > -50) & (ax < W + 50) & (ay > -50) & (ay < H + 50)) | ((bx > -50) & (bx < W + 50) & (by > -50) & (by < H + 50)))
        if depth is not None:   # occlusion: keep drops in front of the scene at their screen position
            mx = np.clip(((ax + bx) / 2).astype(int), 0, W - 1); my = np.clip(((ay + by) / 2).astype(int), 0, H - 1)
            ok &= ((az + bz) / 2) < depth[my, mx] * 0.995
        idx = np.nonzero(ok)[0]
        # light around each drop: heavily blurred scene + a little sky, so drops glow near neon and lit windows
        glow = np.minimum(cv2.GaussianBlur(img, (0, 0), 18) * 1.2 + cv2.GaussianBlur(np.clip(img - 0.8, 0, None), (0, 0), 6) * 2.0 + 0.03, 4.0)
        layer = np.zeros((H, W, 3), np.float32)
        S = 4   # sub-pixel accuracy for cv2 line endpoints
        for i in idx:
            z = (az[i] + bz[i]) * 0.5
            near = max(0.0, 1.0 - z / 2.0)                               # very close drops: thick, soft, faint (defocus)
            thick = 1 + int(near * 6 * self.size[i])
            alpha = intensity * min(1.0, 2.0 / max(z, 0.6) ** 0.7) * (1 - 0.9 * near) * self.size[i] * 0.32
            cx = int(np.clip((ax[i] + bx[i]) / 2, 0, W - 1)); cy = int(np.clip((ay[i] + by[i]) / 2, 0, H - 1))
            col = glow[cy, cx] * alpha
            cv2.line(layer, (int(ax[i] * S), int(ay[i] * S)), (int(bx[i] * S), int(by[i] * S)), tuple(float(c) for c in col), thick, cv2.LINE_AA, 2)
        layer = cv2.GaussianBlur(layer, (0, 0), 0.6)
        mist = cv2.GaussianBlur(layer, (0, 0), 25) * 0.35                    # far rain reads as soft veil, not just streaks
        return img + layer + mist
