# ViaFence — GPL-3.0
"""Board material from Edge.Cuts centerlines. All geometry is in nanometres."""
import json
import math
from pathlib import Path
from shapely import LineString, MultiLineString, Polygon, box, line_merge, get_parts
from kipy.board_types import (BoardLayer, BoardSegment, BoardArc, BoardCircle,
                              BoardRectangle, BoardPolygon, BoardBezier)
from kipy.geometry import PolygonWithHoles
from engine import arc_points, MM

EDGE = BoardLayer.BL_Edge_Cuts


def edge_minimum(board):
    """Read the saved project only. None means no known project rule."""
    project = board.document.project
    folder = Path(project.path)
    name = Path(project.name).name
    candidates = []
    if folder.is_absolute():
        if folder.suffix == '.kicad_pro':
            candidates.append(folder)
        elif name:
            candidates.append(folder / (name if name.endswith('.kicad_pro') else name+'.kicad_pro'))
    pcb = Path(board.name)
    if pcb.is_absolute():
        candidates.append(pcb.with_suffix('.kicad_pro'))
    for path in candidates:
        try:
            rules = json.loads(path.read_text(encoding='utf-8-sig'))['board']['design_settings']['rules']
            val = float(rules['min_copper_edge_clearance'])
            if math.isfinite(val) and val >= 0:
                return val
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return None


def xy(point):
    return point.x, point.y


def bezier(a,b,c,d,depth=0):
    if a==b==c==d:
        return [a,d]
    chord = LineString([a,d])
    from shapely import Point
    if a != d and max(chord.distance(Point(p)) for p in (b,c)) <= 250:
        return [a,d]
    if depth >= 18:
        raise ValueError('Edge.Cuts curve exceeds the subdivision limit.')
    def mid(x,y):
        return ((x[0]+y[0])/2,(x[1]+y[1])/2)
    ab,bc,cd = mid(a,b),mid(b,c),mid(c,d)
    l,r = mid(ab,bc),mid(bc,cd)
    m = mid(l,r)
    return bezier(a,ab,l,m,depth+1)[:-1]+bezier(m,r,cd,d,depth+1)


def paths(shape):
    from ipc_adapter import vertices
    if isinstance(shape,BoardSegment):
        yield LineString([xy(shape.start),xy(shape.end)])
    elif isinstance(shape,BoardArc):
        yield LineString(arc_points(xy(shape.start),xy(shape.mid),xy(shape.end)))
    elif isinstance(shape,BoardBezier):
        yield LineString(bezier(*map(xy,(shape.start,shape.control1,shape.control2,shape.end))))
    elif isinstance(shape,BoardRectangle):
        x,y=xy(shape.top_left)
        u,v=xy(shape.bottom_right)
        r=shape.proto.shape.rectangle.corner_radius.value_nm
        if not r:
            yield box(x,y,u,v).exterior
        else:
            if r<0 or 2*r>min(abs(u-x),abs(v-y)):
                raise ValueError("Invalid rectangle radius")
            from shapely import MultiPoint
            inner=MultiPoint([(i,j) for i in (min(x,u)+r,max(x,u)-r)
                             for j in (min(y,v)+r,max(y,v)-r)]).convex_hull
            yield inner.buffer(r,quad_segs=max(16,math.ceil(math.pi/4*math.sqrt(r/500)))).exterior
    elif isinstance(shape,BoardCircle):
        x,y = xy(shape.center)
        r = math.dist((x,y),xy(shape.radius_point))
        n = max(64, math.ceil(math.pi*math.sqrt(r/500)))
        pts = [(x+r*math.cos(math.tau*i/n),y+r*math.sin(math.tau*i/n)) for i in range(n)]
        yield LineString(pts+[pts[0]])
    elif isinstance(shape,BoardPolygon):
        for poly in shape.polygons:
            for chain in [poly.outline,*poly.holes]:
                pts = vertices(chain)
                if len(pts)<3:
                    raise ValueError('Empty Edge.Cuts polygon.')
                yield LineString(pts+[pts[0]])
    else:
        raise ValueError('Unsupported Edge.Cuts shape: '+type(shape).__name__)


