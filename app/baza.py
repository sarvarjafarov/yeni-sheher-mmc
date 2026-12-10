"""Bazanın işçi surəti, müraciət növbəsi, agent jurnalı və müraciətin qeydə alınması.

Orijinal yenisehar.db dəyişdirilmir: tətbiq onun data/is_bazasi.db surətində işləyir.
Sıfırlamaq üçün surəti silib tətbiqi yenidən başlatmaq kifayətdir.
"""
import json
import os
import re
import secrets
import shutil
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values, load_dotenv

KOK = Path(__file__).resolve().parent.parent
ORIJINAL = KOK / "yenisehar_data" / "yenisehar.db"
load_dotenv(KOK / ".env")

# sirket.py bazanın yolunu import zamanı oxuyur, ona görə bu, importdan əvvəl olmalıdır
os.environ.setdefault("YXM_DB", str(KOK / "data" / "is_bazasi.db"))
IS_BAZASI = Path(os.environ["YXM_DB"])

if not IS_BAZASI.exists():
    IS_BAZASI.parent.mkdir(parents=True, exist_ok=True)
    muveqqeti = IS_BAZASI.with_name(f"{IS_BAZASI.name}.{os.getpid()}.tmp")
    shutil.copyfile(ORIJINAL, muveqqeti)
    os.replace(muveqqeti, IS_BAZASI)  # yarımçıq surət qalmasın

from yenisehar_data import sirket  # noqa: E402


@contextmanager
def yazi():
    """Bir yazı tranzaksiyası: ya hamısı yazılır, ya heç nə."""
    con = sirket.connect()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            yield con
    finally:
        con.close()


with yazi() as _con:
    # veziyyet: işlənir → hazır | ünvan (vətəndaşdan cavab gözləyir) | xəta
    _con.execute("""CREATE TABLE IF NOT EXISTS muraciet_novbesi (
        id INTEGER PRIMARY KEY, nomre TEXT UNIQUE NOT NULL, kod TEXT NOT NULL, yaradildi TEXT NOT NULL,
        ad_soyad TEXT NOT NULL, telefon TEXT NOT NULL, metn TEXT NOT NULL, unvan_elave TEXT,
        veziyyet TEXT NOT NULL, cehd INTEGER NOT NULL DEFAULT 1, sual TEXT, tehluke INTEGER NOT NULL DEFAULT 0, cavab TEXT)""")
    _con.execute("""CREATE TABLE IF NOT EXISTS agent_log (
        id INTEGER PRIMARY KEY, nomre TEXT NOT NULL, cehd INTEGER NOT NULL, agent TEXT NOT NULL, basladi TEXT NOT NULL,
        veziyyet TEXT NOT NULL, saniye REAL, qisa TEXT, qerar TEXT, sebeb TEXT, faktlar TEXT, aletler TEXT,
        giris TEXT, cixis TEXT, model TEXT, giris_token INTEGER, cixis_token INTEGER, xeta TEXT)""")
    _con.execute("CREATE INDEX IF NOT EXISTS ix_agent_log ON agent_log(nomre, cehd)")
    # analiz: NULL (hələ yazılmayıb) → gözləyir → bitdi | xəta
    if "analiz" not in {r["name"] for r in _con.execute("PRAGMA table_info(muraciet_novbesi)")}:
        _con.execute("ALTER TABLE muraciet_novbesi ADD COLUMN analiz TEXT")


# ------------------------------------------------------------------ köməkçilər

def saat():
    """Bakı vaxtı. Server başqa saat qurşağında (Render-də UTC) işləsə də, son tarixlər düz hesablansın."""
    return datetime.now(ZoneInfo("Asia/Baku")).replace(tzinfo=None)


def simdi():
    """İndiki vaxt. Demo üçün YXM_INDI ilə sabitlənə bilər, məsələn 2026-12-10T20:30."""
    sabit = os.environ.get("YXM_INDI")
    return datetime.fromisoformat(sabit) if sabit else saat()


