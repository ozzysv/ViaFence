# ViaFence — GPL-3.0. Fallback for environments without wxPython.
import tkinter as tk
from tkinter import ttk, messagebox
from settings import ViaFenceConfig, load_config, PLUGIN_VERSION, format_unit_value, parse_unit_value

def create_ui():
    root=tk.Tk()
    root.withdraw()
    def notify(msg,error=False):
        (messagebox.showerror if error else messagebox.showinfo)('ViaFence',msg,parent=root)
    def ask(nets,edge=False,minimum=None,options=None):
        cfg=load_config(edge,minimum)
        window=tk.Toplevel(root)
        window.title('ViaFence '+PLUGIN_VERSION+(' - Shape Fence' if options else ' - Edge.Cuts' if edge else ''))
        if cfg.window_pos_x is not None and cfg.window_pos_y is not None:
            window.geometry(f'+{max(0,cfg.window_pos_x)}+{max(0,cfg.window_pos_y)}')
        frame=ttk.Frame(window,padding=16)
        frame.pack()
        fields=[]
        unit=tk.StringVar(value=cfg.units)
        old=cfg.units
        def put(entry,mm):
            disabled=entry.instate(['disabled'])
            entry.state(['!disabled'])
            entry.delete(0,'end')
            entry.insert(0,format_unit_value(mm/(.0254 if unit.get()=='mils' else 1),6))
            if disabled: entry.state(["disabled"])
        for i,(label,value) in enumerate(zip(['Via spacing' if edge else 'Via spacing track','Offset' if options else 'Board edge to via gap' if edge else 'Track to via gap','Via diameter','Via drill'],
                 [cfg.spacing_mm,cfg.track_to_via_gap_mm,cfg.via_diameter_mm,cfg.via_drill_mm])):
            ttk.Label(frame,text=label).grid(row=i,column=0,sticky='w',padx=5,pady=5)
            entry=ttk.Entry(frame,width=20)
            entry.grid(row=i,column=1)
            put(entry,value)
            fields.append((entry,label))
        def values():
            return [parse_unit_value(e,label,old,allow_zero=i==1) for i,(e,label) in enumerate(fields)]
        def convert():
            nonlocal old
            try:
                vals=values()
            except ValueError as exc:
                unit.set(old)
                messagebox.showerror('ViaFence',str(exc),parent=window)
                return
            for (e,_),mm in zip(fields,vals):
                put(e,mm)
            old=unit.get()
        names=sorted(nets)
        net=ttk.Combobox(frame,values=names,state='readonly',width=18)
        net.set(cfg.net_name if cfg.net_name in names else names[0])
        ttk.Label(frame,text='Net').grid(row=4,column=0,sticky='w',padx=5)
        net.grid(row=4,column=1,pady=5)
        for i,u in enumerate(('mm','mils')):
            ttk.Radiobutton(frame,text=u,value=u,variable=unit,command=convert).grid(row=5,column=i)
        stagger=tk.BooleanVar(value=cfg.staggered)
        stats=tk.BooleanVar(value=cfg.show_stats)
        for i,(text,var) in enumerate([('Staggered pattern',stagger),('Show statistics after execution',stats)]):
            ttk.Checkbutton(frame,text=text,variable=var).grid(row=6+i,columnspan=2,sticky='w',pady=4)
        if options:
            mode=ttk.Combobox(frame,values=options,state='readonly',width=18)
            mode.set(cfg.placement if cfg.placement in options else options[0])
            ttk.Label(frame,text='Placement').grid(row=8,column=0,sticky='w')
            mode.grid(row=8,column=1)
            reverse=tk.BooleanVar(value=cfg.reverse)
            rev=ttk.Checkbutton(frame,text="Reverse direction",variable=reverse)
            if "Left" in options: rev.grid(row=9,columnspan=2,sticky="w")
            def toggle(event=None):
                fields[1][0].state(['disabled' if mode.get()=='On contour' else '!disabled'])
                rev.state(['!disabled' if mode.get() in ('Left','Right') else 'disabled'])
            mode.bind('<<ComboboxSelected>>',toggle)
            toggle()
            note="Board edge minimum: %.6g mm" % minimum if minimum is not None else "Board edge minimum: 0.5 mm (fallback)"
            ttk.Label(frame,text=note).grid(row=10,columnspan=2)
        elif edge:
            note = "Saved project minimum: %.6g mm" % minimum if minimum is not None else "Check edge gap manually (no project minimum)."
            ttk.Label(frame,text=note).grid(row=9,columnspan=2)
        result=None
        def accept(*args):
            nonlocal result
            try:
                vals=values()
                if vals[3]>=vals[2]:
                    raise ValueError('Via drill must be smaller than via diameter')
                result=ViaFenceConfig(*vals,stagger.get(),net.get(),stats.get(),unit.get(),window.winfo_x(),window.winfo_y())
                if options:
                    result.placement=mode.get()
                    result.reverse=reverse.get()
                    if mode.get()=='On contour':
                        result.track_to_via_gap_mm=0
                    elif vals[1]<=0:
                        result=None
                        raise ValueError("Offset must be positive.")
                window.destroy()
            except ValueError as exc:
                messagebox.showerror('ViaFence',str(exc),parent=window)
        ttk.Button(frame,text='OK',command=accept).grid(row=11,column=0,pady=10)
        ttk.Button(frame,text='Cancel',command=window.destroy).grid(row=11,column=1)
        window.bind('<Return>',accept)
        window.bind('<Escape>',lambda e:window.destroy())
        window.wait_window()
        return result
    return root,ask,notify
