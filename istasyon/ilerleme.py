"""Rozetler ve rütbe. Puan; defterden, ses kayıtlarından ve izlenen geçişlerden hesaplanır."""
import json
import os
import threading

from .uydular import UYDULAR

RUTBELER = [(0, "cirak"), (100, "dinleyici"), (400, "operator"), (1000, "avci"), (2500, "sef"), (6000, "efsane")]


def uydu_qso(q):
    if q.get("ortam") == "internet":
        return False
    if q.get("yayilim") == "SAT":
        return True
    # Uydu alanı bulunmayan eski kayıtların rozetlerini koru.
    mhz = q.get("mhz")
    return mhz is not None and any(abs(mhz * 1e6 - f["hz"]) <= 15_000 for u in UYDULAR.values() for f in u["inis"])


def hesapla(ayar, qso, roleler, kayit, d):
    """Her rozet: (id, bugün, hedef)"""
    izlenen = d["izlenen"]
    rf = [q for q in qso if q.get("ortam") != "internet"]
    uydulu, roleli, bant = 0, 0, set()
    for q in rf:
        uydu = uydu_qso(q)
        uydulu += uydu
        mhz = q.get("mhz")
        if mhz is None:
            continue
        roleli += not uydu and (145.6 <= mhz < 145.8 or 438.6 <= mhz <= 440)
        if 144 <= mhz <= 146 or 430 <= mhz <= 440:
            bant.add(144 <= mhz <= 146)
    yer = {q["yer"].strip().casefold() for q in qso if (q["yer"] or "").strip()}
    roz = [
        ("kurulum", int(bool(ayar["cagri"]) and ayar["enlem"] is not None), 1),
        ("nobet", len(izlenen), 1), ("nobet10", len(izlenen), 10),
        ("zirve", sum(x["el"] >= 70 for x in izlenen), 1),
        ("gece", sum(bool(x["gece"]) for x in izlenen), 1),
        ("bes", len({x["norad"] for x in izlenen}), len(UYDULAR)),
        ("kayit", len(kayit), 1), ("nisanci", d["duzeltme"], 1),
        ("ilkqso", len(qso), 1), ("qso10", len(qso), 10), ("qso50", len(qso), 50),
        ("role", roleli, 1), ("ikibant", len(bant), 2), ("kasif", len(yer), 5),
        ("uyduqso", uydulu, 1), ("sstv", sum(q["mod"] == "SSTV" for q in rf), 1), ("rehber", len(roleler), 5),
    ]
    rozetler = [{"id": k, "n": min(n, h), "hedef": h, "var": n >= h} for k, n, h in roz]
    puan = (len(qso) * 50 + uydulu * 100 + len(izlenen) * 15 + min(len(kayit), 50) * 10 + min(d["duzeltme"], 20) * 20
            + sum(r["var"] for r in rozetler) * 50)
    no = max(i for i, (p, _) in enumerate(RUTBELER) if puan >= p)
    return {"puan": puan, "rutbe": RUTBELER[no][1], "taban": RUTBELER[no][0],
            "sonraki": RUTBELER[no + 1][0] if no + 1 < len(RUTBELER) else None, "rutbeler": [r for _, r in RUTBELER], "rozetler": rozetler}


class Ilerleme:
    def __init__(self, klasor):
        self.yol = os.path.join(klasor, "ilerleme.json")
        self._kilit = threading.Lock()
        self._d = {"izlenen": [], "duzeltme": 0, "bilinen": []}
        try:
            with open(self.yol, encoding="utf-8") as f:
                d = json.load(f)
            self._d = {"izlenen": [{"norad": int(x["norad"]), "bas": float(x["bas"]), "el": float(x["el"]), "gece": bool(x["gece"])} for x in d["izlenen"]],
                       "duzeltme": int(d["duzeltme"]), "bilinen": [str(x) for x in d["bilinen"]]}
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def al(self):
        with self._kilit:
            return json.loads(json.dumps(self._d))

    def _yaz(self):
        with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self._d, f)
        os.replace(self.yol + ".tmp", self.yol)

    def izlendi(self, g, gece):
        with self._kilit:
            if any(x["norad"] == g["norad"] and abs(x["bas"] - g["bas"]) < 1200 for x in self._d["izlenen"]):
                return
            self._d["izlenen"].append({"norad": g["norad"], "bas": g["bas"], "el": g["el"], "gece": gece})
            self._yaz()

    def duzeltildi(self):
        with self._kilit:
            self._d["duzeltme"] += 1
            self._yaz()

    def yeni_rozet(self, rozetler):
        """Daha önce haber verilmemiş kazanılmış rozetleri döndürür ve haber verilmiş sayar."""
        with self._kilit:
            yeni = [r["id"] for r in rozetler if r["var"] and r["id"] not in self._d["bilinen"]]
            if yeni:
                self._d["bilinen"] += yeni
                self._yaz()
            return yeni
