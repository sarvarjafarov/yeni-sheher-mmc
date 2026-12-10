"""Agentlərin ardıcıl işi. Arxa planda gedir, hər addım bitən kimi bazaya yazılır."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor

from app import agentler, analiz, baza
from app.agentler import Netice
from app.baza import sirket

AGENTLER = ["Qəbul", "Təsnifat", "Yoxlayıcı", "Analiz", "Cavab"]
MAKS_CEHD = 10  # bir müraciət üçün: API xərci sonsuz artmasın
_hovuz = ThreadPoolExecutor(max_workers=3, thread_name_prefix="agent")
_analiz_hovuzu = ThreadPoolExecutor(max_workers=3, thread_name_prefix="analiz")
_log = logging.getLogger("uvicorn.error")


def basla(nomre):
    _hovuz.submit(_tehlukesiz, nomre)


def yarimciqlari_davam_etdir():
    """Server dayananda yarıda qalan müraciətləri yenidən işə salır."""
    for nomre in baza.yarimciqlar():
        basla(nomre)
    for nomre in baza.analizi_yarimciqlar():
        analiz_basla(nomre)


def analiz_basla(nomre):
    """Analiz cavabla eyni anda gedir: vətəndaş onu gözləmir, cavab agenti isə tapıntıları görmür."""
    _analiz_hovuzu.submit(_analiz_et, nomre)


def _tehlukesiz(nomre):
    try:
        isle(nomre)
    except agentler.AgentXetasi as e:
        _log.warning("%s: %s", nomre, e)
        baza.novbe_yenile(nomre, veziyyet="xəta")
    except Exception:
        _log.exception("%s: gözlənilməz xəta", nomre)
        baza.novbe_yenile(nomre, veziyyet="xəta")


def _addim(novbe, agent, giris, funksiya, *arqumentler, izah):
    """Agenti işlədir və qərarını jurnala yazır. izah(netice) -> (vəziyyət, vətəndaşa qısa mətn, qərar)."""
    log_id = baza.log_basla(novbe["nomre"], novbe["cehd"], agent, giris)
    n, bas = Netice(), time.monotonic()
    try:
        funksiya(n, *arqumentler)
        veziyyet, qisa, qerar = izah(n)
    except Exception as e:
        baza.log_bitir(log_id, "xəta", time.monotonic() - bas, n, xeta=str(e) or repr(e))
        raise
    baza.log_bitir(log_id, veziyyet, time.monotonic() - bas, n, qisa, qerar)
    return n


def isle(nomre):
    novbe = baza.novbe_tap(nomre)
    if not baza.muraciet_tap(nomre):  # server cavabdan əvvəl dayanıbsa, müraciət artıq yazılmış ola bilər
        if novbe["cehd"] > MAKS_CEHD:
            raise agentler.AgentXetasi("Cəhd həddi dolub")
        if not _yoxla_ve_qeyde_al(novbe):
            return
        analiz_basla(nomre)
    _cavab_yaz(novbe)


def _yoxla_ve_qeyde_al(novbe):
    """İlk üç agent. Ünvan tapılmasa, sualı yazır və False qaytarır."""
    indi = baza.simdi()
    metn, elave = novbe["metn"], novbe["unvan_elave"]
    tam_metn = metn + (f"\nDəqiqləşdirilmiş ünvan: {elave}" if elave else "")
    kat = {k["kod"]: k for k in sirket.categories()}
    sobe = {s["id"]: s["ad"] for s in sirket.departments()}

    # 1. Qəbul
    kuce = None

    def qebul_izahi(n):
        nonlocal kuce
        if n.cixis["kuce_id"] is None:
            return "sual", "Küçə tapılmadı", "Ünvan soruşuldu: " + n.cixis["sual"]
        kuce = next(r for _, _, r in n.xam if r.get("id") == n.cixis["kuce_id"])
        return "bitdi", f"Küçə tapıldı: {kuce['ad']}, {kuce['rayon']} rayonu", f"Küçə: {kuce['ad']}, {kuce['rayon']} rayonu"

    q = _addim(novbe, "Qəbul", {"muraciet": metn, "deqiqlesdirilmis_unvan": elave}, agentler.qebul, metn, elave, indi, izah=qebul_izahi)
    if kuce is None:
        baza.novbe_yenile(novbe["nomre"], veziyyet="ünvan", sual=q.cixis["sual"], tehluke=int(q.cixis["tehluke"]))
        return False

    # 2. Təsnifat
    def tesnifat_izahi(n):
        c = n.cixis
        k = kat[c["kateqoriya"]]
        n.faktlar.append(f"{k['ad']}: şöbəsi {sobe[k['sobe_id']]}, default təcililiyi {k['default_tecililik']}")
        return ("bitdi", f"{sobe[k['sobe_id']]}, {c['tecililik']} təcililik",
                f"{k['ad']} · {sobe[k['sobe_id']]} · {c['tecililik']} təcililik")

    t = _addim(novbe, "Təsnifat", {"muraciet": tam_metn}, agentler.tesnifat, tam_metn, indi, izah=tesnifat_izahi).cixis

    # 3. Yoxlayıcı
    qaydalar = {r["id"]: r for r in sirket.urgency_rules()}

    def yoxlama_izahi(n):
        c = n.cixis
        n.faktlar += [f"Qayda {i}: {qaydalar[i]['veziyyet']} → {qaydalar[i]['tecililik']}" for i in c["qaydalar"]]
        if c["pul_telebi"]:
            n.faktlar.append(f"ET-01: pul tələbi barədə müraciət {baza.ETIK_IS_GUNU} iş günü ərzində araşdırılır → yüksək")
        tapinti = []
        if c["planli_is_id"]:
            p = next(p for ad, _, r in n.xam if ad == "planned_works_at" for p in r if p["id"] == c["planli_is_id"])
            tapinti.append(f"{p['nov']}, bitir {baza.tarix(p['bitme'])}")
        if c["esas_muraciet_id"]:
            oxsar = next(r for ad, g, r in n.xam if ad == "similar_open_complaints" and g["category"] == c["kateqoriya"])
            tapinti.append(f"{len(oxsar)} oxşar açıq müraciət tapıldı, birləşdirildi")
        deyisiklik = []
        if c["kateqoriya"] != t["kateqoriya"]:
            deyisiklik.append(f"növ: {kat[t['kateqoriya']]['ad']} → {kat[c['kateqoriya']]['ad']}")
            tapinti.append(f"şöbə dəqiqləşdirildi: {sobe[kat[c['kateqoriya']]['sobe_id']]}")
        if c["tecililik"] != t["tecililik"]:
            deyisiklik.append(f"təcililik: {t['tecililik']} → {c['tecililik']}")
            tapinti.append(f"təcililik {c['tecililik']} edildi")
        qerar = "Dəyişdirdi, " + ", ".join(deyisiklik) if deyisiklik else "Təsnifatı təsdiqlədi"
        qisa = "; ".join(tapinti) or "problemlə bağlı planlı iş və oxşar müraciət tapılmadı, qərar təsdiqləndi"
        return "bitdi", qisa[0].upper() + qisa[1:], qerar

    y = _addim(novbe, "Yoxlayıcı", {"muraciet": tam_metn, "kuce": kuce, "tesnifat": t}, agentler.yoxlayici,
               tam_metn, kuce, t, indi, izah=yoxlama_izahi).cixis

    baza.qeyde_al(novbe, kuce, kat[y["kateqoriya"]], y["tecililik"], y["planli_is_id"], y["esas_muraciet_id"], y["pul_telebi"])
    return True


def _analiz_et(nomre):
    """Analiz agenti. Alınmasa, müraciətə və cavaba təsir etmir."""
    try:
        novbe = baza.novbe_tap(nomre)
        f = analiz.Faktlar(nomre, baza.simdi())
        sebeb = next((x["sebeb"] for x in reversed(baza.loglar(nomre)) if x["agent"] == "Yoxlayıcı"), None)

        def izah(n):
            t = n.cixis["tapintilar"]
            qerar = f"{len(t)} tapıntı: " + ", ".join(f"{x['nov']} ({x['risk']})" for x in t) if t else "Problem aşkar edilmədi"
            return "bitdi", analiz.vetendasa(t), qerar

        _addim(novbe, "Analiz", {"muraciet": f.m["text"]}, analiz.analiz, f, sebeb, izah=izah)
        baza.novbe_yenile(nomre, analiz="bitdi")
    except Exception as e:
        _log.warning("%s: analiz alınmadı: %r", nomre, e)
        baza.novbe_yenile(nomre, analiz="xəta")


def _cavab_yaz(novbe):
    """Cavab. Müraciət artıq yazılıb, ona görə agent alınmasa da vətəndaş hazır mətnlə cavab alır."""
    m = baza.muraciet_tap(novbe["nomre"])
    qeza = m["category"] in agentler.QEZA_NOVLERI
    faktlar = {
        "muraciet": m["text"], "problem": m["kateqoriya"], "nomre": m["tracking_no"], "sobe": m["sobe"],
        "son_tarix": baza.tarix(m["deadline"]), "kuce": m["kuce"], "qeza": qeza, "esas_nomre": m["esas_nomre"],
        "planli_is": {"nov": m["planli_is"], "bitme": baza.tarix(m["planli_bitme"])} if m["planli_is"] else None,
        "qeza_protokolu": next(p["metn"] for p in sirket.policies() if p["kod"] == "QZ-01") if qeza else None,
    }
    try:
        metn = _addim(novbe, "Cavab", faktlar, agentler.cavab, faktlar, baza.simdi(),
                      izah=lambda n: ("bitdi", "Rəsmi cavab hazırdır", f"“{n.cixis['sablon']}” şablonu ilə cavab yazdı")).cixis["cavab"]
    except Exception as e:
        _log.warning("%s: cavab agenti alınmadı, hazır mətn göstərilir: %s", novbe["nomre"], e)
        metn = agentler.ehtiyat_cavab(faktlar)
    baza.novbe_yenile(novbe["nomre"], veziyyet="hazır", cavab=metn)
