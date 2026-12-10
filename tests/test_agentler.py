import hashlib
import re
import time

import anthropic
import httpx2
import pytest

from app import agentler, axin, baza
from app.baza import sirket

FORMA = {"ad_soyad": "Sınaq Vətəndaş", "telefon": "050 123 45 67", "metn": "Çinar küçəsi 14-də kanalizasiya daşıb."}


def gonder(client, **d):
    r = client.post("/muraciet", data=FORMA | d, follow_redirects=False)
    assert r.status_code == 303
    nomre, kod = re.fullmatch(r"/izle/(YXM-2612-\d{6})\?kod=(.+)", r.headers["location"]).groups()
    return nomre, kod


def qebul(claude, metn, kuce_id):
    claude.qur("Qəbul", [("find_street", {"metn": metn})],
               {"kuce_id": kuce_id, "sual": None, "tehluke": False, "sebeb": "Küçə mətndə yazılıb."})


def tesnifat(claude, kateqoriya, sobe_id, tecililik):
    claude.qur("Təsnifat", [("categories", {}), ("departments", {})],
               {"kateqoriya": kateqoriya, "sobe_id": sobe_id, "tecililik": tecililik, "sebeb": "Mətnə uyğundur."})


def yoxlayici(claude, kuce_id, kateqoriya, tecililik, razi=True, qaydalar=(), planli=None, esas=None, pul=False):
    return [[("urgency_rules", {}), ("planned_works_at", {"street_id": kuce_id}),
             ("similar_open_complaints", {"street_id": kuce_id, "category": kateqoriya})],
            {"raziyam": razi, "kateqoriya": kateqoriya, "tecililik": tecililik, "qaydalar": list(qaydalar),
             "planli_is_id": planli, "esas_muraciet_id": esas, "pul_telebi": pul, "sebeb": "Qaydalarla yoxlanıldı."}]


def cavab(claude, sablon):
    def yaz(f):
        return {"sablon": sablon, "sebeb": "Uyğun şablon.", "cavab": agentler.ehtiyat_cavab(f) + " SINAQ"}
    claude.qur("Cavab", [("response_template", {"nov": sablon})], yaz)


def cinar(claude):
    """Çinar küçəsi: bazada 3 oxşar açıq müraciət var, əsası 38035."""
    qebul(claude, "Çinar küçəsi", 38)
    tesnifat(claude, "kanalizasiya", 1, "yüksək")
    claude.qur("Yoxlayıcı", *yoxlayici(claude, 38, "kanalizasiya", "yüksək", qaydalar=[9], esas=38035))
    cavab(claude, "təkrar")


def test_tam_axin_birlesdirme_ile(claude, client):
    evvel = hashlib.sha256(baza.ORIJINAL.read_bytes()).hexdigest()
    cinar(claude)
    nomre, kod = gonder(client)
    m = sirket.query("SELECT * FROM complaints WHERE tracking_no = ?", (nomre,))[0]
    assert (m["duplicate_of"], m["category"], m["urgency"], m["status"]) == (38035, "kanalizasiya", "yüksək", "Yeni")
    assert m["assigned_employee_id"] == 6  # əsas müraciətin icraçısı
    assert m["deadline"] == "2026-12-11T00:30"
    hadiseler = [h["status"] for h in baza.hadiseler(m["id"])]
    assert hadiseler == ["Yeni", "Təsnif edildi", "Birləşdirildi", "Təyin edildi"]

    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    for x in ("Müraciətiniz qəbul olundu", "Hörmətli Sınaq Vətəndaş!", "SINAQ", "YXM-2612-038035", "Ulduz Məlikova", "11.12.2026, 00:30",
              "Küçə tapıldı: Çinar küçəsi", "3 oxşar açıq müraciət tapıldı"):
        assert x in s, x
    assert s.count('class="bitdi"') == 5

    j = client.get(f"/lovhe/{nomre}").text
    for x in ("Qəbul", "Təsnifat", "Yoxlayıcı", "Cavab", "Qaydalarla yoxlanıldı.", "Çinar küçəsi, Bağlar rayonu", "Qayda 9", "0,0 saniyə"):
        assert x in j, x
    assert "Sınaq Vətəndaş" not in j and "123 45 67" not in j
    assert f'href="/lovhe/{nomre}"' in client.get("/lovhe").text
    assert hashlib.sha256(baza.ORIJINAL.read_bytes()).hexdigest() == evvel


