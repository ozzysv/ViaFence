# Copyright 2026 ozzy_sv — GPL-3.0
import os
import traceback
from pathlib import Path
from settings import load_config, save_config, display_length, PLUGIN_VERSION

DEBUG=False

def ui():
    try:
        import wx
        from dialog import ViaFenceDialog
    except ImportError:
        from tk_dialog import create_ui
        return create_ui()
    app=wx.App(False)
    def ask(nets,edge,minimum,options):
        with ViaFenceDialog(None,nets,edge,minimum,options) as dlg:
            if dlg.ShowModal()==wx.ID_OK:
                return dlg.get_config()
    def notify(msg,error=False):
        wx.MessageBox(msg,'ViaFence',wx.OK|(wx.ICON_ERROR if error else wx.ICON_INFORMATION))
    return app,ask,notify


def run(ask,notify):
    from ipc_session import connect_board, only_board
    from ipc_adapter import selection,calculate,write
    from edge_fence import board_edges, geometry, edge_minimum
    client,board=connect_board()
    edge,ids=selection(board)
    minimum=edge_minimum(board) if edge else None
    nets={n.name:n for n in board.get_nets() if n.name}
    if not nets:
        raise ValueError("No named nets on this board.")
    options=None
    guides=None
    if edge=='shape':
        from shape_fence import read_guides,join_guides,choices
        def signature(b):
            return {k:v.proto.SerializeToString() for k,v in read_guides(b,ids).items()}
        original=signature(board)
        guides=join_guides(read_guides(board,ids))
        options=choices(guides)
    cfg=ask(nets,edge,minimum,options)
    if not cfg:
        return
    current=only_board(client)
    if current.document!=board.document or selection(current)!=(edge,ids):
        raise ValueError("Board or selection changed. Start ViaFence again.")
    nets={n.name:n for n in current.get_nets() if n.name}
    if cfg.net_name not in nets:
        raise ValueError("Target net no longer exists.")
    cfg.edge_mode=edge
    outline=None
    ignored=[]
    if edge:
        minimum=edge_minimum(current)
        if guides is not None:
            if signature(current)!=original:
                raise ValueError("Selected graphics changed. Start ViaFence again.")
            cfg.edge_clearance_mm=minimum if minimum is not None else 0.5
        elif minimum is not None and round(cfg.track_to_via_gap_mm*1e6)<round(minimum*1e6):
            raise ValueError(f"Edge gap must be at least {minimum:g} mm (saved project rule).")
        items=board_edges(current)
        snapshot={k:v.proto.SerializeToString() for k,v in items.items()}
        if not items:
            raise ValueError("A closed Edge.Cuts board outline is required.")
        outline=geometry(items,set(items) if guides is not None else ids,ignored)
    result,stats,clearance,known=calculate(current,ids,cfg,nets,outline,guides)
    points,rejected,rings=result
    if not points and not DEBUG:
        notify("No vias placed. Check obstacles and clearance.")
        return
    if only_board(client).document!=board.document or selection(current)!=(edge,ids):
        raise ValueError("Selection changed. Start ViaFence again.")
    if edge and (snapshot!={k:v.proto.SerializeToString() for k,v in board_edges(current).items()}
                 or minimum!=edge_minimum(current)):
        raise ValueError("Board outline or project rule changed. Start ViaFence again.")
    if guides is not None and signature(current)!=original:
        raise ValueError("Selected graphics changed. Start ViaFence again.")
    name=write(current,nets[cfg.net_name],cfg,result,DEBUG)
    save_config(cfg,edge)
    if ignored or cfg.show_stats or not known or "\n" in name:
        if outline is not None and outline[2]:
            name+="\nAdditional board edge margin (Bezier): 0.01 mm"
        if ignored:
            name+="\nIgnored zero-length Edge.Cuts items: "+str(len(ignored))+"\n"+"\n".join(ignored[:3])
        length=lambda x:display_length(x,cfg.units)
        if guides is not None:
            offset=0 if cfg.placement=="On contour" else cfg.track_to_via_gap_mm
            notify(f"{name}\nShape Fence: {cfg.placement}\nPaths: {len(rings)}\n"
                   f"Offset: {length(offset)}\nEdge minimum: {length(cfg.edge_clearance_mm)}\n"
                   f"Vias placed: {len(points)}\nSkipped: {len(rejected)}\n"
                   "Refill zones and run KiCad DRC.")
            return
        if edge:
            notify(f"{name}\nMode: Edge.Cuts (board material)\nSelected edges: {stats['selected']}\n"
                   f"Vias placed: {len(points)}\nSkipped: {len(rejected)}\n"
                   f"Edge gap: {length(cfg.track_to_via_gap_mm)}\n"
                   f"Via: {length(cfg.via_diameter_mm)} / {length(cfg.via_drill_mm)}\n"
                   "Refill zones and run KiCad DRC.")
            return
        notify(f"{name}\nVias placed: {len(points)}\nSkipped: {len(rejected)}\n"
               f"Mode: {'Staggered' if cfg.staggered else 'Unified boundary'}\n"
               f"Selected pads: {stats['pads']}\nBranches: {stats['branches']}\n"
               f"Components: {stats['components']}\nJunctions: {stats['junctions']}\n"
               f"Closed loops: {stats['loops']}\nGap: {length(cfg.track_to_via_gap_mm)}\n"
               f"Via: {length(cfg.via_diameter_mm)} / {length(cfg.via_drill_mm)}\n"
               f"Obstacle clearance: {length(clearance/1e6)}"
               f"{'' if known else ' (fallback)'}\nRun KiCad DRC before fabrication.")


if __name__=='__main__':
    notify=None
    try:
        app,ask,notify=ui()
        run(ask,notify)
    except Exception as exc:
        log=Path.home()/'.viafence'/'last-error.txt'
        traceback.print_exc()
        try:
            log.parent.mkdir(exist_ok=True)
            log.write_text(traceback.format_exc(),encoding='utf-8')
        except OSError:
            log='KiCad plugin log'
        if notify:
            notify(f"{exc}\n\nDetails: {log}",True)
        else:
            raise
