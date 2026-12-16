"""Açılış penceresi: program hazırlanırken logo, ilerleme çubuğu ve adım yazısı.

Ağır modüller (sunucu, yörünge hesabı) yüklenmeden önce ekrana gelir; içerik tek parça HTML'dir.
"""
import html
import os

from .surum import SURUM

YAZI = {
    "tr": {"alt": "UYDU TAKİP · YER İSTASYONU", "basla": "Başlatılıyor…"},
    "en": {"alt": "SATELLITE TRACKING · GROUND STATION", "basla": "Starting…"},
}
ADIM = {
    "tr": {"sunucu": "Sunucu başlatılıyor…", "yorunge": "Yörünge verisi yükleniyor…", "gecis": "Geçişler hesaplanıyor…",
           "arayuz": "Arayüz yükleniyor…", "hazir": "Hazır"},
    "en": {"sunucu": "Starting server…", "yorunge": "Loading orbit data…", "gecis": "Calculating passes…",
           "arayuz": "Loading interface…", "hazir": "Ready"},
}
RENK = {"": ("#ffb000", "#ffd27a", "255,176,0", "#0b0d0c"), "klasik": ("#6f9fd6", "#a9c8ee", "111,159,214", "#0f1215")}


def html_uret(logo_svg, dil="tr", tema="", cagri=""):
    vurgu, acik, rgb, zemin = RENK.get(tema, RENK[""])
    y = YAZI.get(dil, YAZI["tr"])
    logo = logo_svg if tema != "klasik" else logo_svg.replace("#ffb000", vurgu).replace("#1c1300", "#0a1522")
    alt = html.escape(f"{cagri} · v{SURUM}" if cagri else f"v{SURUM}")
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;height:100%;background:{zemin};overflow:hidden;font-family:'Segoe UI',system-ui,sans-serif;color:#eef0ec;user-select:none;cursor:default}}
.w{{position:relative;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;padding-bottom:20px;box-sizing:border-box;
  border:1px solid #2a302b;background:radial-gradient(420px 250px at 50% 36%,rgba({rgb},.15),transparent 70%)}}
.w::before{{content:"";position:absolute;left:0;right:0;top:0;height:2px;background:linear-gradient(90deg,transparent,{vurgu},transparent)}}
.yorunge{{position:absolute;width:156px;height:156px;top:50%;left:50%;margin:-78px 0 0 -78px;border:1px dashed rgba({rgb},.28);border-radius:50%;animation:don 9s linear infinite}}
.yorunge i{{position:absolute;top:-5px;left:50%;width:9px;height:9px;margin-left:-4px;border-radius:50%;background:{vurgu};box-shadow:0 0 12px {vurgu}}}
.kap{{position:relative;width:156px;height:156px;display:flex;align-items:center;justify-content:center}}
.logo{{width:96px;height:96px;position:relative;filter:drop-shadow(0 0 20px rgba({rgb},.45));animation:gir .9s cubic-bezier(.2,.8,.2,1) both,parla 2.6s ease-in-out .9s infinite}}
.logo svg{{width:100%;height:100%}}
h1{{margin:8px 0 0;font-size:27px;letter-spacing:6px;font-weight:700;animation:yuk .7s .25s both}}
h1 b{{color:{vurgu}}}
.alt{{font-size:10.5px;letter-spacing:3px;color:#8b9489;margin-top:5px;animation:yuk .7s .4s both}}
.bar{{width:300px;height:3px;background:#1d221f;border-radius:3px;margin-top:24px;overflow:hidden;animation:yuk .6s .55s both}}
.bar i{{display:block;height:100%;width:4%;background:linear-gradient(90deg,{vurgu},{acik});border-radius:3px;transition:width .45s ease;box-shadow:0 0 10px {vurgu}}}
.adim{{margin-top:11px;font:12px Consolas,monospace;color:#a9b0a6;height:16px;animation:yuk .6s .6s both}}
.ver{{position:absolute;bottom:10px;font:10px Consolas,monospace;color:#59615a}}
@keyframes gir{{from{{opacity:0;transform:scale(.6) rotate(-10deg)}}to{{opacity:1;transform:none}}}}
@keyframes yuk{{from{{opacity:0;transform:translateY(10px)}}to{{opacity:1;transform:none}}}}
@keyframes parla{{50%{{filter:drop-shadow(0 0 32px rgba({rgb},.75))}}}}
@keyframes don{{to{{transform:rotate(360deg)}}}}
</style></head><body><div class="w">
<div class="kap"><div class="yorunge"><i></i></div><div class="logo">{logo}</div></div>
<h1>ORBIT<b>SHELTER</b></h1><div class="alt">{y['alt']}</div>
<div class="bar"><i id="b"></i></div><div class="adim" id="s">{y['basla']}</div><div class="ver">{alt}</div>
</div><script>function adim(t,p){{document.getElementById('s').textContent=t;document.getElementById('b').style.width=p+'%';}}</script></body></html>"""


def logo_oku(kok):
    with open(os.path.join(kok, "arayuz", "simge.svg"), encoding="utf-8") as f:
        return f.read()
