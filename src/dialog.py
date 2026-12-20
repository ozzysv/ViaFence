# Copyright 2026 ozzy_sv https://github.com/ozzysv
#
# original plugin         https://github.com/ozzysv/ViaFence
#
# GPL-3.0 license

import json
import math
import os

import wx, wx.adv
from settings import *
class ViaFenceDialog(wx.Dialog):
    def __init__(self, parent, board, edge=False, minimum=None, options=None):
        self.edge=edge
        super().__init__(parent, title=f"ViaFence {PLUGIN_VERSION}"+(" - Shape Fence" if options else " - Edge.Cuts" if edge else ""), size=(500, 590))
        # Use a multi-size icon bundle for the dialog window.
        # wxWidgets/Windows can then select the best-matching size for the
        # current DPI instead of scaling a single bitmap.
        icon_bundle = wx.IconBundle()
        for size in (24, 32, 48, 64):
            icon_path = os.path.join(
                os.path.dirname(__file__),
                f"via_fense_{size}.png"
            )
            if os.path.exists(icon_path):
                icon_bundle.AddIcon(wx.Icon(icon_path, wx.BITMAP_TYPE_PNG))

        if icon_bundle.GetIconCount() > 0:
            self.SetIcons(icon_bundle)
        else:
            # Backward-compatible fallback to the original single icon.
            icon_path = os.path.join(os.path.dirname(__file__), "via_fence_icon.png")
            if os.path.exists(icon_path):
                self.SetIcon(wx.Icon(icon_path, wx.BITMAP_TYPE_PNG))
        
        cfg = load_config(edge, minimum)

        # Restore last dialog position if available.
        try:
            if cfg.window_pos_x is not None and cfg.window_pos_y is not None:
                self.SetPosition((int(cfg.window_pos_x), int(cfg.window_pos_y)))
            else:
                self.Centre()
        except Exception:
            self.Centre()

        vbox = wx.BoxSizer(wx.VERTICAL)

        self.unit = cfg.units if cfg.units in ("mm", "mils") else "mm"
        self._unit_controls = []
        
        # Create controls
        # Keep the input column compact so the dialog does not become unnecessarily wide.
        field_size = (120, -1)
        self.spacing = wx.TextCtrl(self, value=format_unit_value(cfg.spacing_mm), size=field_size)
        self.gap = wx.TextCtrl(self, value=format_unit_value(cfg.track_to_via_gap_mm), size=field_size)
        self.via_diam = wx.TextCtrl(self, value=format_unit_value(cfg.via_diameter_mm), size=field_size)
        self.drill = wx.TextCtrl(self, value=format_unit_value(cfg.via_drill_mm), size=field_size)
        self.staggered = wx.CheckBox(self, label="Staggered pattern")
        self.staggered.SetValue(cfg.staggered)
        
        # Show stats checkbox
        self.show_stats = wx.CheckBox(self, label="Show statistics after execution")
        self.show_stats.SetValue(cfg.show_stats)
        
        # Unit selection
        self.unit_mm = wx.RadioButton(self, label="mm", style=wx.RB_GROUP)
        self.unit_mils = wx.RadioButton(self, label="mils")
        self.unit_mm.SetValue(self.unit == "mm")
        self.unit_mils.SetValue(self.unit == "mils")
        self.unit_mm.Bind(wx.EVT_RADIOBUTTON, self.on_unit_changed)
        self.unit_mils.Bind(wx.EVT_RADIOBUTTON, self.on_unit_changed)
        
        # Net selection
        self.net_choice = wx.Choice(self, size=(120, -1))
        self.net_map = {}
        
        nets = board
        net_names = sorted([str(n) for n in nets.keys()])
        
        for name in net_names:
            self.net_choice.Append(name)
            self.net_map[name] = nets[name]
        
        if self.net_choice.GetCount() > 0:
            # Try to select the net from config
            idx = 0
            for i, name in enumerate(net_names):
                if name == cfg.net_name:
                    idx = i
                    break
            self.net_choice.SetSelection(idx)
        
        # Layout
        self.spacing_label = wx.StaticText(self, label="Via spacing track (mm):")
        self.gap_label = wx.StaticText(self, label="Track to via gap (mm):")
        self.via_diam_label = wx.StaticText(self, label="Via diameter (mm):")
        self.drill_label = wx.StaticText(self, label="Via drill (mm):")
        self._unit_label_controls = [
            (self.spacing_label, "Via spacing track"),
            (self.gap_label, "Track to via gap"),
            (self.via_diam_label, "Via diameter"),
            (self.drill_label, "Via drill"),
        ]
        self._unit_controls = [self.spacing, self.gap, self.via_diam, self.drill]

        # Standard wxWidgets tooltips.  No custom timer/delay is used, so the
        # operating system / wxWidgets controls when the tooltip appears and
        # hides it automatically when the pointer leaves the control.
        def set_tip(ctrl, text):
            ctrl.SetToolTip(text)

        set_tip(self.spacing_label,
                "Center-to-center target spacing used along TRACK, ARC, JOIN and PAD-contour routes.")
        set_tip(self.spacing,
                "Center-to-center target spacing used along TRACK, ARC, JOIN and PAD-contour routes.")

        set_tip(self.gap_label,
                "Clearance from the edge of the selected track to the edge of the fence via.")
        set_tip(self.gap,
                "Clearance from the edge of the selected track to the edge of the fence via.")

        set_tip(self.via_diam_label,
                "Overall diameter of each generated via.")
        set_tip(self.via_diam,
                "Overall diameter of each generated via.")

        set_tip(self.drill_label,
                "Drill-hole diameter of each generated via.")
        set_tip(self.drill,
                "Drill-hole diameter of each generated via.")


        set_tip(self.staggered,
                "Use every second target position on the unified copper-boundary trajectory.")

        set_tip(self.net_choice,
                "Electrical net assigned to all generated fence vias.")
        set_tip(self.unit_mm,
                "Display and enter dimensional values in millimetres.")
        set_tip(self.unit_mils,
                "Display and enter dimensional values in mils (1 mil = 0.001 inch).")
        set_tip(self.show_stats,
                "Show a summary of the generated vias and placement settings after execution.")

        if options:
            self._unit_label_controls[:2]=[(self.spacing_label,"Via spacing"),(self.gap_label,"Offset")]
            for ctrl in (self.gap_label,self.gap):
                ctrl.SetToolTip("Graphic centerline to via center. Graphic width is ignored.")
            for ctrl in (self.spacing_label,self.spacing):
                ctrl.SetToolTip("Target center-to-center spacing along the path.")
            self.staggered.SetToolTip("Use alternate stations. Open paths retain their endpoints.")
            row=wx.BoxSizer(wx.HORIZONTAL)
            row.Add(wx.StaticText(self,label="Placement"),0,wx.ALL|wx.CENTER,5)
            self.placement=wx.Choice(self,choices=options)
            self.placement.SetSelection(options.index(cfg.placement) if cfg.placement in options else 0)
            row.Add(self.placement,1,wx.EXPAND|wx.ALL,5)
            vbox.Add(row,0,wx.EXPAND)
            self.reverse=wx.CheckBox(self,label="Reverse direction")
            self.reverse.SetValue(cfg.reverse)
            if "Left" in options:
                vbox.Add(self.reverse,0,wx.ALL,5)
            else:
                self.reverse.Hide()
            def toggle(event=None):
                mode=self.placement.GetStringSelection()
                self.gap.Enable(mode!="On contour")
                self.reverse.Enable(mode in ("Left","Right"))
            self.placement.Bind(wx.EVT_CHOICE,toggle)
            toggle()
            label="Board edge minimum: %.6g mm" % minimum if minimum is not None else "Board edge minimum: 0.5 mm (fallback)"
            vbox.Add(wx.StaticText(self,label=label),0,wx.ALL,5)
        elif edge:
            self._unit_label_controls[:2]=[(self.spacing_label,"Via spacing"),(self.gap_label,"Board edge to via gap")]
            for ctrl in (self.gap_label,self.gap):
                ctrl.SetToolTip("Distance from Edge.Cuts centerline to the via copper edge.")
            for ctrl in (self.spacing_label,self.spacing):
                ctrl.SetToolTip("Target center-to-center spacing along the board edge.")
            self.staggered.SetToolTip("Use every second position along the edge.")
            note = ("Saved project minimum: %.6g mm" % minimum if minimum is not None
                    else "Project minimum unavailable. Verify edge gap manually.")
            vbox.Add(wx.StaticText(self,label=note),0,wx.ALL,5)
        self.apply_initial_units()
        self.update_unit_labels()

        fields = [
            (self.spacing_label, self.spacing),
            (self.gap_label, self.gap),
            (self.via_diam_label, self.via_diam),
            (self.drill_label, self.drill),
            (wx.StaticText(self, label="Net:"), self.net_choice),
        ]
        
        for label_ctrl, ctrl in fields:
            row = wx.BoxSizer(wx.HORIZONTAL)
            row.Add(label_ctrl, 0, wx.ALL | wx.CENTER, 5)
            row.Add(ctrl, 1, wx.ALL | wx.EXPAND, 5)
            vbox.Add(row, 0, wx.EXPAND)
        
        unit_row = wx.BoxSizer(wx.HORIZONTAL)
        unit_row.Add(wx.StaticText(self, label="Units:"), 0, wx.ALL | wx.CENTER, 5)
        unit_row.Add(self.unit_mm, 0, wx.ALL | wx.CENTER, 5)
        unit_row.Add(self.unit_mils, 0, wx.ALL | wx.CENTER, 5)
        vbox.Add(unit_row, 0, wx.EXPAND)

        # Separator line
        line = wx.StaticLine(self, style=wx.LI_HORIZONTAL)
        vbox.Add(line, 0, wx.EXPAND | wx.ALL, 10)
        
        vbox.Add(self.staggered, 0, wx.ALL, 5)
        vbox.Add(self.show_stats, 0, wx.ALL, 5)

        # Project link
        project_link = wx.adv.HyperlinkCtrl(
            self,
            label="https://github.com/ozzysv/ViaFence",
            url="https://github.com/ozzysv/ViaFence",
        )
        vbox.Add(project_link, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.BOTTOM, 5)
        
        btns = self.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btns, 0, wx.ALL | wx.CENTER, 10)
        
        self.SetSizerAndFit(vbox)
    
    def apply_initial_units(self):
        """Convert initial displayed values if the saved unit is mils."""
        if self.unit != "mils":
            return
        for ctrl in self._unit_controls:
            raw = ctrl.GetValue().strip().replace(',', '.')
            if not raw:
                continue
            try:
                value_mm = float(raw)
            except ValueError:
                continue
            ctrl.SetValue(format_unit_value(mm_to_mils(value_mm), decimals=3))

    def on_unit_changed(self, _event):
        new_unit = "mils" if self.unit_mils.GetValue() else "mm"
        if new_unit == self.unit:
            return

        old_unit = self.unit
        for ctrl in self._unit_controls:
            raw = ctrl.GetValue().strip().replace(',', '.')
            if not raw:
                continue
            try:
                value = float(raw)
            except ValueError:
                continue

            if old_unit == "mm" and new_unit == "mils":
                value = mm_to_mils(value)
                ctrl.SetValue(format_unit_value(value, decimals=3))
            elif old_unit == "mils" and new_unit == "mm":
                value = mils_to_mm(value)
                ctrl.SetValue(format_unit_value(value, decimals=4))

        self.unit = new_unit
        self.update_unit_labels()

    def update_unit_labels(self):
        for label_ctrl, base_label in self._unit_label_controls:
            label_ctrl.SetLabel(f"{base_label} ({self.unit}):")
        self.Layout()

    def on_cancel(self, event):
        self.save_window_position_only()
        self.EndModal(wx.ID_CANCEL)

    def on_close(self, event):
        self.save_window_position_only()
        event.Skip()

    def save_window_position_only(self):
        """Save only the dialog position without changing other settings."""
        try:
            cfg = load_config(self.edge)
            pos = self.GetPosition()
            cfg.window_pos_x = pos.x
            cfg.window_pos_y = pos.y
            save_config(cfg,self.edge)
        except Exception:
            pass

    def get_config(self):
        net_name = self.net_choice.GetStringSelection()
        if not net_name:
            raise ValueError("Net: select a valid net")

        spacing_mm = parse_unit_value(self.spacing, "Via spacing track", self.unit, 0.0)
        shape=self.edge=="shape"
        mode=self.placement.GetStringSelection() if shape else "On contour"
        label="Offset" if shape else "Board edge to via gap" if self.edge else "Track to via gap"
        gap_mm=parse_unit_value(self.gap,label,self.unit,0.0,allow_zero=True) if self.gap.IsEnabled() else 0.0
        if shape and mode!="On contour" and gap_mm<=0:
            raise ValueError("Offset must be positive.")
        via_diameter_mm = parse_unit_value(self.via_diam, "Via diameter", self.unit, 0.0)
        via_drill_mm = parse_unit_value(self.drill, "Via drill", self.unit, 0.0)
        if via_drill_mm >= via_diameter_mm:
            raise ValueError("Via drill must be smaller than via diameter")

        return ViaFenceConfig(
            placement=mode,reverse=self.reverse.GetValue() if shape else False,
            spacing_mm=spacing_mm,
            track_to_via_gap_mm=gap_mm,
            via_diameter_mm=via_diameter_mm,
            via_drill_mm=via_drill_mm,
            staggered=self.staggered.GetValue(),
            net_name=net_name,
            show_stats=self.show_stats.GetValue(),
            units=self.unit,
            window_pos_x=self.GetPosition().x,
            window_pos_y=self.GetPosition().y
        )


