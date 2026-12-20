# ViaFence — GPL-3.0
from kipy.board_types import (Track, ArcTrack, Via, Pad, FootprintInstance, PadStackShape,
    Group, BoardLayer, BoardSegment, BoardCircle, BoardText)
from kipy.geometry import Vector2
from engine import (expand, track, arc_points, Polygon, Point, union_all, plan, graph_stats, MM)
from settings import display_length
import math

def xy(v):
    return v.x, v.y


def selection(board):
    from shape_fence import LAYERS, BoardShape
    edge_ids=set()
    graphic_ids=set()
    selection=list(board.get_selection())
    ids=set()
    for item in selection:
        if isinstance(item,(Track,ArcTrack,Pad)):
            ids.add(item.id.value)
        elif isinstance(item,FootprintInstance):
            ids.update(p.id.value for p in item.definition.pads)
        elif getattr(item,"layer",None)==BoardLayer.BL_Edge_Cuts:
            edge_ids.add(item.id.value)
        elif isinstance(item,BoardShape):
            if item.layer not in LAYERS:
                raise ValueError("Graphics require User.Drawings, User.Eco1, User.Eco2 or Edge.Cuts.")
            graphic_ids.add(item.id.value)
    if graphic_ids:
        if len(graphic_ids)!=len(selection):
            raise ValueError("Select Shape Fence graphics separately from other items.")
        return 'shape',graphic_ids
    if edge_ids:
        if len(edge_ids)!=len(selection):
            raise ValueError("Select Edge.Cuts separately from copper and other items.")
        return True,edge_ids
    if not ids:
        raise ValueError("Select tracks, arcs, pads, Edge.Cuts or user graphics.")
    return False,ids


def selected_ids(board):
    return selection(board)[1]


def vertices(chain):
    points=[]
    for node in chain.nodes:
        if node.has_point:
            points.append(xy(node.point))
        elif node.has_arc:
            a=node.arc
            points.extend(arc_points(xy(a.start),xy(a.mid),xy(a.end)))
        else:
            raise ValueError("Unknown polygon node")
    return points


def pad_shapes(board,pads):
    enabled=[l for l in board.get_enabled_layers() if BoardLayer.Name(l).endswith('_Cu')]
    shapes={p.id.value:[] for p in pads}
    for layer in enabled:
        subset=[p for p in pads if layer in p.padstack.layers]
        if not subset:
            continue
        data=board.get_pad_shapes_as_polygons(subset,layer)
        if len(data)!=len(subset):
            data=[board.get_pad_shapes_as_polygons(p,layer) for p in subset]
        for pad,poly in zip(subset,data):
            if poly is None:
                raise ValueError("Missing copper polygon for pad "+pad.id.value)
            shape=Polygon(vertices(poly.outline),[vertices(h) for h in poly.holes])
            if not shape.is_valid or shape.is_empty:
                raise ValueError("Invalid pad polygon "+pad.id.value)
            shapes[pad.id.value].append(shape)
    for pad in pads:
        group=shapes[pad.id.value]
        if group:
            # An inscribed IPC polygon can cut inside the actual circular pad.
            layers=pad.padstack.copper_layers
            if len(layers)==1:
                l=layers[0]
                if (l.shape==PadStackShape.PSS_CIRCLE and xy(l.offset)==(0,0)
                        and l.size.x==l.size.y and l.size.x>0):
                    group.append(expand(Point(xy(pad.position)),l.size.x/2))
            yield pad,union_all(group)
        elif not pad.padstack.layers:
            raise ValueError("Missing pad layer information: "+pad.id.value)


def calculate(board,ids,cfg,nets,edge=None,guides=None):
    owners,obstacles,edges=[],[],[]
    missing=ids.copy() if edge is None else set()
    for t in board.get_tracks():
        pts=[xy(t.start),xy(t.end)]
        if isinstance(t,ArcTrack):
            pts.insert(1,xy(t.mid))
        g=track(pts,t.width)
        if t.id.value in ids:
            owners.append(g)
            edges.append((pts[0],pts[-1]))
            missing.discard(t.id.value)
        else:
            obstacles.append(('C',g,0))
    for pad,g in pad_shapes(board,board.get_pads()):
        if pad.id.value in ids:
            owners.append(g)
            missing.discard(pad.id.value)
        else:
            obstacles.append(('P',g,0))
    if missing:
        raise ValueError("Selection could not be read on copper layers.")
    for v in board.get_vias():
        r=max(max(l.size.x,l.size.y) for l in v.padstack.copper_layers)/2
        obstacles.append(('V',Point(xy(v.position)),r))
    classes=board.get_netclass_for_nets(list(nets.values()))
    limits=[c.clearance for c in classes.values() if c.clearance is not None]
    # Like the legacy minimum, this does not evaluate custom DRC constraints.
    clearance=min(limits) if limits else 150000
    if edge is not None:
        from edge_fence import keepouts
        obstacles.extend(keepouts(board))
        target=classes.get(cfg.net_name)
        clearance=max(clearance,getattr(target,'clearance',0) or 0)
        return plan([],obstacles,cfg,clearance,edge,guides),dict(selected=len(ids)),clearance,bool(limits)
    return plan(owners,obstacles,cfg,clearance),dict(graph_stats(edges),pads=len(owners)-len(edges)),clearance,bool(limits)


