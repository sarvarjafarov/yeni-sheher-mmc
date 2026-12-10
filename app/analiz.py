"""5-ci agent: müraciəti bazadakı faktlarla tutuşdurur.

Nəyin tapıntı sayıldığını və sübutu (cədvəl, sətir, rəqəm) bu fayldakı kod müəyyən edir. Agent risk,
izah və tövsiyə verir, mətndəki uyğunsuzluqları axtarır. İşçilərin adı agentə göndərilmir.
"""
import json
import re
from datetime import timedelta

from app import agentler, baza
from app.agentler import BOS, METN, PUL_TELEBI, TECILILIK, _sxem
from app.baza import sirket

COX_TEMIR = 10  # bu qədər və daha çox qəza təmiri görən obyekt tapıntıdır (obyektlərin təxminən 7%-i)
FAKTURA, ETIK = "Ödənilib, problem qalır", "Etik şikayət"
GIZLI_NOVLER = {FAKTURA, ETIK}  # yalnız əməkdaşa
QAYDALAR = ("SLA-02", "TK-01", "ET-01", "ÖD-01", "MS-01")


def _azn(x):
    return f"{x:,.0f}".replace(",", " ") + " AZN"


def _siyahi(x, hedd=5):
    return ", ".join(x[:hedd]) + (f" və daha {len(x) - hedd}" if len(x) > hedd else "")


def _sira(n):
    """3 -> '3-cü'"""
    son = {1: "ci", 2: "ci", 3: "cü", 4: "cü", 5: "ci", 6: "cı", 7: "ci", 8: "ci", 9: "cu"}
    return f"{n}-{son[n % 10] if n % 10 else {1: 'cu', 2: 'ci', 3: 'cu', 4: 'cı', 5: 'ci'}.get(n // 10 % 10, 'cı')}"