def lovhe_parolu():
    """Hər dəfə .env-dən oxunur ki, parolu yazandan sonra tətbiqi yenidən başlatmaq lazım olmasın."""
    return (dotenv_values(KOK / ".env").get("LOVHE_PAROL") or os.environ.get("LOVHE_PAROL") or "").strip()


def tarix(t):
    return datetime.fromisoformat(t).strftime("%d.%m.%Y, %H:%M")


def maskala(metn):
    """FD-01: müraciət mətnindəki telefon və şəxsiyyət vəsiqəsi nömrələrini gizlədir."""
    metn = re.sub(r"(?<!\d)(?:\+?994|0)[\s()-]*\d{2}[\s()-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)", "[nömrə gizlədildi]", metn)
    metn = re.sub(r"\b(?:AZE\s?\d{8}|AA\s?\d{7})\b", "[sənəd gizlədildi]", metn, flags=re.I)
    return re.sub(r"\b(F[İIiı]N)(\W{0,3})[A-Z0-9]{7}\b", r"\1\2[gizlədildi]", metn, flags=re.I)


def telefon_formati(telefon):
    """Nömrəni bazadakı formata salır: '050 123 45 67' -> '+994 50 123 45 67'. Yanlışdırsa None."""
    r = re.sub(r"\D", "", telefon)
    if len(r) == 12 and r.startswith("994"):
        r = r[3:]
    elif len(r) == 10 and r.startswith("0"):
        r = r[1:]
    if len(r) != 9 or r.startswith("0"):
        return None
    return f"+994 {r[:2]} {r[2:5]} {r[5:7]} {r[7:]}"


def _sade(ad):
    return " ".join(ad.replace("I", "ı").replace("İ", "i").lower().split())


def _bir(sql, params):
    r = sirket.query(sql, params)
    return r[0] if r else None


# ------------------------------------------------------------------ növbə

def novbeye_yaz(ad_soyad, telefon, metn):
    """Müraciətə nömrə ayırır. Əsas cədvələ yalnız agentlər ünvanı tapıb yoxlayandan sonra düşür."""
    indi, kod = simdi(), secrets.token_urlsafe(12)
    with yazi() as con:
        yeni_id = con.execute("SELECT MAX((SELECT COALESCE(MAX(id), 0) FROM complaints), "
                              "(SELECT COALESCE(MAX(id), 0) FROM muraciet_novbesi)) + 1").fetchone()[0]
        nomre = f"YXM-{indi:%y%m}-{yeni_id:06d}"
        con.execute("INSERT INTO muraciet_novbesi (id, nomre, kod, yaradildi, ad_soyad, telefon, metn, veziyyet) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 'işlənir')",
                    (yeni_id, nomre, kod, indi.isoformat(timespec="minutes"), ad_soyad, telefon, maskala(metn)))
    return nomre, kod


def novbe_tap(nomre):
    return _bir("SELECT * FROM muraciet_novbesi WHERE nomre = ?", (nomre,))


def novbe_yenile(nomre, **saheler):
    with yazi() as con:
        con.execute(f"UPDATE muraciet_novbesi SET {', '.join(f'{k} = ?' for k in saheler)} WHERE nomre = ?",
                    (*saheler.values(), nomre))


def yeniden_basla(nomre, evvelki, unvan=None):
    """Gözləyən müraciəti yenidən işə qaytarır. İki dəfə basılsa, yalnız birincisi True alır."""
    with yazi() as con:
        return con.execute("UPDATE muraciet_novbesi SET veziyyet = 'işlənir', cehd = cehd + 1, sual = NULL, "
                           "unvan_elave = COALESCE(?, unvan_elave) WHERE nomre = ? AND veziyyet = ?",
                           (unvan and maskala(unvan), nomre, evvelki)).rowcount == 1


def yarimciqlar():
    return [r["nomre"] for r in sirket.query("SELECT nomre FROM muraciet_novbesi WHERE veziyyet = 'işlənir' ORDER BY id")]


