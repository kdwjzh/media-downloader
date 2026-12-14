"""1.2f spike: what a pywebview (WebView2) window does with the system's dark mode.

Not part of the app. Run from backend/:  uv run python ../scripts/spike/s14_theme.py
Prints, as JSON lines:
- the system setting (AppsUseLightTheme) and Windows build;
- what the page sees in prefers-color-scheme at load;
- the colour on screen inside the window while the page is still loading
  (background_color, i.e. what a flash would look like);
- whether forcing CoreWebView2Profile.PreferredColorScheme changes prefers-color-scheme
  at once and fires the media query's change event;
- the title bar attribute DWMWA_USE_IMMERSIVE_DARK_MODE (20) after pywebview set it.
"""

import ctypes
import http.server
import json
import sys
import threading
import time
import winreg

import webview

BG = sys.argv[1] if len(sys.argv) > 1 else "#1A1419"
PAGE = b"""<!doctype html><meta charset="utf-8"><title>t</title>
<body style="margin:0;background:#00FF00">
<script>
const mq = matchMedia('(prefers-color-scheme: dark)');
window.seen = {atLoad: mq.matches, changes: []};
mq.addEventListener('change', e => window.seen.changes.push(e.matches));
</script></body>"""


class Slow(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        time.sleep(3)  # the window shows background_color meanwhile
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *_):
        pass


def out(**kw):
    print(json.dumps(kw), flush=True)


def screen_pixel(x, y):
    dc = ctypes.windll.user32.GetDC(0)
    c = ctypes.windll.gdi32.GetPixel(dc, x, y)
    ctypes.windll.user32.ReleaseDC(0, dc)
    return f"#{c & 0xFF:02X}{(c >> 8) & 0xFF:02X}{(c >> 16) & 0xFF:02X}"


def dark_attr(hwnd):
    v = ctypes.c_int(-1)
    hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 20, ctypes.byref(v), 4)
    return v.value if hr == 0 else f"hr=0x{hr & 0xFFFFFFFF:08X}"


def run(window):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
        out(apps_use_light_theme=winreg.QueryValueEx(k, "AppsUseLightTheme")[0], build=sys.getwindowsversion().build)
    hwnd0, timeline, t0 = None, [], time.monotonic()
    while time.monotonic() - t0 < 5:  # colour in the middle of the window, from creation to load
        if window.native is not None and hwnd0 is None:
            hwnd0 = window.native.Handle.ToInt32()
        if hwnd0:
            r = ctypes.wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd0, ctypes.byref(r))
            px = screen_pixel((r.left + r.right) // 2, (r.top + r.bottom) // 2)
            if not timeline or timeline[-1][1] != px:
                timeline.append((round(time.monotonic() - t0, 2), px))
        time.sleep(0.02)
    out(timeline=timeline)
    form = window.native
    hwnd = form.Handle.ToInt32()
    rect = ctypes.wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
    cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
    out(while_loading=screen_pixel(cx, cy), background_color=BG, title_bar_dark_attr=dark_attr(hwnd))
    time.sleep(3)
    out(after_load=screen_pixel(cx, cy), seen=window.evaluate_js("window.seen"))

    from Microsoft.Web.WebView2.Core import CoreWebView2PreferredColorScheme as S  # type: ignore
    from System import Action  # type: ignore

    def force(value):
        # CoreWebView2 may only be touched on the UI thread.
        form.Invoke(Action(lambda: setattr(form.browser.webview.CoreWebView2.Profile, "PreferredColorScheme", value)))
        time.sleep(0.5)
        got = []
        form.Invoke(Action(lambda: got.append(str(form.browser.webview.CoreWebView2.Profile.PreferredColorScheme))))
        out(forced=str(value), read_back=got, matches=window.evaluate_js("matchMedia('(prefers-color-scheme: dark)').matches"),
            changes=window.evaluate_js("window.seen.changes"))

    force(S.Light)
    window.evaluate_js("location.reload()")
    time.sleep(4)
    out(after_reload_with_light=window.evaluate_js("window.seen"))
    force(S.Dark)
    force(S.Auto)
    window.destroy()


def main():
    import ctypes.wintypes  # noqa: F401

    server = http.server.HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    w = webview.create_window("s14", f"http://127.0.0.1:{server.server_port}/", width=600, height=400,
                              background_color=BG)
    webview.start(run, w)


if __name__ == "__main__":
    main()