class Faktlar:
    """Bir müraciət üçün alətlər. Hər tapılan fakt F1, F2... id-si alır."""

    def __init__(self, nomre, indi):
        self.m = baza.muraciet_tap(nomre)
        self.xam = sirket.query("SELECT citizen_id, street_id, department_id, assigned_employee_id FROM complaints WHERE tracking_no = ?", (nomre,))[0]
        self.indi, self.tapilan, self._neticeler = indi, {}, {}
        self.hava_setri = None
        self.bir_il = (indi - timedelta(days=365)).isoformat(timespec="minutes")

    def aletler(self):
        bos = _sxem()
        sadeler = {
            "citizen_history": (self.tekrar, "Vətəndaşın son 12 ayda eyni problemlə əvvəlki müraciətləri."),
            "overdue_complaints": (self.gecikme, "Bu küçədə vaxtı keçmiş açıq müraciətlər."),
            "assets_on_street": (self.kohne, "Bu küçədə tez-tez qəza təmiri görən obyektlər."),
            "invoices": (self.faktura, "Bu küçə üzrə ödənilmiş təmir fakturaları və sonrakı şikayətlər."),
            "weather_on": (self.hava, "Müraciət günü hava."),
        }
        return {ad: (f, izah, bos) for ad, (f, izah) in sadeler.items()} | {
            "ethics_reports": (self.etik, "Pul və ya hədiyyə tələbi barədə şikayətdə işçinin əvvəlki etik şikayətləri.",
                               _sxem(sitat=METN, isci_adi={"anyOf": [METN, BOS]}))}

    def _tapinti(self, nov, risk, subut, agent_ucun=None, qisa=None):
        """Faktı qeyd edir. Alət iki dəfə çağırılsa, eyni fakt təkrarlanmır."""
        kohne = next((f for f in self.tapilan.values() if f["nov"] == nov), None)
        f = kohne or {"id": f"F{len(self.tapilan) + 1}"}
        f |= {"nov": nov, "risk": risk, "subut": subut, "agent_ucun": agent_ucun or subut, "qisa": qisa}
        self.tapilan[f["id"]] = f
        return [{"fakt_id": f["id"], "nov": nov, "en_az_risk": risk, "melumat": f["agent_ucun"]}], subut

    def tekrar(self, indi):
        r = [x for x in sirket.citizen_history(self.xam["citizen_id"], 1000)
             if x["category"] == self.m["category"] and x["tracking_no"] != self.m["tracking_no"] and x["created_at"] >= self.bir_il]
        if not r:
            return [], "complaints: vətəndaşın son 12 ayda bu problemlə əvvəlki müraciəti yoxdur"
        say = len(r) + 1
        return self._tapinti("Təkrar narazılıq", "yüksək" if say >= 3 else "aşağı",
                             f"complaints: son 12 ayda eyni vətəndaşın “{self.m['kateqoriya']}” üzrə {_sira(say)} müraciəti. Əvvəlkilər: "
                             + _siyahi([f"{x['tracking_no']} ({x['created_at'][8:10]}.{x['created_at'][5:7]}.{x['created_at'][:4]}, {x['status']})" for x in r]),
                             qisa=f"son 12 ayda bu problem üzrə {_sira(say)} müraciətinizdir")

    def gecikme(self, indi):
        r = [x for x in sirket.overdue_complaints(self.indi)
             if x["street_id"] == self.xam["street_id"] and x["tracking_no"] != self.m["tracking_no"]]
        if not r:
            return [], "complaints: bu küçədə vaxtı keçmiş açıq müraciət yoxdur"
        eyni = sum(x["category"] == self.m["category"] for x in r)
        return self._tapinti("Gecikmə", "orta" if eyni else "aşağı",
                             f"complaints: {self.m['kuce']} üzrə {len(r)} açıq müraciətin vaxtı keçib (eyni problem üzrə: {eyni}). "
                             + _siyahi([f"{x['tracking_no']} (son tarix {baza.tarix(x['deadline'])})" for x in r]),
                             qisa=f"küçənizdə vaxtı keçmiş {len(r)} müraciət var")

    def kohne(self, indi):
        r = [x for x in sirket.assets_on_street(self.xam["street_id"], self.m["category"]) if x["qeza_temiri_sayi"] >= COX_TEMIR]
        if not r:
            return [], f"assets: bu küçədə {COX_TEMIR} və daha çox qəza təmiri görən aidiyyəti obyekt yoxdur"
        pis = r[0]["veziyyet"] == "pis" and r[0]["qeza_temiri_sayi"] >= 2 * COX_TEMIR
        return self._tapinti("Köhnə infrastruktur", "yüksək" if pis else "orta",
                             f"assets, asset_maintenance: {len(r)} obyekt {COX_TEMIR} və daha çox qəza təmiri görüb. "
                             + _siyahi([f"{x['kod']} ({x['nov']}, {x['qurasdirma_ili']}-ci il, vəziyyəti {x['veziyyet']}): {x['qeza_temiri_sayi']} təmir" for x in r], 3),
                             qisa="küçədə tez-tez təmir olunan köhnə avadanlıq var")

    def faktura(self, indi):
        gun = self.indi.date().isoformat()
        r = {x["id"]: x for x in sirket.invoices_of(department_id=self.xam["department_id"], date_to=gun)
             if self.m["kuce"] in x["tesvir"] and x["odenis_tarixi"]}.values()
        if not r:
            return [], "invoices: bu küçənin adı keçən ödənilmiş təmir fakturası yoxdur"
        r = sorted(r, key=lambda x: x["tarix"])
        sonra = sirket.query("SELECT created_at FROM complaints WHERE street_id = ? AND department_id = ? AND created_at > ? AND tracking_no != ?",
                             (self.xam["street_id"], self.xam["department_id"], r[0]["tarix"] + "T23:59", self.m["tracking_no"]))
        son = sum(x["created_at"] > r[-1]["tarix"] + "T23:59" for x in sonra)
        bos = sum(x["work_order_id"] is None for x in r)
        sirketler = sorted({x["sirket"] for x in r})
        return self._tapinti(FAKTURA, "yüksək" if bos else "orta",
                             f"invoices, payments: {len(r)} ödənilmiş faktura, cəmi {_azn(sum(x['mebleg_azn'] for x in r))}, {', '.join(sirketler)}: "
                             + _siyahi([f"{x['nomre']} ({x['tarix'][8:]}.{x['tarix'][5:7]}.{x['tarix'][:4]}, {_azn(x['mebleg_azn'])})" for x in r], 6)
                             + (f". DİQQƏT: {bos} fakturada iş sifarişi yoxdur" if bos else ". Hamısında iş sifarişi var")
                             + f". complaints: ilk fakturadan sonra eyni küçədən bu şöbəyə daha {len(sonra)} şikayət gəlib (son fakturadan sonra: {son})")

    def etik(self, indi, sitat, isci_adi):
        if len(sitat) < 4 or sitat not in self.m["text"]:
            raise ValueError("sitat müraciətin mətnində hərfi-hərfinə olmalıdır")
        isciler = {}  # id -> bu müraciətlə əlaqəsi
        if isci_adi:
            sozler = baza._sade(isci_adi).split()
            for e in sirket.query("SELECT id, ad_soyad FROM employees"):
                hisseler = baza._sade(e["ad_soyad"]).split()
                if all(any(s.startswith(h) for s in sozler) for h in hisseler):  # şəkilçili ad da tapılsın: "Rəhimovun"
                    isciler[e["id"]] = "mətndə adı çəkilir"
        adla = bool(isciler)
        if not adla:
            for x in sirket.query("SELECT tracking_no, assigned_employee_id AS isci FROM complaints WHERE citizen_id = ? AND created_at >= ? "
                                  "AND tracking_no != ? AND assigned_employee_id IS NOT NULL ORDER BY created_at DESC",
                                  (self.xam["citizen_id"], self.bir_il, self.m["tracking_no"])):
                isciler.setdefault(x["isci"], f"vətəndaşın əvvəlki {x['tracking_no']} müraciətinin icraçısı")
        teyin = self.xam["assigned_employee_id"]
        if teyin:
            isciler[teyin] = (isciler[teyin] + ", " if teyin in isciler else "") + "bu müraciətin icraçısı"
        setirler, sayi = [], 0
        for i, elaqe in isciler.items():
            q = sirket.query("SELECT r.id, r.status, e.ad_soyad FROM ethics_reports r JOIN employees e ON e.id = r.haqqinda_employee_id "
                             "WHERE r.haqqinda_employee_id = ? ORDER BY r.vaxt", (i,))
            if q:
                sayi = max(sayi, len(q))
                baxilmayib = sum(x["status"] == "baxılmayıb" for x in q)
                setirler.append((q[0]["ad_soyad"], i, f"({elaqe}): {len(q)} etik şikayət (baxılmamış: {baxilmayib}), sətirlər "
                                 + _siyahi([f"#{x['id']}" for x in q], 12)))
        bas = f"complaints: mətndə “{sitat}”. "
        bas += "" if adla else ("Mətndəki ad işçilər siyahısında tapılmadı. " if isci_adi else "İşçinin adı yazılmayıb. ")
        if not setirler:
            return self._tapinti(ETIK, "orta", bas + f"ethics_reports: yoxlanılan {len(isciler)} işçi haqqında əvvəlki şikayət yoxdur")
        return self._tapinti(ETIK, "yüksək" if sayi >= 3 else "orta",
                             bas + "ethics_reports: " + "; ".join(f"{ad} {s}" for ad, _, s in setirler),
                             agent_ucun=bas + "ethics_reports: " + "; ".join(f"İşçi #{i} {s}" for _, i, s in setirler))

    def hava(self, indi):
        h = self.hava_setri = sirket.weather_on(self.m["created_at"])
        if not h:
            return {}, "weather_daily: bu gün üçün məlumat yoxdur"
        return h, "weather_daily: " + self.hava_metni()

    def hava_metni(self):
        h = self.hava_setri
        return (f"{h['tarix'][8:]}.{h['tarix'][5:7]}.{h['tarix'][:4]}, {h['hava']}, {h['temp_min']}…{h['temp_max']}°C, "
                f"yağış {h['yagis_mm']} mm, külək {h['kulek_ms']} m/s")


