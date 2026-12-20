# Copyright 2026 ozzy_sv https://github.com/ozzysv
#
# original plugin         https://github.com/ozzysv/ViaFence
#
# GPL-3.0 license

import json
import math
import os

class ViaFenceConfig:
    """Configuration for via fence placement"""
    def __init__(self, spacing_mm=1.0, track_to_via_gap_mm=0.25, 
                 via_diameter_mm=0.6, via_drill_mm=0.3, 
                 staggered=False, net_name="",
                 show_stats=True, units="mm",
                 window_pos_x=None, window_pos_y=None, placement="On contour", reverse=False):
        # spacing_mm is kept as the saved/backward-compatible track spacing value.
        self.placement=placement
        self.reverse=reverse
        self.spacing_mm = spacing_mm
        self.track_to_via_gap_mm = track_to_via_gap_mm
        self.via_diameter_mm = via_diameter_mm
        self.via_drill_mm = via_drill_mm
        self.staggered = staggered
        self.net_name = net_name
        self.show_stats = show_stats
        self.units = units if units in ("mm", "mils") else "mm"
        self.window_pos_x = window_pos_x
        self.window_pos_y = window_pos_y


CONFIG_FILE = os.path.join(os.path.expanduser("~/.viafence"), "via_fence_cfg.json")
PLUGIN_VERSION = "2.2.6"
MM_PER_MIL = 0.0254
def mm_to_mils(value_mm):
    return value_mm / MM_PER_MIL


def mils_to_mm(value_mils):
    return value_mils * MM_PER_MIL


def format_unit_value(value, decimals=4):
    """Format dialog numbers without unnecessary trailing zeros."""
    try:
        s = f"{float(value):.{decimals}f}"
        return s.rstrip('0').rstrip('.') if '.' in s else s
    except Exception:
        return str(value)


def display_length(value_mm, unit):
    """Return a length formatted for the currently selected display unit."""
    if unit == "mils":
        return f"{format_unit_value(mm_to_mils(value_mm), decimals=3)} mils"
    return f"{format_unit_value(value_mm, decimals=4)} mm"



def mode_file(edge):
    if edge=='shape':
        return os.path.join(os.path.dirname(CONFIG_FILE),"shape_fence_cfg.json")
    if edge:
        return os.path.join(os.path.dirname(CONFIG_FILE),"edge_fence_cfg.json")
    return CONFIG_FILE


def load_config(edge=False, minimum=None):
    cfg = _read_config(edge)
    if edge is True:
        cfg.track_to_via_gap_mm=max(cfg.track_to_via_gap_mm,minimum or 0)
    return cfg


def _read_config(edge):
    defaults = ViaFenceConfig()
    if edge:
        defaults.track_to_via_gap_mm=0.0 if edge=="shape" else 0.5
        source=mode_file(edge)
    else:
        source = CONFIG_FILE if os.path.exists(CONFIG_FILE) else os.path.join(os.path.dirname(__file__), "via_fence_cfg.json")
    if os.path.exists(source):
        try:
            with open(source, 'r') as f:
                data = json.load(f)
                return ViaFenceConfig(
                    placement=data.get("placement","On contour"),
                    reverse=data.get("reverse",False),
                    spacing_mm=data.get("spacing_mm", data.get("track_spacing_mm", 1.0)),
                    track_to_via_gap_mm=data.get("track_to_via_gap_mm", 0.25),
                    via_diameter_mm=data.get("via_diameter_mm", 0.6),
                    via_drill_mm=data.get("via_drill_mm", 0.3),
                    staggered=data.get("staggered", False),
                    net_name=data.get("net_name", ""),
                    show_stats=data.get("show_stats", True),
                    units=data.get("units", "mm"),
                    window_pos_x=data.get("window_pos_x", None),
                    window_pos_y=data.get("window_pos_y", None)
                )
        except:
            pass
    return defaults


def save_config(cfg,edge=False):
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(mode_file(edge), 'w') as f:
            json.dump({
                **({"placement":cfg.placement,"reverse":cfg.reverse} if edge=="shape" else {}),
                "spacing_mm": cfg.spacing_mm,
                "track_to_via_gap_mm": cfg.track_to_via_gap_mm,
                "via_diameter_mm": cfg.via_diameter_mm,
                "via_drill_mm": cfg.via_drill_mm,
                "staggered": cfg.staggered,
                "net_name": cfg.net_name,
                "show_stats": cfg.show_stats,
                "units": cfg.units,
                "window_pos_x": cfg.window_pos_x,
                "window_pos_y": cfg.window_pos_y
            }, f, indent=2)
    except Exception:
        pass


def parse_unit_value(ctrl, label, unit="mm", min_value=0.0, allow_zero=False):
    """
    Read a wx.TextCtrl value and return it in millimetres.
    The dialog may display either mm or mils.
    Accepts both 0.7 and 0,7.
    """
    raw = ctrl.GetValue().strip().replace(',', '.')
    try:
        value = float(raw)
    except ValueError:
        example = "0.7" if unit == "mm" else "27.56"
        raise ValueError(f"{label}: enter a valid number, for example {example}")

    if not math.isfinite(value):
        raise ValueError(label)
    if allow_zero:
        if value < min_value:
            raise ValueError(f"{label}: value must be >= {min_value}")
    else:
        if value <= min_value:
            raise ValueError(f"{label}: value must be > {min_value}")

    return mils_to_mm(value) if unit == "mils" else value



