import pytest

from app import analiz, axin, baza
from app.baza import sirket
from tests.test_agentler import cavab, cinar, gonder, qebul, tesnifat, yoxlayici


def muraciet(claude, client, metn, kuce, kateqoriya, sobe, tecililik="orta", **d):
    qebul(claude, sirket.query("SELECT ad FROM streets WHERE id = ?", (kuce,))[0]["ad"], kuce)
    tesnifat(claude, kateqoriya, sobe, tecililik)
    pul = bool(analiz.PUL_TELEBI.search(metn))
    son = "yüksək" if pul else tecililik
    claude.qur("Yoxlayıcı", *yoxlayici(claude, kuce, kateqoriya, son, razi=son == tecililik, pul=pul))
    cavab(claude, "qəbul")
    nomre, kod = gonder(client, metn=metn, **d)
    return nomre, kod, {t["nov"]: t for t in baza.analizler().get(nomre, [])}


@pytest.fixture
def parol(monkeypatch, claude):
    monkeypatch.setattr(baza, "lovhe_parolu", lambda: "sinaq-parol")
    return ("emekdas", "sinaq-parol")


def test_gecikme_ve_kohne_infrastruktur(claude, client, parol):
    cinar(claude)
    nomre, kod = gonder(client)
    t = {x["nov"]: x for x in baza.analizler()[nomre]}
    assert set(t) == {"Gecikmə", "Köhnə infrastruktur"}
    assert "4 açıq müraciətin vaxtı keçib" in t["Gecikmə"]["subut"]
    assert "SXS-038-01096 (Su xətti seqmenti, 1984-ci il, vəziyyəti pis): 21 təmir" in t["Köhnə infrastruktur"]["subut"]
    assert t["Köhnə infrastruktur"]["risk"] == "yüksək"
    s = client.get(f"/lovhe/{nomre}", auth=parol).text
    assert 'class="analiz var"' in s and "TÖVSİYƏ" in s and "son qərarı insan verir" in s
    assert "Analiz: 2 tapıntı" in client.get("/lovhe", auth=parol).text
    assert "küçənizdə vaxtı keçmiş 4 müraciət var" in client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert "vaxtı keçmiş 4" not in client.get(f"/izle/{nomre}").text


def test_odenilib_amma_problem_qalir(claude, client, parol):
    nomre, kod, t = muraciet(claude, client, "Gilas küçəsində yolda çuxur var.", 47, "yol_cuxuru", 5)
    f = t[analiz.FAKTURA]
    for x in ("6 ödənilmiş faktura", "143 352 AZN", "Sürət Tikinti MMC", "6 fakturada iş sifarişi yoxdur", "son fakturadan sonra: 8"):
        assert x in f["subut"], x
    assert f["risk"] == "yüksək"
    assert "Sürət Tikinti" in client.get(f"/lovhe/{nomre}", auth=parol).text
    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    for gizli in ("faktura", "Sürət", "AZN", "İZAH", "TÖVSİYƏ", "Ödənilib"):
        assert gizli not in s, gizli


def test_basqa_sobenin_fakturasi_sayilmir(claude, client):
    _, _, t = muraciet(claude, client, "Gilas küçəsində işıq yanmır.", 47, "kuce_isigi", 6)
    assert analiz.FAKTURA not in t


def test_etik_sikayet_adla(claude, client, parol):
    claude.analiz_qur(etik={"sitat": "pul istədi", "isci_adi": "İlqar Rəhimovun"})
    nomre, kod, t = muraciet(claude, client, "Dəniz küçəsində su yoxdur, İlqar Rəhimov pul istədi.", 20, "su_kesintisi", 1)
    f = t[analiz.ETIK]
    assert "İlqar Rəhimov (mətndə adı çəkilir): 11 etik şikayət (baxılmamış: 9)" in f["subut"] and f["risk"] == "yüksək"
    sorgu = str([p["messages"] for a, p in claude.sorgular if a == "Analiz"])
    assert "İşçi #7" in sorgu
    s = client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert "etik" not in s.lower() and "Rəhimov" not in s


def test_etik_sikayet_adsiz_ve_qeydsiz(claude, client):
    claude.analiz_qur(etik={"sitat": "usta pul istədi", "isci_adi": None})
    _, _, t = muraciet(claude, client, "Dəniz küçəsində su yoxdur, usta pul istədi.", 20, "su_kesintisi", 1)
    assert "İşçinin adı yazılmayıb" in t[analiz.ETIK]["subut"] and "əvvəlki şikayət yoxdur" in t[analiz.ETIK]["subut"]
    assert t[analiz.ETIK]["risk"] == "orta"