def debug_items(rings,rejected):
    layer=BoardLayer.BL_Dwgs_User
    vec=Vector2.from_xy
    for ring in rings:
        for i in range(math.ceil(ring.length/150000)):
            pt=ring.interpolate(i*150000)
            x,y=round(pt.x),round(pt.y)
            s=BoardSegment()
            s.layer=layer
            s.start,s.end=vec(x-10000,y),vec(x+10000,y)
            s.attributes.stroke.width=10000
            yield s
    for (x,y),reason in rejected:
        c=BoardCircle()
        c.layer=layer
        c.center=vec(x,y)
        c.radius_point=vec(x+75000,y)
        c.attributes.stroke.width=10000
        yield c
        t=BoardText()
        t.layer=layer
        t.position=vec(x,y)
        t.value=reason
        t.attributes.size=vec(80000,80000)
        t.attributes.stroke_width=3000
        yield t


def write(board,net,cfg,result,debug=False):
    points,rejected,rings=result
    objects=[]
    for x,y in points:
        via=Via()
        via.position=Vector2.from_xy(x,y)
        via.diameter=round(cfg.via_diameter_mm*MM)
        via.drill_diameter=round(cfg.via_drill_mm*MM)
        via.net=net
        objects.append(via)
    if debug:
        objects.extend(debug_items(rings,rejected))
    if not objects:
        return
    name=f"ViaFence ({net.name}) {display_length(cfg.spacing_mm,cfg.units)}"
    def create_objects():
        created=[]
        for i in range(0,len(objects),500):
            created.extend(board.create_items(objects[i:i+500]))
        ids={item.id.value for item in created}
        if len(created)!=len(objects) or len(ids)!=len(objects) or '' in ids:
            raise RuntimeError("KiCad did not return all created item IDs")
        return created

    def group_objects(created):
        group=Group()
        group.proto.name=name
        group.items=created
        groups=board.create_items([group])
        if len(groups)!=1 or not isinstance(groups[0],Group):
            return f"Group reply count: {len(groups)}, expected one Group."
        g=groups[0]
        ids={i.value for i in g.proto.items}
        expected={i.id.value for i in created}
        if not g.id.value or g.name!=name or ids!=expected:
            return (f"Group ID present: {bool(g.id.value)}, name matches: {g.name==name}, "
                    f"matching members: {len(ids & expected)}/{len(expected)}.")
        return None

    def push(commit,label):
        try:
            board.push_commit(commit,label)
        except Exception as exc:
            raise RuntimeError("Commit status unknown. Inspect the board before retrying.") from exc

    if getattr(cfg,'edge_mode',False)=='shape':
        name=name.replace("ViaFence (","ViaFence Shape (",1)
    elif getattr(cfg,'edge_mode',False):
        name=name.replace("ViaFence (","ViaFence Edge (",1)
    commit=board.begin_commit()
    try:
        created=create_objects()
        reason=group_objects(created)
    except Exception:
        board.drop_commit(commit)
        raise
    if reason is None:
        push(commit,name)
        return name

    # Older IPC servers only resolve members already committed to the board.
    # Never replay after an ambiguous rollback or for debug drawings.
    board.drop_commit(commit)
    if debug:
        raise RuntimeError("DEBUG group rejected. "+reason)
    old_ids={i.id.value for i in created}
    targets=set(points)
    if any(v.id.value in old_ids or xy(v.position) in targets for v in board.get_vias()):
        raise RuntimeError("Vias detected after rollback. Stopped to avoid duplicates.")
    commit=board.begin_commit()
    try:
        created=create_objects()
    except Exception:
        board.drop_commit(commit)
        raise
    push(commit,name+" - vias")
    # From here on, never send a second batch of vias.
    try:
        commit=board.begin_commit()
        try:
            reason=group_objects(created)
        except Exception:
            board.drop_commit(commit)
            raise
        if reason:
            board.drop_commit(commit)
            return "Vias placed WITHOUT a group. Undo once to remove them.\n"+reason
        push(commit,name+" - group")
    except Exception as exc:
        raise RuntimeError("Vias already placed. Check grouping before retrying. "+str(exc)) from exc
    return name+"\nCompatibility mode: Undo twice to remove the group and vias."