def analizi_yarimciqlar():
    return [r["nomre"] for r in sirket.query("SELECT nomre FROM muraciet_novbesi WHERE analiz = 'gözləyir' ORDER BY id")]


# ------------------------------------------------------------------ agent jurnalı

def log_basla(nomre, cehd, agent, giris):
    with yazi() as con:
        return con.execute("INSERT INTO agent_log (nomre, cehd, agent, basladi, veziyyet, giris) VALUES (?, ?, ?, ?, 'işləyir', ?)",
                           (nomre, cehd, agent, saat().isoformat(timespec="seconds"),
                            json.dumps(giris, ensure_ascii=False))).lastrowid


def log_bitir(log_id, veziyyet, saniye, n, qisa=None, qerar=None, xeta=None):
    def js(x):
        return json.dumps(x, ensure_ascii=False)
    with yazi() as con:
        con.execute("UPDATE agent_log SET veziyyet = ?, saniye = ?, qisa = ?, qerar = ?, sebeb = ?, faktlar = ?, aletler = ?, cixis = ?, "
                    "model = ?, giris_token = ?, cixis_token = ?, xeta = ? WHERE id = ?",
                    (veziyyet, round(saniye, 1), qisa, qerar, (n.cixis or {}).get("sebeb"), js(n.faktlar), js(n.aletler), js(n.cixis),
                     n.model, n.giris_token, n.cixis_token, xeta, log_id))


def loglar(nomre, cehd=None):
    r = sirket.query("SELECT * FROM agent_log WHERE nomre = ? AND (? IS NULL OR cehd = ?) ORDER BY id", (nomre, cehd, cehd))
    for x in r:
        x["faktlar"] = json.loads(x["faktlar"] or "[]")
    return r


def analizler(nomre=None):
    """{nömrə: tapıntılar siyahısı}, hər müraciətin son bitmiş analizi."""
    return {r["nomre"]: json.loads(r["cixis"])["tapintilar"] for r in sirket.query(
        "SELECT nomre, cixis FROM agent_log WHERE agent = 'Analiz' AND veziyyet = 'bitdi' AND (? IS NULL OR nomre = ?) ORDER BY id", (nomre, nomre))}


# ------------------------------------------------------------------ müraciət

ETIK_IS_GUNU = 3  # ET-01


def is_gunu_sonra(t, gun):
    """t-dən gun iş günü sonra, eyni saatda. Şənbə, bazar və holidays cədvəlindəki günlər sayılmır."""
    bayramlar = {r["tarix"] for r in sirket.query("SELECT tarix FROM holidays")}
    while gun:
        t += timedelta(days=1)
        gun -= t.weekday() < 5 and t.date().isoformat() not in bayramlar
    return t


def son_tarix(indi, kateqoriya, saat, pul_telebi):
    """Pul tələbində ET-01 müddəti. Mətndə su, yol kimi sahə işi də varsa, onun SLA müddəti uzadılmır."""
    sla = indi + timedelta(hours=saat)
    if not pul_telebi:
        return sla
    etik = is_gunu_sonra(indi, ETIK_IS_GUNU)
    return min(sla, etik) if kateqoriya["sahe_isi"] else etik


