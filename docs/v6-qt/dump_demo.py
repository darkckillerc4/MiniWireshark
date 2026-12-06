# Runs the Tk app invisibly in Demo Mode for N seconds and dumps real demo data to JSON
# (the Qt previews draw this, nothing invented). usage: python dump_demo.py <app.py> <out.json> [secs]
import gc, json, os, runpy, sys, time, tkinter, tempfile
SRC, OUT = sys.argv[1], sys.argv[2]; SECS = float(sys.argv[3]) if len(sys.argv) > 3 else 60
D = tempfile.mkdtemp(prefix="mwdump-")
CFG = os.path.join(D, "settings.json")
json.dump({"general": {"show_welcome": False, "welcome_version": "5.3.4", "tips": False},
           "health": {"active_checks": False}}, open(CFG, "w"))
os.environ.update(MINIWIRESHARK_DATA=D, MINIWIRESHARK_CONFIG=CFG, MINIWIRESHARK_NO_RUNTIME="1",
                  MINIWIRESHARK_NO_CACHED_START="1", MINIWIRESHARK_NO_ELEVATE="1")
_init = tkinter.Tk.__init__
def _off(self, *a, **k):
    _init(self, *a, **k); self.attributes("-alpha", 0.0)
tkinter.Tk.__init__ = _off
tkinter.Misc.focus_force = lambda self: None
def driver(self, n=0):
    gc.unfreeze()
    app = next(o for o in gc.get_objects() if type(o).__name__ == "MiniWireshark" and hasattr(o, "root"))
    G = type(app).__init__.__globals__; G["FEATURES"]["auto_update_check"] = False
    pump = lambda s: G["_gui_pump"](app.root, s, None, s + 10)
    pump(3); app.start_demo(); pump(SECS)
    m = app.model; now = time.time(); out = {"secs": SECS}
    for name in ("bytes_down", "bytes_up", "packets"):
        out[name] = [v for _b, v in m.metrics.series[name].series(1, 300, now)]
    out["protocols"] = [[p, b] for p, b in m.metrics.top_protocols(recent_minutes=5, n=7)]
    devs = sorted(m.registry.by_key.values(), key=lambda d: -(d.bytes_up + d.bytes_down))
    out["devices"] = [{"name": app.device_label(d), "ip": getattr(d, "ip", ""), "up": d.bytes_up, "down": d.bytes_down,
                       "kind": str(getattr(d, "cls", "") or ""), "state": str(getattr(d, "state", ""))} for d in devs]
    from collections import Counter
    g = Counter()
    for w in m.websites.values(): g[w.registrable] += w.requests
    out["sites"] = g.most_common(8)
    out["alerts"] = [{"sev": str(a.severity), "text": str(getattr(a, "title", "") or getattr(a, "reason", ""))}
                     for a in list(m.alerts.alerts.values())[:8]]
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, default=str)
    print("dumped", {k: (len(v) if isinstance(v, list) else v) for k, v in out.items()})
    os._exit(0)
tkinter.Misc.mainloop = driver
sys.argv = [SRC]
runpy.run_path(SRC, run_name="__main__")