def board_edges(board):
    items = {s.id.value:s for s in board.get_shapes() if s.layer==EDGE}
    for fp in board.get_footprints():
        for s in fp.definition.shapes:
            if s.layer==EDGE:
                items.setdefault(s.id.value,s)
    from bezier_ipc import recover
    return recover(board,items)


def describe(item):
    coords=[]
    for field in ("start","control1","control2","mid","end","center","radius_point","top_left","bottom_right"):
        v=getattr(item,field,None)
        if hasattr(v,"x") and hasattr(v,"y"):
            coords.append(f"{field}=({v.x/MM:.6f}, {v.y/MM:.6f}) mm")
    return f"{type(item).__name__} {item.id.value} "+' '.join(coords)


def geometry(items,ids,ignored=None):
    if not ids or not ids.issubset(items):
        raise ValueError('Selected Edge.Cuts items changed or are unavailable.')
    lines,chosen = [],[]
    from bezier_ipc import ConfirmedPointCurve
    skipped=[]
    has_curve=False
    for key,item in items.items():
        # Only skip a point-like cubic when live text independently confirms it.
        if isinstance(item,ConfirmedPointCurve):
            skipped.append("Bezier "+key+" at "+str(tuple(v/MM for v in xy(item.start)))+" mm")
            continue
        if isinstance(item,BoardBezier):
            has_curve=True
        if isinstance(item,BoardSegment) and xy(item.start)==xy(item.end):
            skipped.append(describe(item))
            continue
        try:
            curves=list(paths(item))
            if not curves:
                raise ValueError("No polygon paths returned by IPC")
            if any(c.length<=0 for c in curves):
                raise ValueError("Zero-length geometry")
            if isinstance(item,BoardRectangle) and curves[0].envelope.area==0:
                raise ValueError("Rectangle has zero width or height")
        except Exception as exc:
            raise ValueError(f"Edge.Cuts: {exc}\n{describe(item)}\nSelected: {key in ids}") from exc
        lines.extend(curves)
        if key in ids:
            chosen.extend(curves)
    details="\nZero-length Edge.Cuts items: "+'\n'.join(skipped) if skipped else ""
    if not chosen:
        raise ValueError('No usable selected Edge.Cuts geometry.'+details)
    loops = list(get_parts(line_merge(MultiLineString(lines))))
    if not loops or not all(c.is_ring for c in loops) or not MultiLineString(loops).is_simple:
        ends = [f"({x/MM:.6f}, {y/MM:.6f})" for c in loops if not c.is_closed
                for x,y in (c.coords[0],c.coords[-1])]
        hint="\nOpen ends in mm: "+', '.join(ends[:6]) if ends else ""
        raise ValueError('Edge.Cuts must form closed, non-touching loops. Check gaps, crossings and duplicates.'+hint+details)
    if ignored is not None:
        ignored.extend(skipped)
    material = Polygon()
    for loop in loops:
        p = Polygon(loop)
        if not p.is_valid or p.area<=0:
            raise ValueError('Invalid Edge.Cuts contour.')
        material = material.symmetric_difference(p)
    if material.is_empty or not material.is_valid:
        raise ValueError('No valid board material.')
    # KiCad DRC approximates Beziers separately. Allow 10 um on these boards.
    extra = 10000 if has_curve else 0
    return material,MultiLineString(chosen),extra


def inset(edge, distance):
    material,chosen = edge[:2]
    # Cover 250 nm curve error, coordinate rounding and chord sagitta.
    q = max(16, math.ceil(math.pi/4*math.sqrt(distance/500)))
    offset = (distance+252)/math.cos(1.5*math.pi/(4*q))
    area = material.buffer(-offset,quad_segs=q)
    if area.is_empty:
        raise ValueError('No board area remains at this edge gap.')
    return area, offset


def keepouts(board):
    from ipc_adapter import vertices
    for z in board.get_zones():
        if z.is_rule_area() and z.rule_area_settings.keepout_vias:
            for raw in z.proto.outline.polygons:
                poly = PolygonWithHoles(raw)
                g = Polygon(vertices(poly.outline),[vertices(h) for h in poly.holes])
                if not g.is_valid or g.is_empty:
                    raise ValueError('Invalid via keepout.')
                yield ('K',g,0)