def test_pul_telebi_gozden_qacmir(claude, client):
    nomre, _, t = muraciet(claude, client, "Dəniz küçəsində su yoxdur, usta pul istədi.", 20, "su_kesintisi", 1)
    assert not t and baza.novbe_tap(nomre)["analiz"] == "xəta"  # agent aləti çağırmadı
    assert baza.novbe_tap(nomre)["veziyyet"] == "hazır"  # müraciətə təsir etmir
    assert "ethics_reports" in baza.loglar(nomre)[-2]["xeta"]


@pytest.mark.parametrize("metn,var", [
    ("usta pul istədi", True), ("məndən 50 manat tələb etdi", True), ("rüşvət", True), ("işçi pul istəyir", True),
    ("Hörmətli Mərkəz! Su istəyirik", False), ("pul ödəmək istəyirəm", False), ("pulu ödəmişik. Cavab istəyir", False)])
def test_pul_telebi_nümunəsi(metn, var):
    assert bool(analiz.PUL_TELEBI.search(metn)) == var


def test_tekrar_narazliq(claude, client):
    v = sirket.query("SELECT c.* FROM citizens c WHERE c.id = 15166")[0]  # su_kesintisi üzrə 4 müraciəti var
    nomre, kod, t = muraciet(claude, client, "Dəniz küçəsində yenə su yoxdur.", 20, "su_kesintisi", 1,
                             ad_soyad=v["ad_soyad"], telefon=v["telefon"])
    evvel = sirket.query("SELECT COUNT(*) n FROM complaints WHERE citizen_id = 15166 AND category = 'su_kesintisi' "
                         "AND created_at >= '2025-12-10T20:30' AND tracking_no != ?", (nomre,))[0]["n"]
    assert evvel >= 1 and f"{analiz._sira(evvel + 1)} müraciəti" in t["Təkrar narazılıq"]["subut"]
    assert f"{analiz._sira(evvel + 1)} müraciətinizdir" in client.get(f"/izle/{nomre}", params={"kod": kod}).text


def tapintisiz_kuce():
    """Su kəsintisi üçün heç bir fakt olmayan küçə."""
    gecikmis = {m["street_id"] for m in sirket.overdue_complaints(baza.simdi())}
    for k in sirket.query("SELECT id FROM streets"):
        if k["id"] not in gecikmis and all(a["qeza_temiri_sayi"] < analiz.COX_TEMIR for a in sirket.assets_on_street(k["id"], "kuce_isigi")):
            return k["id"]


def test_tapinti_yoxdursa(claude, client, parol):
    nomre, kod, t = muraciet(claude, client, "Küçədə işıq yanmır.", tapintisiz_kuce(), "kuce_isigi", 6)
    assert t == {} and baza.novbe_tap(nomre)["analiz"] == "bitdi"
    s = client.get(f"/lovhe/{nomre}", auth=parol).text
    assert "Problem aşkar edilmədi." in s and 'class="analiz var"' not in s
    assert "tapıntı</span>" not in client.get("/lovhe", auth=parol).text


@pytest.mark.parametrize("deyis,sehv", [
    ({"tapintilar": [{"fakt_id": "F9", "risk": "yüksək", "izah": "Uydurma", "tovsiye": "."}]}, "siyahı boş olmalıdır"),
    ({"uygunsuzluqlar": [{"sahe": "kateqoriya", "sitat": "işıq", "risk": "aşağı", "izah": "777 dəfə", "tovsiye": "."}]}, "olmayan rəqəm: 777"),
    ({"uygunsuzluqlar": [{"sahe": "ünvan", "sitat": "Bakı", "risk": "aşağı", "izah": ".", "tovsiye": "."}]}, "hərfi-hərfinə yoxdur: Bakı"),
    ({"sebeb": "Hər şey pisdir."}, "Problem aşkar edilmədi."),
])
def test_uydurma_redd_edilir(claude, client, deyis, sehv):
    claude.analiz_qur(**deyis)
    nomre, _, t = muraciet(claude, client, "Küçədə işıq yanmır.", tapintisiz_kuce(), "kuce_isigi", 6)
    assert not t and baza.novbe_tap(nomre)["veziyyet"] == "hazır"
    assert sehv in next(x["xeta"] for x in baza.loglar(nomre) if x["agent"] == "Analiz")


def test_uygunsuzluq(claude, client, parol):
    claude.analiz_qur(uygunsuzluqlar=[{"sahe": "hava", "sitat": "qar yağır", "risk": "aşağı", "izah": "Hava aydındır.", "tovsiye": "Dəqiqləşdirin."}])
    nomre, _, t = muraciet(claude, client, "Küçədə qar yağır, işıq yanmır.", tapintisiz_kuce(), "kuce_isigi", 6)
    assert "10.12.2026, aydın, 6.0…15.1°C" in t["Uyğunsuzluq: hava"]["subut"]


