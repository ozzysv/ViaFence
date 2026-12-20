# ViaFence — GPL-3.0
"""Generate via centre paths from selected user graphics. KiCad Y increases down."""
import math
from collections import defaultdict
from shapely import LineString, MultiLineString, Polygon, get_parts, line_merge
from kipy.board_types import BoardLayer, BoardShape
from edge_fence import paths
from engine import MM

LAYERS = {BoardLayer.BL_Dwgs_User, BoardLayer.BL_Eco1_User, BoardLayer.BL_Eco2_User}


def read_guides(board, ids):
    items = {s.id.value:s for s in board.get_shapes() if s.id.value in ids}
    if set(items)!=ids or not all(isinstance(s, BoardShape) and s.layer in LAYERS for s in items.values()):
        raise ValueError("Select board graphics on User.Drawings, User.Eco1 or User.Eco2 only.")
    from bezier_ipc import recover
    return recover(board,items)


def join_guides(items):
    by_layer = defaultdict(list)
    for key in sorted(items):
        s = items[key]
        if s.layer not in LAYERS:
            raise ValueError("Unsupported Shape Fence layer.")
        by_layer[s.layer].extend(paths(s))
    guides = []
    for layer in sorted(by_layer):
        lines = by_layer[layer]
        if any(c.length<=0 or not c.is_simple for c in lines):
            raise ValueError("Check zero-length or self-intersecting guides.")
        merged = list(get_parts(line_merge(MultiLineString(lines))))
        if not MultiLineString(merged).is_simple:
            raise ValueError("Separate crossed or overlapping guides on the same layer.")
        ends = set()
        for line in merged:
            if not line.is_ring:
                a,b = line.coords[0],line.coords[-1]
                if a in ends or b in ends:
                    raise ValueError("Select unbranched paths. T/X junctions are unsupported.")
                ends.update((a,b))
                if b<a:
                    line = LineString(list(line.coords)[::-1])
            guides.append(line)
    if not guides:
        raise ValueError("No usable graphic paths.")
    return guides


def choices(guides):
    kinds={line.is_ring for line in guides}
    sides = {True: ['Inside','Outside'], False: ['Left','Right']}
    return ['On contour',*(sides[next(iter(kinds))] if len(kinds)==1 else []),'Both sides']


def routes(guides,cfg):
    mode=cfg.placement
    if mode not in choices(guides):
        raise ValueError("Placement is not supported for these paths.")
    if mode=='On contour':
        return guides
    distance=round(cfg.track_to_via_gap_mm*MM)
    if distance<=0:
        raise ValueError("Enter a positive centerline offset.")
    if mode=='Both sides' and 2*distance<round(cfg.via_diameter_mm*MM):
        raise ValueError("Both sides requires an offset of at least half the via diameter.")
    result=[]
    q=max(16,math.ceil(math.pi/4*math.sqrt(distance/500)))
    for guide in guides:
        for sign in ((-1,1) if mode=='Both sides' else (-1,) if mode in ('Inside','Left') else (1,)):
            if guide.is_ring:
                area=Polygon(guide).buffer(sign*distance,quad_segs=q)
                path=area.boundary
            else:
                # Shapely's positive offset is visually right in PCB coordinates.
                d=sign*distance*(-1 if cfg.reverse else 1)
                path=guide.offset_curve(d,quad_segs=q)
            if path.is_empty:
                raise ValueError("Offset removes a path. Reduce Offset.")
            for part in get_parts(path):
                if not isinstance(part,LineString) or not part.is_simple or part.length<1:
                    raise ValueError("Invalid offset path. Reduce Offset.")
                result.append(part)
    return result


def open_targets(line,spacing,staggered):
    # Choose the nearest uniform pitch and always include the two endpoints.
    ratio=line.length/(spacing*(2 if staggered else 1))
    n=max(1,int(ratio))
    n=min((n,n+1),key=lambda k:abs(line.length/k-spacing*(2 if staggered else 1)))
    for i in range(n+1):
        yield line.interpolate(line.length*i/n).coords[0]