def analiz(n, f, yoxlayicinin_sebebi):
    """n.cixis = {"tapintilar": [...], "sebeb": ...}. Sübut və növ kodun yazdığıdır."""
    m = f.m
    giris = {
        "muraciet": m["text"], "tarix": m["created_at"], "kuce": f"{m['kuce']}, {m['rayon']} rayonu", "kateqoriya": m["kateqoriya"],
        "sobe": m["sobe"], "tecililik": m["urgency"], "planli_is": m["planli_is"], "esas_muraciet": m["esas_nomre"],
        "yoxlayicinin_sebebi": yoxlayicinin_sebebi,
        "daxili_qaydalar": [f"{p['kod']} {p['ad']}: {p['metn']}" for p in sirket.policies() if p["kod"] in QAYDALAR],
    }
    mecburi = {"citizen_history", "overdue_complaints", "assets_on_street", "invoices", "weather_on"}

    def yoxla(c):
        catmayan = mecburi - {ad for ad, _, _ in n.xam}
        if catmayan:
            return "Bu alətlər çağırılmayıb: " + ", ".join(sorted(catmayan))
        if PUL_TELEBI.search(m["text"]) and not any(ad == "ethics_reports" for ad, _, _ in n.xam):
            return "Mətndə pul tələbindən danışılır, ethics_reports aləti çağırılmalıdır."
        idler = [t["fakt_id"] for t in c["tapintilar"]]
        if sorted(idler) != sorted(f.tapilan):
            return f"tapintilar siyahısında hər fakt bir dəfə olmalıdır: {', '.join(f.tapilan) or 'fakt yoxdur, siyahı boş olmalıdır'}."
        for t in c["tapintilar"]:
            en_az = f.tapilan[t["fakt_id"]]["risk"]
            if TECILILIK.index(t["risk"]) < TECILILIK.index(en_az):
                return f"{t['fakt_id']} üçün risk azı {en_az} olmalıdır."
        for u in c["uygunsuzluqlar"]:
            if len(u["sitat"]) < 3 or u["sitat"] not in m["text"]:
                return f"Sitat müraciətin mətnində hərfi-hərfinə yoxdur: {u['sitat']}"
        melum = set(re.findall(r"\d+", json.dumps([giris, [r for _, _, r in n.xam]], ensure_ascii=False)))
        for t in c["tapintilar"] + c["uygunsuzluqlar"]:
            yad = set(re.findall(r"\d+", t["izah"] + " " + t["tovsiye"])) - melum
            if yad:
                return f"Faktlarda olmayan rəqəm: {', '.join(sorted(yad))}"
        if not c["tapintilar"] and not c["uygunsuzluqlar"] and c["sebeb"] != "Problem aşkar edilmədi.":
            return "Tapıntı yoxdur, sebeb dəqiq “Problem aşkar edilmədi.” olmalıdır."

    risk = {"type": "string", "enum": TECILILIK}
    sxem = _sxem(
        tapintilar={"type": "array", "items": _sxem(fakt_id=METN, risk=risk, izah=METN, tovsiye=METN)},
        uygunsuzluqlar={"type": "array", "items": _sxem(
            sahe={"type": "string", "enum": ["kateqoriya", "ünvan", "təcililik", "hava"]}, sitat=METN, risk=risk, izah=METN, tovsiye=METN)},
        sebeb=METN)
    agentler._isle(n, "analiz", f.aletler(), sxem, giris, yoxla, f.indi, effort="medium")

    c = n.cixis
    hamisi = [{"nov": f.tapilan[t["fakt_id"]]["nov"], "subut": f.tapilan[t["fakt_id"]]["subut"], "qisa": f.tapilan[t["fakt_id"]]["qisa"],
               "risk": t["risk"], "izah": t["izah"], "tovsiye": t["tovsiye"]} for t in c["tapintilar"]]
    deyer = {"kateqoriya": f"complaints: kateqoriya “{m['kateqoriya']}”", "ünvan": f"complaints: ünvan {m['kuce']}",
             "təcililik": f"complaints: təcililik {m['urgency']}", "hava": "weather_daily: " + (f.hava_metni() if f.hava_setri else "məlumat yoxdur")}
    hamisi += [{"nov": f"Uyğunsuzluq: {u['sahe']}", "subut": f"{deyer[u['sahe']]}, mətndə isə “{u['sitat']}”", "qisa": None,
                "risk": u["risk"], "izah": u["izah"], "tovsiye": u["tovsiye"]} for u in c["uygunsuzluqlar"]]
    hamisi.sort(key=lambda t: -TECILILIK.index(t["risk"]))
    n.cixis = {"tapintilar": hamisi, "sebeb": c["sebeb"]}
    return n


def vetendasa(tapintilar):
    """Vətəndaşa göstərilən hazır mətn. Maliyyə, etik və uyğunsuzluq tapıntıları burada heç vaxt görünmür."""
    qisalar = [t["qisa"] for t in tapintilar if t["qisa"] and t["nov"] not in GIZLI_NOVLER]
    metn = "; ".join(qisalar) or "müraciət baza ilə tutuşduruldu"
    return metn[0].upper() + metn[1:]
