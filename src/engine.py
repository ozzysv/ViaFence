# Copyright 2026 ozzy_sv https://github.com/ozzysv
#
# original plugin         https://github.com/ozzysv/ViaFence
#
# GPL-3.0 license

import json
import math
import os

from shapely import Point, LineString, Polygon, STRtree, union_all
from collections import defaultdict, Counter
def _closed_primitive_targets(prim, spacing):
    """Generate evenly spaced targets around one closed boundary contour.

    The contour perimeter is divided into an integer number of equal
    stations.  Prefer a station pitch within +/-5% of the requested
    spacing and, among those choices, the pitch closest to it.  If the
    tolerance cannot be met, still use the closest integer division so
    the closing gap is identical to every other gap.
    """
    if prim is None or not prim.get("closed", False):
        return []

    perimeter = float(prim.get("length", 0.0))
    requested = float(spacing)
    if perimeter <= 1e-6 or requested <= 0.0:
        return []

    ratio = perimeter / requested
    # The optimum integer N must lie at one of the integers nearest P/S.
    # Include neighbours as a small guard against floating-point ties.
    base = max(1, int(math.floor(ratio)))
    candidates = sorted({max(1, base + delta) for delta in (-1, 0, 1, 2)})

    lo = requested * 0.95
    hi = requested * 1.05
    within_tolerance = [
        n for n in candidates
        if lo <= (perimeter / n) <= hi
    ]
    pool = within_tolerance if within_tolerance else candidates
    via_count = min(
        pool,
        key=lambda n: (abs((perimeter / n) - requested), abs(n - ratio), n)
    )

    actual_spacing = perimeter / via_count
    return [
        (prim, prim["point_at"](actual_spacing * i), actual_spacing * i)
        for i in range(via_count)
    ]


MM = 1000000

def arc_points(a, m, b):
    """Chord sagitta at most 250 nm. Work relative to the first point."""
    x,y = a
    u,v = m[0]-x, m[1]-y
    w,z = b[0]-x, b[1]-y
    d = 2*(u*z-v*w)
    if not d:
        raise ValueError("Degenerate arc")
    cx = x+((u*u+v*v)*z-(w*w+z*z)*v)/d
    cy = y+((w*w+z*z)*u-(u*u+v*v)*w)/d
    r = math.hypot(x-cx,y-cy)
    start = math.atan2(y-cy,x-cx)
    turn = math.copysign(math.tau,d)
    sweep = (math.atan2(b[1]-cy,b[0]-cx)-start)%turn
    step = min(math.pi/90, math.sqrt(8*250/r))
    n = max(2,math.ceil(abs(sweep)/step))
    if n > 100000:
        raise ValueError("Arc too complex")
    return [a]+[(cx+r*math.cos(start+sweep*i/n),cy+r*math.sin(start+sweep*i/n))
                for i in range(1,n)]+[b]


def expand(g, radius):
    # Circumscribed buffer protects the requested clearance between chords.
    # A rounded join with one chord can span up to 1.5 nominal steps.
    n = max(16, math.ceil(math.pi/4*math.sqrt(radius/500)))
    return g.buffer((radius+2)/math.cos(1.5*math.pi/(4*n)),quad_segs=n)


def track(points, width):
    arc = len(points)==3
    return expand(LineString(arc_points(*points) if arc else points),
                  width/2+(251 if arc else 0))


def graph_stats(edges):
    adj = defaultdict(list)
    for a,b in edges:
        adj[a].append(b)
        adj[b].append(a)
    remaining = set(adj)
    components = loops = branches = 0
    while remaining:
        components += 1
        stack = [remaining.pop()]
        ends = 0
        while stack:
            node = stack.pop()
            if len(adj[node]) != 2:
                ends += len(adj[node])
            for v in adj[node]:
                if v in remaining:
                    remaining.remove(v)
                    stack.append(v)
        loops += int(not ends)
        branches += ends//2 if ends else 1
    return dict(components=components,loops=loops,branches=branches,
                junctions=sum(len(v)>2 for v in adj.values()))


def plan(owners, obstacles, cfg, clearance, edge=None, guides=None):
    """All geometry in nm. Obstacle tuples contain kind, shape and via radius."""
    spacing,gap,diam,drill = [round(MM*x) for x in
        (cfg.spacing_mm,cfg.track_to_via_gap_mm,cfg.via_diameter_mm,cfg.via_drill_mm)]
    if (not owners and edge is None) or not (spacing>0 and gap>=0 and 0<drill<diam and clearance>=0):
        raise ValueError("Invalid selection or dimensions")
    radius = diam/2
    if guides is not None:
        from shape_fence import routes
        material,_ = edge[:2]
        boundary=material.boundary
        gap=math.ceil(cfg.edge_clearance_mm*MM)+edge[2]
        curves=routes(guides,cfg)
    elif edge is None:
        copper = union_all(owners)
        area = expand(copper,gap+radius)
    else:
        from edge_fence import inset
        material,chosen = edge[:2]
        boundary = material.boundary
        gap+=edge[2]
        area,offset = inset(edge,gap+radius)
    if guides is None:
        parts = [area] if area.geom_type=='Polygon' else list(area.geoms)
        curves = [ring for part in parts for ring in [part.exterior,*part.interiors]]
    tree = STRtree([g for _,g,_ in obstacles])
    search = radius+max([gap,clearance]+[r for _,_,r in obstacles])
    cells = defaultdict(list)
    placed, rejected, rings = [], [], []
    def check(pt):
        x,y = pt
        p = Point(pt)
        if edge is not None:
            if not material.contains(p) or boundary.distance(p)<radius+gap+250:
                return 'E'
        elif copper.distance(p)<radius+gap-1:
            return 'T'
        for i in tree.query(p.buffer(search+1).envelope):
            kind,shape,r = obstacles[i]
            margin = r if kind=='V' else max(clearance,gap) if kind=='P' and edge is None else clearance
            if shape.distance(p) < radius+margin:
                return kind
        h,k = x//diam,y//diam
        for a in range(h-1,h+2):
            for b in range(k-1,k+2):
                for other in cells.get((a,b),()):
                    if math.dist(pt,other)<diam:
                        return 'D' if pt==other else 'V'
        cells[h,k].append(pt)
        return None
    count = 0
    for ring in curves:
        rings.append(ring)
        count += math.ceil(ring.length/spacing)+1
        if count>200000:
            raise ValueError("Too many targets. Increase spacing.")
        if ring.is_ring:
            prim=dict(closed=True,length=ring.length,point_at=lambda d:ring.interpolate(d).coords[0])
            targets=(xy for i,(_,xy,_) in enumerate(_closed_primitive_targets(prim,spacing))
                     if not cfg.staggered or i%2==0)
        else:
            from shape_fence import open_targets
            targets=open_targets(ring,spacing,cfg.staggered)
        for xy in targets:
            pt=tuple(map(round,xy))
            if edge is not None and guides is None and chosen.distance(Point(pt))>offset+2:
                continue
            reason=check(pt)
            if reason:
                rejected.append((pt,reason))
            else:
                placed.append(pt)
    return placed,rejected,rings