def test_kodsuz_sexsi_melumat_gorunmur(claude, client):
    cinar(claude)
    nomre, kod = gonder(client)
    for parametr in ({}, {"kod": "yanlış"}):
        s = client.get(f"/izle/{nomre}", params=parametr).text
        assert "Su təchizatı və kanalizasiya" in s
        for gizli in ("Sınaq", "Ulduz Məlikova", "Çinar", kod, "SINAQ"):
            assert gizli not in s, gizli


def test_unvan_sorusulur_sonra_davam_edir(claude, client):
    claude.qur("Qəbul", [("find_street", {"metn": "Yol pisdir"})],
               {"kuce_id": None, "sual": "Ünvanı dəqiqləşdirin: hansı küçədir?", "tehluke": True, "sebeb": "Küçə yazılmayıb."})
    nomre, kod = gonder(client, metn="Yol pisdir")
    assert not baza.muraciet_tap(nomre)
    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert "hansı küçədir?" in s and 'name="unvan"' in s and "012 400 01 01" in s
    assert 'name="unvan"' not in client.get(f"/izle/{nomre}").text
    assert client.post(f"/izle/{nomre}/unvan", data={"unvan": "Çinar küçəsi 14"}).status_code == 404  # kodsuz
    assert client.post(f"/izle/{nomre}/unvan", data={"unvan": " ", "kod": kod}).status_code == 422

    cinar(claude)
    r = client.post(f"/izle/{nomre}/unvan", data={"unvan": "Çinar küçəsi 14", "kod": kod}, follow_redirects=False)
    assert r.status_code == 303
    m = baza.muraciet_tap(nomre)
    assert m["text"] == "Yol pisdir. Ünvan: Çinar küçəsi 14"
    assert "cəhd 2" in client.get(f"/lovhe/{nomre}").text


def test_planli_is_ve_hessas_qrup(claude, client):
    qebul(claude, "Nar küçəsi", 39)
    tesnifat(claude, "istilik_yoxdur", 2, "orta")
    claude.qur("Yoxlayıcı", *yoxlayici(claude, 39, "istilik_yoxdur", "yüksək", razi=False, qaydalar=[7, 10], planli=432))
    cavab(claude, "planlı_iş")
    nomre, kod = gonder(client, metn="Nar küçəsində istilik yoxdur, evdə körpə var.")
    m = baza.muraciet_tap(nomre)
    assert (m["planli_is"], m["urgency"], m["esas_nomre"]) == ("İstilik sisteminin təmiri", "yüksək", None)
    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert "İstilik sisteminin təmiri, bitir 11.12.2026, 20:00; təcililik yüksək edildi" in s
    assert "Dəyişdirdi, təcililik: orta → yüksək" in client.get(f"/lovhe/{nomre}").text


def test_uydurma_rədd_edilir_ve_duzeldilir(claude, client):
    cinar(claude)
    duz = claude.ssenari["Yoxlayıcı"]
    uydurma = duz[1] | {"esas_muraciet_id": 99999}
    claude.qur("Yoxlayıcı", duz[0], uydurma, duz[1])
    nomre, _ = gonder(client)
    assert baza.muraciet_tap(nomre)["duplicate_of"] == 38035
    son = [p for a, p in claude.sorgular if a == "Yoxlayıcı"][-1]
    assert any("yoxlamadan keçmədi" in str(x["content"]) for x in son["messages"])


def test_bazada_olmayan_kuce_qebul_olunmur(claude, client):
    uydurma = {"kuce_id": 5, "sual": None, "tehluke": False, "sebeb": "Təxmin."}
    claude.qur("Qəbul", [("find_street", {"metn": "filan yer"})], uydurma, uydurma, uydurma)
    nomre, kod = gonder(client, metn="Filan yerdə su yoxdur")
    assert baza.novbe_tap(nomre)["veziyyet"] == "xəta" and not baza.muraciet_tap(nomre)


def _limit_xetasi():
    sorgu = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.RateLimitError("limit", response=httpx2.Response(429, request=sorgu), body=None)


def test_xetadan_sonra_yeniden_cehd(claude, client):
    claude.qur("Qəbul", _limit_xetasi())
    nomre, kod = gonder(client)
    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert "Yenidən cəhd et" in s and "429" not in s
    assert baza.loglar(nomre)[0]["xeta"] == "API limiti dolub (429)"
    cinar(claude)
    client.post(f"/izle/{nomre}/yeniden", data={"kod": kod})
    assert baza.novbe_tap(nomre)["veziyyet"] == "hazır"
    say = len(claude.sorgular)
    client.post(f"/izle/{nomre}/yeniden", data={"kod": kod})  # hazır müraciət yenidən işə düşmür
    assert len(claude.sorgular) == say


