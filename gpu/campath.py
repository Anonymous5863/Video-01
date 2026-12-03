"""Camera paths: eased, smooth through every key (no bpy, so tools can preview paths)."""


def ease(u, mode='inout'):
    if mode == 'linear': return u
    if mode == 'out': return 1 - (1 - u) ** 3
    return u * u * u * (u * (u * 6 - 15) + 10)  # smootherstep: no jerk at either end


def lerp(a, b, u): return [a[i] + (b[i] - a[i]) * u for i in range(3)]


def _cr(p0, p1, p2, p3, f):  # centripetal-ish Catmull-Rom: smooth through every key, no velocity kinks
    return [0.5 * (2 * p1[i] + (-p0[i] + p2[i]) * f + (2 * p0[i] - 5 * p1[i] + 4 * p2[i] - p3[i]) * f * f
                   + (-p0[i] + 3 * p1[i] - 3 * p2[i] + p3[i]) * f ** 3) for i in range(len(p1))]


def cam_at(job, u):
    keys = job['cam']
    if len(keys) == 1: return keys[0]
    uu = ease(u, job.get('ease', 'inout')) * (len(keys) - 1)
    i = min(int(uu), len(keys) - 2); f = uu - i
    if len(keys) == 2:
        a, b = keys; return lerp(a[0], b[0], f), lerp(a[1], b[1], f), a[2] + (b[2] - a[2]) * f
    P = [list(k[0]) + list(k[1]) + [k[2]] for k in keys]
    q = _cr(P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)], f)
    return q[0:3], q[3:6], q[6]