def test_parol(claude, client, parol):
    _, _, t = muraciet(claude, client, "Gilas küçəsində yolda çuxur var.", 47, "yol_cuxuru", 5)
    for link in ("/lovhe", "/lovhe/YXM-2612-038038"):
        r = client.get(link)
        assert r.status_code == 401 and "Basic" in r.headers["www-authenticate"] and "Sürət" not in r.text
        assert client.get(link, auth=("x", "yanlış")).status_code == 401
        assert client.get(link, auth=parol).status_code == 200
    assert client.get("/muraciet").status_code == 200


def test_parol_yazilmayibsa_gizli_tapinti_gorunmur(claude, client):
    nomre, _, t = muraciet(claude, client, "Gilas küçəsində yolda çuxur var.", 47, "yol_cuxuru", 5)
    assert analiz.FAKTURA in t
    s = client.get(f"/lovhe/{nomre}").text
    for gizli in ("Sürət", "AZN", "Ödənilib", "TÖVSİYƏ", "İZAH", "Tapıntı var."):
        assert gizli not in s, gizli
    assert "LOVHE_PAROL" in client.get("/lovhe").text


def test_cavab_agenti_tapintini_gormur(claude, client):
    muraciet(claude, client, "Gilas küçəsində yolda çuxur var.", 47, "yol_cuxuru", 5)
    assert "Sürət" not in str([p for a, p in claude.sorgular if a == "Cavab"])


def test_server_dayananda_analiz_davam_edir(claude, client):
    cinar(claude)
    nomre, kod = gonder(client)
    baza.novbe_yenile(nomre, analiz="gözləyir")
    assert 'data-davam="1"' in client.get(f"/izle/{nomre}", params={"kod": kod}).text
    claude.analiz_qur()
    axin.yarimciqlari_davam_etdir()
    assert baza.novbe_tap(nomre)["analiz"] == "bitdi"
    assert 'data-davam="0"' in client.get(f"/izle/{nomre}", params={"kod": kod}).text


def test_sira_sekilcisi():
    assert [analiz._sira(n) for n in (2, 3, 4, 6, 9, 10, 12, 20)] == ["2-ci", "3-cü", "4-cü", "6-cı", "9-cu", "10-cu", "12-ci", "20-ci"]


def test_pul_telebi_tecili_ve_uc_is_gunu(claude, client):
    metn = "Mayak küçəsində su ustası İlqar Rəhimov təmir üçün məndən pul istədi."
    claude.analiz_qur(etik={"sitat": "pul istədi", "isci_adi": "İlqar Rəhimov"})
    kuce = sirket.find_street("Mayak küçəsi")
    nomre, kod, _ = muraciet(claude, client, metn, (kuce[0] if isinstance(kuce, list) else kuce)["id"], "arayis", 9, "aşağı")
    m = baza.muraciet_tap(nomre)
    assert (m["urgency"], m["deadline"]) == ("yüksək", "2026-12-15T20:30")  # cümə axşamından 3 iş günü
    assert "ən gec 15.12.2026, 20:30" in client.get(f"/izle/{nomre}", params={"kod": kod}).text
    assert any(x.startswith("ET-01") for x in baza.loglar(nomre)[2]["faktlar"])


def test_pul_telebi_sahe_isinin_muddetini_uzatmir(claude, client):
    claude.analiz_qur(etik={"sitat": "usta pul istədi", "isci_adi": None})
    nomre, _, _ = muraciet(claude, client, "Dəniz küçəsində su yoxdur, usta pul istədi.", 20, "su_kesintisi", 1)
    m = baza.muraciet_tap(nomre)
    assert m["urgency"] == "yüksək"
    assert baza.datetime.fromisoformat(m["deadline"]) == baza.simdi() + baza.timedelta(hours=sirket.sla_hours(1, "yüksək"))


def test_yoxlayici_pul_telebini_buraxa_bilmez(claude, client):
    qebul(claude, "Dəniz küçəsi", 20)
    tesnifat(claude, "arayis", 9, "aşağı")
    sehv = yoxlayici(claude, 20, "arayis", "aşağı")
    asagi = yoxlayici(claude, 20, "arayis", "aşağı", pul=True)[1]
    claude.qur("Yoxlayıcı", *sehv, asagi, yoxlayici(claude, 20, "arayis", "yüksək", razi=False, pul=True)[1])
    cavab(claude, "qəbul")
    nomre, _ = gonder(client, metn="Dəniz küçəsində usta pul istədi.")
    assert baza.muraciet_tap(nomre)["urgency"] == "yüksək"


@pytest.mark.parametrize("bas,son", [("2026-12-10T20:30", "2026-12-15T20:30"), ("2026-12-12T09:00", "2026-12-16T09:00"),
                                     ("2026-12-29T10:00", "2027-01-04T10:00")])  # həftəsonu və 31 dekabr sayılmır
def test_is_gunleri(bas, son):
    assert baza.is_gunu_sonra(baza.datetime.fromisoformat(bas), 3) == baza.datetime.fromisoformat(son)