def test_cavab_agenti_alinmasa_hazir_metn(claude, client):
    cinar(claude)
    claude.qur("Cavab", _limit_xetasi())
    nomre, kod = gonder(client)
    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert "Hörmətli Sınaq Vətəndaş!" in s and "ona birləşdirildi" in s and s.count('class="bitdi"') == 5


def test_server_dayananda_is_itmir(claude, client):
    cinar(claude)
    nomre, _ = baza.novbeye_yaz("Sınaq Vətəndaş", "+994 50 123 45 67", "Çinar küçəsi 14-də kanalizasiya daşıb.")
    axin.yarimciqlari_davam_etdir()
    assert baza.novbe_tap(nomre)["veziyyet"] == "hazır"
    baza.novbe_yenile(nomre, veziyyet="işlənir")  # yazılandan sonra, cavabdan əvvəl dayanıb
    cavab(claude, "təkrar")
    axin.yarimciqlari_davam_etdir()
    assert len(sirket.query("SELECT id FROM complaints WHERE tracking_no = ?", (nomre,))) == 1
    assert baza.novbe_tap(nomre)["veziyyet"] == "hazır"


def test_arxa_planda_isleyir(claude, client, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(agentler, "_istemci", claude)
    cinar(claude)
    create = claude.create
    claude.beta.messages.create = lambda **p: (time.sleep(.1), create(**p))[1]
    bas = time.monotonic()
    nomre, kod = gonder(client)
    assert time.monotonic() - bas < .3
    assert "Müraciətinizə baxılır" in client.get(f"/izle/{nomre}/addimlar", params={"kod": kod}).text
    for _ in range(100):
        if baza.novbe_tap(nomre)["veziyyet"] != "işlənir":
            break
        time.sleep(.1)
    assert baza.novbe_tap(nomre)["veziyyet"] == "hazır"


def test_sexsi_melumat_api_ye_getmir(claude, client):
    cinar(claude)
    gonder(client, metn="Çinar küçəsi 14-də kanalizasiya daşıb, zəng edin: 055 987 65 43, FİN: 5ABC12D")
    hamisi = str([p["messages"] for _, p in claude.sorgular])
    for gizli in ("Sınaq Vətəndaş", "123 45 67", "987 65 43", "5ABC12D"):
        assert gizli not in hamisi, gizli


@pytest.mark.parametrize("deyisiklik, sehv", [
    ({"cavab": "Hörmətli {ad}! Baxılacaq."}, "hərfi-hərfinə"),
    ({"cavab": "Salam!"}, "Hörmətli"),
    ({"sablon": "qəbul"}, "şablonu"),
])
def test_cavab_yoxlamasi(claude, deyisiklik, sehv):
    f = {"nomre": "YXM-2612-038038", "sobe": "Yollar və səkilər", "son_tarix": "11.12.2026, 00:30", "qeza": False,
         "planli_is": None, "esas_nomre": "YXM-2612-038035"}
    duz = {"sablon": "təkrar", "cavab": agentler.ehtiyat_cavab(f), "sebeb": "."}
    claude.qur("Cavab", [("response_template", {"nov": "təkrar"})], duz | deyisiklik, duz)
    agentler.cavab(agentler.Netice(), f, baza.simdi())
    assert sehv in claude.sorgular[-1][1]["messages"][-2]["content"]


def test_qeza_cavabi_briqada_ved_etmir(claude):
    f = {"nomre": "YXM-2612-038038", "sobe": "İstilik və qaz təsərrüfatı", "son_tarix": "10.12.2026, 23:30", "qeza": True,
         "planli_is": None, "esas_nomre": None}
    duz = {"sablon": "qəza", "cavab": agentler.ehtiyat_cavab(f), "sebeb": "."}
    assert duz["cavab"].startswith("Hörmətli {ad}! Dərhal qəza xəttinə zəng edin: 012 400 01 01.")
    claude.qur("Cavab", [("response_template", {"nov": "qəza"})], duz | {"cavab": duz["cavab"] + " Qəza briqadası məlumatlandırılıb."},
               duz | {"cavab": duz["cavab"].replace(agentler.QEZA_XETTI, "")}, duz)
    n = agentler.cavab(agentler.Netice(), f, baza.simdi())
    assert n.cixis == duz and len(claude.sorgular) == 4  # hər iki səhv cavab geri qaytarılıb
