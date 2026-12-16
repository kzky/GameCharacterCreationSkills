"""Inspect a single UV tile without touching edit selection. Blender + numpy."""
import numpy as np


def read_uv(layer):
    a = np.empty(len(layer.uv) * 2, dtype='f')
    layer.uv.foreach_get('vector', a)
    return a.reshape((-1, 2))


def triangles(mesh, layer):
    uv = read_uv(layer)
    ids = np.empty(3 * len(mesh.loop_triangles), dtype='i')
    mesh.loop_triangles.foreach_get('loops', ids)
    return uv[ids.reshape((-1, 3))].astype(float)


def inspect(t, check_overlap=True, conflicts=None):
    """Strict interior intersection via separating axes, allowing shared borders."""
    if not len(t) or not np.isfinite(t).all():
        return dict(valid=False, reason="empty or non-finite UVs")
    edge = np.roll(t, -1, 1) - t
    area = abs(edge[:, 0, 0]*edge[:, 1, 1] - edge[:, 0, 1]*edge[:, 1, 0]) / 2
    bad = int((area < 1e-14).sum())
    outside = int(((t < -1e-6) | (t > 1.000001)).any(axis=(1, 2)).sum())
    stats = dict(triangles=len(t), degenerate=bad, outside=outside,
                 area=float(area.sum()), overlap=None, valid=not (bad or outside))
    if (not stats['valid'] and conflicts is None) or not check_overlap:
        return stats
    lo, hi = t.min(axis=1), t.max(axis=1)
    axes = edge[:, :, ::-1].copy()
    axes[:, :, 0] *= -1
    axes /= np.maximum(np.linalg.norm(axes, axis=2, keepdims=True), 1e-30)
    # Sweep X, batch candidate pairs. Stop at the first conflict.
    order = lo[:, 0].argsort()
    ends = np.searchsorted(lo[order, 0], hi[order, 0] - 1e-9)
    def intersect(pairs):
        a, b = np.asarray(pairs).T
        normals = np.concatenate((axes[a], axes[b]), axis=1).transpose(0, 2, 1)
        x, y = t[a] @ normals, t[b] @ normals
        # Subdivision can differ by two float32 ULPs on shared UV edges.
        eps = 2*np.finfo(np.float32).eps
        hit = ((x.max(1) > y.min(1)+eps) & (y.max(1) > x.min(1)+eps)).all(1)
        if hit.any():
            stats.update(overlap=list(map(int, pairs[np.argmax(hit)])), valid=False)
            if conflicts is not None:
                conflicts.extend(zip(a[hit],b[hit]))
                return False
            return True
        return False
    pairs = []
    for i, a in enumerate(order):
        b = order[i+1:ends[i]]
        if len(b):
            b = b[(hi[b, 1] > lo[a, 1]+1e-9) & (lo[b, 1] < hi[a, 1]-1e-9)]
            pairs.extend((a, j) for j in b)
        if len(pairs) >= 8192:
            if intersect(pairs):
                return stats
            pairs.clear()
    if pairs:
        intersect(pairs)
    return stats
