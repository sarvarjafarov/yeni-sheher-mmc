import pytest

from app import baza
from app.baza import sirket
from tests.test_agentler import FORMA, cinar, gonder


def test_forma_acilir(client):
    assert "Müraciət göndər" in client.get("/muraciet").text


@pytest.mark.parametrize("sahe,deyer", [("ad_soyad", " "), ("telefon", "123"), ("metn", "su")])
def test_yanlis_sahe_yazilmir(claude, client, sahe, deyer):
    r = client.post("/muraciet", data=FORMA | {sahe: deyer})
    assert r.status_code == 422 and f'id="x-{sahe}"' in r.text
    assert not sirket.query("SELECT * FROM muraciet_novbesi") and not claude.sorgular


def test_movcud_vetendas_tekrar_yaradilmir(claude, client):
    v = sirket.query("SELECT * FROM citizens WHERE id = 25000")[0]
    for ad, eynidir in ((v["ad_soyad"], True), ("Başqa Adam", False)):
        cinar(claude)
        # ikinci müraciətdə oxşarların sayı artır, əsas müraciət eyni qalır
        nomre, _ = gonder(client, ad_soyad=ad, telefon="0" + v["telefon"].removeprefix("+994 "))
        c = sirket.query("SELECT citizen_id FROM complaints WHERE tracking_no = ?", (nomre,))[0]
        assert (c["citizen_id"] == 25000) == eynidir


def test_html_tehlukesizdir(claude, client):
    cinar(claude)
    nomre, kod = gonder(client, metn="Çinar küçəsi <script>alert(1)</script>", ad_soyad="<b>Ad</b> Soyad")
    for link in ("/lovhe", f"/lovhe/{nomre}", f"/izle/{nomre}?kod={kod}"):
        s = client.get(link).text
        assert "<script>alert" not in s and "<b>Ad" not in s


def test_lovhe_butun_aciq_muracietleri_gosterir(client):
    aciq = sirket.query("SELECT COUNT(*) AS n FROM complaints WHERE status != 'Bağlandı'")[0]["n"]
    assert client.get("/lovhe").text.count("<article") == aciq == 112


def test_kohne_muracietin_jurnali_yoxdur(client):
    s = client.get("/lovhe/YXM-2612-038037").text
    assert "agentlər işə düşməzdən əvvəl" in s and "Müraciət veb kanalı ilə qəbul edildi" in s


def test_olmayan_nomre_404(client):
    assert client.get("/izle/YXM-0000-000000").status_code == 404
    assert client.get("/lovhe/YXM-0000-000000").status_code == 404


@pytest.mark.parametrize("giris,cixis", [("050 123 45 67", "+994 50 123 45 67"), ("+994501234567", "+994 50 123 45 67"), ("123", None)])
def test_telefon(giris, cixis):
    assert baza.telefon_formati(giris) == cixis


def test_renderde_parolsuz_lovhe_acilmir(claude, client, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    nomre = baza.sirket.query("SELECT tracking_no FROM complaints LIMIT 1")[0]["tracking_no"]
    assert client.get("/lovhe").status_code == client.get(f"/lovhe/{nomre}").status_code == 503
    monkeypatch.setattr(baza, "lovhe_parolu", lambda: "sinaq-parol")
    assert client.get("/lovhe").status_code == 401
    assert client.get("/lovhe", auth=("x", "sinaq-parol")).status_code == 200
    assert client.get("/muraciet").status_code == 200


def test_baki_vaxti():
    assert baza.saat() - baza.datetime.now(baza.ZoneInfo("UTC")).replace(tzinfo=None) > baza.timedelta(hours=3, minutes=59)
