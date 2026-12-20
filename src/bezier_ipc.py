# ViaFence — GPL-3.0
"""Recover missing board geometry from KiCad's live document serialization."""
from decimal import Decimal
import re
from kipy.board_types import BoardBezier, BoardLayer, BoardRectangle, BoardSegment, BoardCircle, BoardArc
from kipy.geometry import Vector2

_LAYERS = {BoardLayer.BL_Edge_Cuts:'Edge.Cuts', BoardLayer.BL_Dwgs_User:'Dwgs.User',
           BoardLayer.BL_Eco1_User:'Eco1.User', BoardLayer.BL_Eco2_User:'Eco2.User'}
_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+')


_TYPES = {
    'gr_rect': (BoardRectangle, ('start','end'), ('top_left','bottom_right')),
    'gr_line': (BoardSegment, ('start','end'), ('start','end')),
    'gr_arc': (BoardArc, ('start','mid','end'), ('start','mid','end')),
    'gr_circle': (BoardCircle, ('center','end'), ('center','radius_point')),
    'gr_curve': (BoardBezier, (), ('start','control1','control2','end')),
}


def _curves(text):
    # Only materialize supported graphic records. Quoted labels may contain parentheses.
    depth = 0
    start = None
    head = False
    for m in _TOKEN.finditer(text):
        token = m[0]
        if token=='(':
            depth += 1
            head = True
            if start is not None:
                node=[]
                stack[-1].append(node)
                stack.append(node)
        elif token==')':
            if start is not None:
                node=stack.pop()
                if depth==start:
                    yield node
                    start=None
            depth -= 1
            head=False
        else:
            if head and token in _TYPES and start is None and depth in (1,2):
                start=depth
                stack=[[]]
            if start is not None:
                stack[-1].append(token.strip('"'))
            head=False


def _fields(node,key):
    return [v[1:] for v in node if isinstance(v,list) and v and v[0]==key]


class ConfirmedPointCurve(BoardBezier):
    """The live board text confirms all four points coincide on Edge.Cuts."""


def _points(node):
    pts=_fields(node,'pts')
    if len(pts)!=1 or len(pts[0])!=4:
        raise ValueError("Expected exactly four cubic points")
    pairs=_fields(pts[0],'xy')
    if len(pairs)!=4:
        raise ValueError("Invalid cubic points")
    coords=[tuple(int((Decimal(v)*1000000).to_integral_value()) for v in pair) for pair in pairs]
    if any(len(p)!=2 or max(map(abs,p))>2147483647 for p in coords):
        raise ValueError("Invalid or zero-length cubic")
    return coords


def _graphic(node, original):
    kind=node[0]
    cls,keys,attrs=_TYPES[kind]
    if kind=='gr_curve':
        coords=_points(node)
        if len(set(coords))==1:
            if original.layer!=BoardLayer.BL_Edge_Cuts:
                raise ValueError("Degenerate guide curve")
            cls=ConfirmedPointCurve
    else:
        coords=[]
        for key in keys:
            fields=_fields(node,key)
            if len(fields)!=1 or len(fields[0])!=2:
                raise ValueError("Invalid coordinates for "+kind)
            pair=tuple(int((Decimal(v)*1000000).to_integral_value()) for v in fields[0])
            if max(map(abs,pair))>2147483647:
                raise ValueError("Coordinates outside board range")
            coords.append(pair)
        if len(set(coords))!=len(coords):
            raise ValueError("Coincident points for "+kind)
        if kind=='gr_rect':
            if any(a==b for a,b in zip(*coords)):
                raise ValueError("Zero-area rectangle")
            if any(Decimal(v[0]) for v in _fields(node,'angle')):
                raise ValueError("Unsupported rotated rectangle")
    local=cls()
    local.id.value=original.id.value
    local.layer=original.layer
    for attr,pt in zip(attrs,coords):
        setattr(local,attr,Vector2.from_xy(*pt))
    if kind=='gr_rect':
        radius=_fields(node,'radius')+_fields(node,'corner_radius')
        if radius:
            local.proto.shape.rectangle.corner_radius.value_nm=round(Decimal(radius[0][0])*1000000)
    return local


def _empty(s):
    if isinstance(s, BoardBezier):
        return not any(p.x or p.y for p in (s.start,s.control1,s.control2,s.end))
    if isinstance(s, BoardSegment):
        return not any((s.start.x,s.start.y,s.end.x,s.end.y))
    if isinstance(s, BoardCircle):
        return (s.center.x,s.center.y)==(s.radius_point.x,s.radius_point.y)
    if isinstance(s, BoardRectangle):
        return s.top_left.x==s.bottom_right.x or s.top_left.y==s.bottom_right.y
    return False


def recover(board,items):
    missing={key:s for key,s in items.items() if _empty(s)}
    if not missing:
        return items
    found={}
    notes={key:[] for key in missing}
    selected=set()
    for method in ('get_selection','get_items_by_id'):
        try:
            values=(board.get_selection() if method=='get_selection' else
                    board.get_items_by_id([s.id for k,s in missing.items() if k not in found]))
            for s in values:
                key=s.id.value
                if key not in missing or key in found:
                    continue
                if method=='get_selection':
                    selected.add(key)
                notes[key].append(method+'='+type(s).__name__)
                if (isinstance(s,(BoardRectangle,BoardCircle,BoardArc,BoardSegment,BoardBezier))
                        and s.layer==missing[key].layer and not _empty(s)):
                    found[key]=s
        except Exception as exc:
            for k in missing:
                notes[k].append(method+': '+type(exc).__name__)
        if len(found)==len(missing):
            return {**items,**found}
    for method in ('get_as_string','get_selection_as_string'):
        pending=set(missing)-set(found)
        try:
            text=getattr(board,method)()
            if not isinstance(text,str) or not text.strip():
                raise ValueError('empty IPC document')
            records={}
            for node in _curves(text):
                uuid=_fields(node,'uuid')
                if len(uuid)==1 and len(uuid[0])==1:
                    key=uuid[0][0]
                    if key in pending:
                        records.setdefault(key,[]).append(node)
            for key in pending:
                matches=records.get(key,[])
                if len(matches)!=1:
                    notes[key].append(f"{method}: matches={len(matches)}, UUID in text={key in text}")
                    continue
                node=matches[0]
                layer=_LAYERS[missing[key].layer]
                layers=_fields(node,'layer')+_fields(node,'layers')
                if len(layers)!=1 or layer not in layers[0]:
                    notes[key].append(f"{method}: {node[0]} expected {layer}, got {str(layers)[:80]}")
                    continue
                try:
                    obj=_graphic(node,missing[key])
                    if isinstance(obj,ConfirmedPointCurve) and method!="get_as_string":
                        raise ValueError("Unconfirmed zero-length curve")
                    found[key]=obj
                except Exception as exc:
                    notes[key].append(f"{method}: {node[0]} {type(exc).__name__}: {str(exc)[:120]}")
        except Exception as exc:
            for key in pending:
                notes[key].append(f"{method}: {type(exc).__name__}: {str(exc)[:150]}")
        if len(found)==len(missing):
            return {**items,**found}
    key=next(k for k in missing if k not in found)
    raise ValueError(f"Unresolved IPC shape: {type(missing[key]).__name__}, {_LAYERS[missing[key].layer]}\n"
                     f"UUID {key}, selected={key in selected}, unresolved={len(missing)-len(found)}\n"
                     +'\n'.join(notes[key]))