def qeyde_al(novbe, kuce, kateqoriya, tecililik, planli_is_id, esas_id, pul_telebi=False):
    """Müraciəti, hadisələrini və lazım olsa vətəndaşı bir tranzaksiyada yazır."""
    indi = simdi()
    vaxt = indi.isoformat(timespec="minutes")
    sobe_id = kateqoriya["sobe_id"]
    son = son_tarix(indi, kateqoriya, sirket.sla_hours(sobe_id, tecililik), pul_telebi)
    saat = round((son - indi).total_seconds() / 3600)
    esas = _bir("SELECT assigned_employee_id FROM complaints WHERE id = ?", (esas_id,)) if esas_id else None
    # Birləşən müraciət əsas müraciətin icraçısına gedir ki, bir problemə iki nəfər göndərilməsin
    icraci_id = esas["assigned_employee_id"] if esas else (sirket.pick_employee(sobe_id, kuce["rayon_id"]) or {}).get("id")
    icraci = _bir("SELECT ad_soyad FROM employees WHERE id = ?", (icraci_id,))
    # Bir nömrədən bir neçə nəfər istifadə edə bilər, ona görə ad da uyğun gəlməlidir
    vetendas_id = next((v["id"] for v in sirket.find_citizen(phone=novbe["telefon"])
                        if _sade(v["ad_soyad"]) == _sade(novbe["ad_soyad"])), None)
    metn = novbe["metn"]
    if novbe["unvan_elave"]:
        metn += ("" if metn[-1] in ".!?" else ".") + f" Ünvan: {novbe['unvan_elave']}"

    hadiseler = [("Yeni", None, "Müraciət veb kanalı ilə qəbul edildi"),
                 ("Təsnif edildi", None, f"{kateqoriya['ad']} · {tecililik} təcililik")]
    if esas_id:
        hadiseler.append(("Birləşdirildi", None, f"Əsas müraciət: #{esas_id}"))
    if icraci:
        hadiseler.append(("Təyin edildi", icraci_id, f"İcraçı: {icraci['ad_soyad']}"))

    with yazi() as con:
        if vetendas_id is None:
            vetendas_id = con.execute(
                "INSERT INTO citizens (ad_soyad, telefon, ustun_kanal, hessas_qrup, qeydiyyat_tarixi) VALUES (?, ?, 'veb', 0, ?)",
                (novbe["ad_soyad"], novbe["telefon"], vaxt[:10])).lastrowid
        con.execute(
            "INSERT INTO complaints (id, tracking_no, created_at, citizen_id, channel, district_id, street_id, text, category, "
            "department_id, urgency, sla_hours, deadline, assigned_employee_id, status, reopened, duplicate_of, planned_work_id) "
            "VALUES (?, ?, ?, ?, 'veb', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Yeni', 0, ?, ?)",
            (novbe["id"], novbe["nomre"], vaxt, vetendas_id, kuce["rayon_id"], kuce["id"], metn, kateqoriya["kod"], sobe_id,
             tecililik, saat, son.isoformat(timespec="minutes"), icraci_id, esas_id, planli_is_id))
        con.executemany("INSERT INTO complaint_events (complaint_id, ts, status, employee_id, qeyd) VALUES (?, ?, ?, ?, ?)",
                        [(novbe["id"], vaxt, *h) for h in hadiseler])
        con.execute("UPDATE muraciet_novbesi SET analiz = 'gözləyir' WHERE id = ?", (novbe["id"],))


def muraciet_tap(nomre):
    """Müraciətin tam məlumatı. Vətəndaşın adı və telefonu daxil deyil."""
    return _bir("""SELECT c.id, c.tracking_no, c.created_at, c.text, c.status, c.urgency, c.category, c.deadline, c.duplicate_of,
                          k.ad AS kateqoriya, d.ad AS sobe, s.ad AS kuce, r.ad AS rayon, e.ad_soyad AS icraci,
                          a.tracking_no AS esas_nomre, p.nov AS planli_is, p.bitme AS planli_bitme
                   FROM complaints c JOIN departments d ON d.id = c.department_id JOIN categories k ON k.kod = c.category
                   JOIN streets s ON s.id = c.street_id JOIN districts r ON r.id = c.district_id
                   LEFT JOIN employees e ON e.id = c.assigned_employee_id LEFT JOIN complaints a ON a.id = c.duplicate_of
                   LEFT JOIN planned_works p ON p.id = c.planned_work_id WHERE c.tracking_no = ?""", (nomre,))


def hadiseler(muraciet_id):
    return sirket.query("SELECT ts, status, qeyd FROM complaint_events WHERE complaint_id = ? ORDER BY ts, id", (muraciet_id,))
