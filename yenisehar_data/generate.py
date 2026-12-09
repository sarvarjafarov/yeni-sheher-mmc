"""Yenişəhər Xidmətləri Mərkəzi — böyük uydurma şirkət bazasının generatoru.

Bütün məlumatlar uydurmadır. Eyni seed hər dəfə eyni bazanı yaradır:
    python yenisehar_data/generate.py
Nəticə: yenisehar_data/yenisehar.db (SQLite) və yenisehar_data/csv.zip
"""
import csv, io, math, os, random, sqlite3, zipfile
from datetime import date, datetime, timedelta

random.seed(2026)
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "yenisehar.db")

START = date(2024, 1, 1)
NOW = datetime(2026, 12, 10, 9, 0)          # bazanın "bu günü"
DAYS = (NOW.date() - START).days

def iso(dt):
    return dt.isoformat(timespec="minutes") if isinstance(dt, datetime) else dt.isoformat()

def pick(seq, w=None):
    return random.choices(seq, weights=w)[0] if w else random.choice(seq)

# =====================================================================
# 1. Rayonlar və küçələr
# =====================================================================
DISTRICTS = [
    # ad, əhali, infrastrukturun orta yaşı (il), təsvir
    ("Mərkəz", 142000, 35, "İnzibati və ticarət mərkəzi, sıx nəqliyyat"),
    ("Sahil", 98000, 22, "Dəniz kənarı yaşayış massivi, yayda turist axını"),
    ("Bağlar", 121000, 48, "Köhnə fərdi evlər və yeni binalar; köhnə su-kanalizasiya şəbəkəsi"),
    ("Dağüstü", 76000, 12, "Hündür ərazi, yeni tikili massivlər, küləkli"),
    ("Sənaye", 64000, 40, "Sənaye zonası və işçi qəsəbəsi, yük nəqliyyatı"),
    ("Köhnə Şəhər", 58000, 60, "Tarixi məhəllə, dar küçələr, köhnə istilik sistemi"),
    ("Universitet", 89000, 25, "Universitet şəhərciyi və tələbə yataqxanaları"),
    ("Gölkənarı", 71000, 18, "Göl ətrafında yaşıl zona, parklar"),
    ("Yeni Massiv", 133000, 6, "Son 10 ildə tikilmiş çoxmərtəbəli binalar"),
    ("Çəmənli", 47000, 30, "Şəhərətrafı, fərdi evlər, zəif ictimai nəqliyyat"),
    ("Aeroport", 39000, 15, "Hava limanı ətrafı, logistika mərkəzləri"),
    ("Yaşıl Vadi", 52000, 9, "Ekoloji yaşayış kompleksi, villalar"),
]
WORDS = ["Bahar", "Kitabxana", "Bulvar", "Səhər", "Ulduz", "Şəfəq", "Bulud", "İpək", "Xalça", "Sənətkar",
         "Dəniz", "Liman", "Qumsal", "Mayak", "Dalğa", "Mərcan", "Balıqçı", "Qağayı", "Yelkən", "Sahilyanı",
         "Çinar", "Nar", "Üzüm", "Bulaq", "Əncir", "Ərik", "Alma", "Heyva", "Tut", "Gilas",
         "Qaya", "Zirvə", "Günəşli", "Mənzərə", "Yüksəklik", "Yamac", "Dağ", "Qartal", "Bulaqbaşı", "Yayla",
         "Zavod", "Dəmiryol", "Fəhlə", "Anbar", "Dəmirçi", "Usta", "Dülgər", "Mexanik", "Tikinti", "Enerji",
         "Karvan", "Qala", "Hamam", "Bazar", "Dəyirman", "Darvaza", "Minarə", "Karvansara", "Məscid", "Bürc",
         "Elm", "Tələbə", "Müəllim", "Akademiya", "Kitab", "Bilik", "Dərs", "Kampus", "Laboratoriya", "Gənclik",
         "Göl", "Söyüd", "Qamış", "Durna", "Qu", "Sahilboyu", "Körfəz", "Ada", "Su", "Mavi",
         "Yeni", "Gələcək", "İnkişaf", "Birlik", "Dostluq", "Sülh", "Vətən", "Çiçək", "Göyərçin", "Bayraq",
         "Çəmən", "Tarla", "Biçənək", "Sünbül", "Xırman", "Kənd", "Çoban", "Bağban", "Arıçı", "Örüş",
         "Uçuş", "Pilot", "Səma", "Hava", "Terminal", "Yük", "Logistika", "Kargo", "Radar", "Pist",
         "Palıd", "Şam", "Lalə", "Qızılgül", "Bənövşə", "Nərgiz", "Yasəmən", "Meşə", "Cənnət", "Yaşıl"]
PROSPEKT = ["Mərkəz", "Sahil", "Bağlar", "Dağüstü", "Sənaye", "Tarix", "Universitet", "Gölkənarı", "Gənclər", "Çəmənli", "Aeroport", "Ekologiya"]
streets, sid = [], 1
for di, (dname, *_rest) in enumerate(DISTRICTS, start=1):
    words = WORDS[(di - 1) * 10:(di - 1) * 10 + 10]
    names = [f"{PROSPEKT[di - 1]} prospekti"] + [f"{w} küçəsi" for w in words] + [f"{w} döngəsi" for w in words[:7]]
    for n in names:
        streets.append((sid, n, di)); sid += 1
STREET = {s[0]: s for s in streets}
STREETS_BY_D = {}
for s in streets:
    STREETS_BY_D.setdefault(s[2], []).append(s)
SID = {s[1]: s[0] for s in streets}

def loc(name):
    return name.replace("küçəsi", "küçəsində").replace("prospekti", "prospektində").replace("döngəsi", "döngəsində")

# =====================================================================
# 2. Şöbələr və kateqoriyalar
# =====================================================================
DEPTS = [
    # ad, təsvir, sla_yüksək, sla_orta, sla_aşağı, işçi sayı, müraciət qəbul edirmi
    ("Su təchizatı və kanalizasiya", "Su xətləri, təzyiq, kanalizasiya şəbəkəsi və qəzalar", 4, 24, 72, 95, 1),
    ("İstilik və qaz təsərrüfatı", "Qazanxanalar, istilik şəbəkəsi, qaz xətləri", 3, 24, 72, 80, 1),
    ("Nəqliyyat və yol hərəkəti", "Avtobus marşrutları, dayanacaqlar, svetoforlar", 4, 48, 120, 60, 1),
    ("Təmizlik və tullantılar", "Zibilin daşınması, küçə təmizliyi, konteynerlər", 8, 24, 72, 120, 1),
    ("Yollar və səkilər", "Asfalt, çuxurlar, səkilər, piyada keçidləri", 6, 72, 168, 70, 1),
    ("Küçə işıqlandırması", "Küçə işıqları, işıqlandırma xətləri", 6, 48, 120, 35, 1),
    ("Yaşıllaşdırma və parklar", "Ağaclar, parklar, oyun meydançaları", 6, 72, 168, 45, 1),
    ("Çağrı mərkəzi", "Zənglərin və onlayn müraciətlərin qəbulu", None, None, None, 55, 0),
    ("Vətəndaş xidmətləri", "Arayışlar, sənədlər, digər müraciətlər", 24, 72, 168, 30, 1),
    ("Maliyyə və satınalma", "Büdcə, ödənişlər, podratçı müqavilələri", None, None, None, 22, 0),
    ("İnformasiya texnologiyaları", "Sistemlər, sayt, məlumat bazaları", None, None, None, 15, 0),
    ("İnsan resursları", "Kadrlar, işə qəbul, təlimlər", None, None, None, 10, 0),
]
CATS = [
    # kod, ad, şöbə, default təcililik, açar sözlər, sahə işi tələb edirmi, orta xərc AZN
    ("su_kesintisi", "Su kəsintisi", 1, "orta", "su yoxdur, su kəsilib, kran quru", 1, 180),
    ("su_tezyiqi", "Zəif su təzyiqi", 1, "aşağı", "təzyiq, su zəif gəlir, yuxarı mərtəbə", 1, 120),
    ("su_sizmasi", "Su xəttində sızma", 1, "orta", "boru partlayıb, su axır, sızma", 1, 450),
    ("kanalizasiya", "Kanalizasiya qəzası", 1, "yüksək", "kanalizasiya, daşıb, tıxanıb", 1, 380),
    ("quyu_qapagi", "Açıq quyu / qapaq yoxdur", 1, "yüksək", "quyu, qapaq, açıqdır", 1, 90),
    ("istilik_yoxdur", "İstilik verilmir", 2, "orta", "istilik yoxdur, radiator soyuqdur", 1, 260),
    ("istilik_zeif", "İstilik zəifdir", 2, "aşağı", "radiator zəif isinir", 1, 150),
    ("qaz_iyi", "Qaz iyi / sızma", 2, "yüksək", "qaz iyi, sızma", 1, 310),
    ("qaz_kesintisi", "Qaz kəsintisi", 2, "orta", "qaz yoxdur, qaz kəsilib", 1, 200),
    ("avtobus_gecikmesi", "Avtobus gecikir / gəlmir", 3, "aşağı", "avtobus gəlmir, gecikir, interval", 0, 0),
    ("avtobus_davranis", "Sürücü davranışı", 3, "aşağı", "sürücü, kobud, dayanmadı", 0, 0),
    ("svetofor", "Svetofor işləmir", 3, "yüksək", "svetofor, işıqfor yanmır", 1, 520),
    ("dayanacaq", "Qanunsuz parklanma", 3, "aşağı", "maşın səkidə, park", 0, 0),
    ("zibil_dasinmir", "Zibil daşınmır", 4, "orta", "zibil, konteyner dolub", 1, 60),
    ("konteyner_zedeli", "Konteyner zədəlidir / yoxdur", 4, "aşağı", "konteyner sınıb, konteyner yoxdur", 1, 140),
    ("kuce_temizliyi", "Küçə təmizlənmir", 4, "aşağı", "çirkli, süpürülmür", 1, 45),
    ("tikinti_tullantisi", "Tikinti tullantısı atılıb", 4, "orta", "tikinti tullantısı, moloz", 1, 220),
    ("yol_cuxuru", "Yolda çuxur", 5, "orta", "çuxur, asfalt dağılıb", 1, 340),
    ("seki", "Səki zədəlidir", 5, "aşağı", "səki, kafel qalxıb", 1, 260),
    ("piyada_kecidi", "Piyada keçidi problemi", 5, "orta", "zebra, piyada keçidi silinib", 1, 190),
    ("kuce_isigi", "Küçə işığı yanmır", 6, "orta", "işıq yanmır, fənər, qaranlıq", 1, 110),
    ("isiq_xetti", "Açıq elektrik naqili", 6, "yüksək", "naqil, kabel açıqdadır", 1, 240),
    ("agac_yixilib", "Ağac yıxılıb", 7, "yüksək", "ağac yıxılıb, budaq qırılıb", 1, 290),
    ("agac_kesimi", "Ağac kəsimi / budama", 7, "aşağı", "ağac kəsilməlidir, budama", 1, 170),
    ("park_avadanliq", "Park avadanlığı zədəlidir", 7, "aşağı", "yelləncək, skamya sınıb", 1, 210),
    ("suvarma", "Yaşıllıq suvarılmır", 7, "aşağı", "suvarılmır, ağaclar quruyur", 1, 80),
    ("arayis", "Arayış / sənəd", 9, "aşağı", "arayış, sənəd, ərizə", 0, 0),
    ("cavab_gecikir", "Əvvəlki müraciətə cavab gecikir", 9, "orta", "cavab yoxdur, gecikir", 0, 0),
    ("sesküy", "Səs-küy", 9, "aşağı", "səs-küy, gecə", 0, 0),
    ("heyvanlar", "Sahibsiz heyvanlar", 9, "orta", "küçə itləri, heyvan", 0, 0),
]
CAT = {c[0]: c for c in CATS}

URGENCY_RULES = [
    (1, "Qaz iyi və ya qaz sızması", "yüksək", "İnsan həyatı üçün təhlükə. Dərhal qəza briqadası göndərilir, SLA 3 saat."),
    (2, "Kanalizasiya mənzilə və ya zirzəmiyə dolur", "yüksək", "Sanitariya və əmlak üçün təhlükə."),
    (3, "Açıq quyu, qapaqsız lyuk", "yüksək", "Yıxılma və xəsarət riski, xüsusən uşaqlar üçün."),
    (4, "Svetofor kəsişmədə işləmir", "yüksək", "Yol hərəkəti təhlükəsizliyi."),
    (5, "Açıq və ya qırılmış elektrik naqili", "yüksək", "Elektrik zədəsi riski."),
    (6, "Ağac yıxılıb, yolu və ya naqili bağlayıb", "yüksək", "Həyat üçün təhlükə və hərəkətin dayanması."),
    (7, "İstilik yoxdur və evdə uşaq, yaşlı, xəstə və ya əlil var", "yüksək", "Qış mövsümündə həssas qruplar üçün risk."),
    (8, "İstilik yoxdur, xarici temperatur 5°C-dən aşağıdır", "orta", "Soyuq havada istilik problemi azı orta təcililikdədir."),
    (9, "Eyni küçədən son 48 saatda 2+ eyni növ açıq müraciət", "yüksək", "Kütləvi problem: təcililik bir pillə qaldırılır, müraciətlər birləşdirilir."),
    (10, "Ünvan planlı iş ərazisindədir", "aşağı", "Vətəndaşa planlı işin növü və bitmə vaxtı bildirilir, ayrıca briqada göndərilmir."),
    (11, "Eyni vətəndaşın eyni problemə görə 3-cü müraciəti", "orta", "Təkrar narazılıq: şöbə müdirinə eskalasiya edilir."),
    (12, "Müraciətdə təhqir və ya mənasız mətn var", "aşağı", "Moderasiyaya göndərilir, cavab şablonla verilir."),
]

# =====================================================================
# 3. Adlar
# =====================================================================
M_FIRST = ["Elvin", "Rauf", "Tural", "Kamran", "Orxan", "Fərid", "Rəşad", "Nicat", "Emil", "Vüsal", "Səbuhi", "Anar", "Ramil",
           "Elçin", "Murad", "Ruslan", "Cavid", "Fuad", "Zaur", "Samir", "Elnur", "Kənan", "Rüstəm", "Toğrul", "Nihad",
           "Ayxan", "Hikmət", "Vaqif", "İlqar", "Rasim", "Bəhruz", "Fərhad", "Ceyhun", "Ülvi", "Ağa", "Əli", "Hüseyn",
           "Mahir", "Namiq", "Şahin", "Teymur", "Vüqar", "Yusif", "Zakir", "Arif", "Babək", "Coşqun", "Eldar", "Fikrət", "Qabil"]
F_FIRST = ["Aytən", "Leyla", "Günel", "Nərmin", "Səbinə", "Aysel", "Lalə", "Könül", "Fidan", "Nigar", "Ülviyyə", "Səidə",
           "Aynur", "Jalə", "Xədicə", "Arzu", "Gülnar", "Kəmalə", "Mehriban", "Nəzrin", "Pərvin", "Rəna", "Sevinc", "Təranə",
           "Vüsalə", "Zəhra", "Aidə", "Bahar", "Dilarə", "Elmira", "Firuzə", "Gülşən", "Həcər", "İradə", "Lamiyə",
           "Mələk", "Nailə", "Röya", "Sona", "Şəbnəm", "Turan", "Ulduz", "Vəfa", "Yeganə", "Zemfira", "Afət", "Esmira", "Aygün", "Sara", "Nuray"]
SURN = ["Məmmədov", "Əliyev", "Həsənov", "Hüseynov", "Quliyev", "İsmayılov", "Kərimov", "Rzayev", "Səfərov", "Abbasov",
        "Nəsirov", "Babayev", "Cəfərov", "Orucov", "Vəliyev", "Mustafayev", "Əhmədov", "Süleymanov", "Musayev", "İbrahimov",
        "Qasımov", "Rəhimov", "Zeynalov", "Bayramov", "Məlikov", "Novruzov", "Əsgərov", "Hacıyev", "Şükürov", "Paşayev",
        "Allahverdiyev", "Bağırov", "Xəlilov", "Tağıyev", "Sadıqov", "Mirzəyev", "Nağıyev", "Salmanov", "Yusifov", "Qəhrəmanov"]

def person():
    g = pick(["k", "q"])
    first = pick(M_FIRST if g == "k" else F_FIRST)
    last = pick(SURN) + ("" if g == "k" else "a")
    return f"{first} {last}", g

def translit(s):
    return s.lower().translate(str.maketrans("əıöüşçğ", "eiouscg"))

def phone():
    return f"+994 {pick(['50','51','55','70','77','99'])} {random.randint(200,999)} {random.randint(10,99)} {random.randint(10,99)}"

# =====================================================================
# 4. Hava (gündəlik)
# =====================================================================
weather = []
WEATHER = {}
for i in range(DAYS + 1):
    d = START + timedelta(days=i)
    doy = d.timetuple().tm_yday
    mean = 15.5 + 11.5 * math.sin(2 * math.pi * (doy - 110) / 365)
    t = round(mean + random.gauss(0, 3.2), 1)
    if (d.year, d.month) == (2025, 1) and 12 <= d.day <= 22:   # 2025-ci ilin yanvar şaxtası
        t = round(t - 9, 1)
    if (d.year, d.month) == (2024, 7) and 15 <= d.day <= 28:   # 2024 iyul istisi
        t = round(t + 6, 1)
    rain_p = 0.32 if d.month in (10, 11, 12, 1, 2, 3) else 0.12
    rain = round(random.expovariate(1 / 7), 1) if random.random() < rain_p else 0.0
    if (d.year, d.month, d.day) in ((2025, 10, 14), (2026, 11, 3)):  # güclü leysanlar
        rain = 58.0
    wind = round(abs(random.gauss(7, 4)) + (6 if random.random() < 0.06 else 0), 1)
    wtype = "qar" if rain and t < 1 else ("yağış" if rain else ("küləkli" if wind > 15 else "aydın"))
    weather.append((iso(d), t, round(t - random.uniform(3, 7), 1), round(t + random.uniform(3, 7), 1), rain, wind, wtype))
    WEATHER[d] = (t, rain, wind)

HOLIDAYS = [(1, 1, "Yeni il"), (1, 2, "Yeni il"), (1, 20, "Ümumxalq Hüzn Günü"), (3, 8, "Qadınlar günü"),
            (3, 20, "Novruz bayramı"), (3, 21, "Novruz bayramı"), (3, 22, "Novruz bayramı"), (3, 23, "Novruz bayramı"),
            (3, 24, "Novruz bayramı"), (5, 9, "Faşizm üzərində qələbə günü"), (5, 28, "Müstəqillik günü"),
            (6, 15, "Milli Qurtuluş günü"), (6, 26, "Silahlı Qüvvələr günü"), (11, 8, "Zəfər günü"),
            (11, 9, "Dövlət Bayrağı günü"), (12, 31, "Həmrəylik günü")]
holidays = [(iso(date(y, m, dd)), n) for y in (2024, 2025, 2026) for m, dd, n in HOLIDAYS]
HOL = {date(y, m, dd) for y in (2024, 2025, 2026) for m, dd, _ in HOLIDAYS}

# =====================================================================
# 5. İşçilər
# =====================================================================
employees = []
EMP_BY_DEPT = {}
eid = 1
POS = {1: ["Sahə ustası", "Santexnik", "Qəza briqadası üzvü", "Mühəndis"],
       2: ["Qazanxana operatoru", "Qaz ustası", "Qəza briqadası üzvü", "Mühəndis"],
       3: ["Marşrut nəzarətçisi", "Dispetçer", "Elektrik ustası", "Mühəndis"],
       4: ["Briqada rəhbəri", "Təmizlik işçisi", "Sürücü", "Sahə nəzarətçisi"],
       5: ["Yol ustası", "Asfalt briqadası üzvü", "Mühəndis", "Sahə nəzarətçisi"],
       6: ["Elektrik ustası", "Sahə ustası", "Mühəndis"],
       7: ["Bağban", "Arborist", "Sahə ustası"],
       8: ["Operator", "Operator", "Operator", "Növbə rəhbəri"],
       9: ["Mütəxəssis", "Baş mütəxəssis", "Hüquqşünas"],
       10: ["Mühasib", "Satınalma mütəxəssisi", "İqtisadçı"],
       11: ["Proqramçı", "Sistem administratoru", "Data analitik"],
       12: ["HR mütəxəssisi", "Təlim koordinatoru"]}
for did, d in enumerate(DEPTS, start=1):
    n = d[5]
    head = None
    for i in range(n):
        name, g = person()
        if i == 0:
            pos, mgr = "Şöbə müdiri", None
        elif i <= max(2, n // 25):
            pos, mgr = "Şöbə müdirinin müavini", head
        else:
            pos, mgr = pick(POS[did]), head
        hired = START - timedelta(days=random.randint(0, 3650)) if random.random() < 0.8 else START + timedelta(days=random.randint(0, DAYS - 30))
        left = None
        if pos not in ("Şöbə müdiri",) and random.random() < 0.09:
            left = hired + timedelta(days=random.randint(200, 1400))
            if left >= NOW.date(): left = None
        # Hekayə: 2026-cı ilin 2-ci rübündə "Yollar və səkilər" şöbəsində ixtisar
        if did == 5 and pos not in ("Şöbə müdiri", "Şöbə müdirinin müavini") and random.random() < 0.28:
            left = date(2026, random.randint(4, 6), random.randint(1, 28))
        served = list(range(1, 13)) if i <= 2 else sorted(random.sample(range(1, 13), k=pick([1, 2, 2, 3, 4])))
        status = "işdən çıxıb" if left else ("məzuniyyətdə" if random.random() < 0.05 else "aktiv")
        band = {"Şöbə müdiri": "A", "Şöbə müdirinin müavini": "B"}.get(pos, pick(["C", "D", "D", "E"]))
        shift = "növbəli" if did in (1, 2, 8) and i > 2 and random.random() < 0.6 else "gündüz"
        row = (eid, name, g, random.randint(1964, 2002), iso(hired), iso(left) if left else None, did, pos, mgr,
               ",".join(map(str, served)), f"{translit(name.split()[0])}.{translit(name.split()[1])}{eid}@yenisehar.az",
               f"012 400 {did:02d} {eid:03d}", band, shift, 8 if pos.startswith("Şöbə") else 14, status)
        employees.append(row)
        EMP_BY_DEPT.setdefault(did, []).append(row)
        if i == 0: head = eid
        eid += 1
HEADS = {did: rows[0][0] for did, rows in EMP_BY_DEPT.items()}
OPERATORS = [e for e in EMP_BY_DEPT[8] if e[7] in ("Operator", "Növbə rəhbəri")]

def active_on(e, d):
    return date.fromisoformat(e[4]) <= d and (e[5] is None or date.fromisoformat(e[5]) > d)

def field_staff(did, district, d):
    pool = [e for e in EMP_BY_DEPT[did] if e[7] not in ("Şöbə müdiri", "Şöbə müdirinin müavini") and active_on(e, d)]
    local = [e for e in pool if str(district) in e[9].split(",")]
    return local or pool or EMP_BY_DEPT[did]

# =====================================================================
# 6. Vətəndaşlar
# =====================================================================
citizens = []
pop = [d[1] for d in DISTRICTS]
for cid in range(1, 25001):
    di = random.choices(range(1, 13), weights=pop)[0]
    s = pick(STREETS_BY_D[di])
    name, g = person()
    by = random.randint(1940, 2006)
    vulnerable = 1 if by < 1958 or random.random() < 0.04 else 0
    reg = START - timedelta(days=random.randint(0, 2000)) if random.random() < 0.6 else START + timedelta(days=random.randint(0, DAYS))
    citizens.append((cid, name, g, by, phone(), di, s[0], str(random.randint(1, 160)), str(random.randint(1, 120)) if random.random() < 0.7 else None,
                     pick(["veb", "telefon", "mobil tətbiq", "Telegram", "şəxsən"], [30, 35, 15, 12, 8]), vulnerable, iso(reg)))
CIT_BY_D = {}
for c in citizens:
    CIT_BY_D.setdefault(c[5], []).append(c)
FREQUENT = random.sample(citizens, 220)   # tez-tez şikayət edənlər

# =====================================================================
# 7. Podratçılar və müqavilələr
# =====================================================================
CONTRACTORS = [
    ("Etibar Servis MMC", [1, 2], 0.85, 0.95), ("Sürət Tikinti MMC", [5], 1.45, 1.35), ("Yaşıl Dünya MMC", [7], 0.95, 1.0),
    ("Təmiz Şəhər MMC", [4], 1.0, 0.9), ("İşıqlı Yol MMC", [6], 0.9, 1.05), ("Abad Yol MMC", [5], 1.0, 1.0),
    ("Mavi Axın MMC", [1], 1.1, 1.0), ("İstilik Plus MMC", [2], 1.05, 1.1), ("Svetofor Texnika MMC", [3], 1.0, 0.95),
    ("Ekoloji Həll MMC", [4, 7], 1.15, 1.05), ("Peşəkar Usta MMC", [1, 2, 5], 1.2, 1.15), ("Bərpa İnşaat MMC", [5], 0.9, 1.25),
    ("Şəhər Elektrik MMC", [6], 1.0, 0.95), ("Qaz Təhlükəsizlik MMC", [2], 0.8, 1.0), ("Kanal Servis MMC", [1], 1.3, 1.2),
    ("Park Dizayn MMC", [7], 1.0, 1.1), ("Asfalt Ustası MMC", [5], 1.05, 0.9), ("Konteyner Plus MMC", [4], 0.95, 1.0),
]
contractors = []
CONTR_BY_DEPT = {}
for i, (n, deps, slow, cost) in enumerate(CONTRACTORS, start=1):
    contractors.append((i, n, f"{random.randint(1000000000, 1999999999)}", ",".join(map(str, deps)), f"info@{translit(n.split()[0])}.az",
                        phone(), iso(START - timedelta(days=random.randint(300, 3000))), round(5 - slow * 1.3 - (cost - 1) * 2 + random.uniform(-.3, .3), 1)))
    for d in deps:
        CONTR_BY_DEPT.setdefault(d, []).append((i, slow, cost))
contracts = []
kid = 1
for c in contractors:
    for d in map(int, c[3].split(",")):
        for y in (2024, 2025, 2026):
            st = date(y, 1, 1) + timedelta(days=random.randint(0, 40))
            en = date(y, 12, 31)
            val = round(random.uniform(80000, 900000), -3)
            status = "aktiv" if y == 2026 else "bitib"
            if c[1] == "Sürət Tikinti MMC" and y == 2026:
                status = "dayandırılıb"; en = date(2026, 9, 30)
            contracts.append((kid, c[0], d, f"{DEPTS[d-1][0]}: {y}-ci il üzrə xidmət və təmir işləri", iso(st), iso(en), val, status)); kid += 1

# =====================================================================
# 8. İnfrastruktur aktivləri
# =====================================================================
ASSET_TYPES = [
    # növ, şöbə, küçə başına say, əlaqəli kateqoriyalar
    ("Su xətti seqmenti", 1, 3, ["su_kesintisi", "su_tezyiqi", "su_sizmasi"]),
    ("Kanalizasiya quyusu", 1, 4, ["kanalizasiya", "quyu_qapagi"]),
    ("İstilik xətti seqmenti", 2, 2, ["istilik_yoxdur", "istilik_zeif"]),
    ("Qaz paylayıcı", 2, 1, ["qaz_iyi", "qaz_kesintisi"]),
    ("Svetofor", 3, 1, ["svetofor"]),
    ("Avtobus dayanacağı", 3, 1, ["avtobus_gecikmesi"]),
    ("Zibil konteyneri", 4, 4, ["zibil_dasinmir", "konteyner_zedeli"]),
    ("Küçə işığı", 6, 8, ["kuce_isigi", "isiq_xetti"]),
    ("Ağac", 7, 6, ["agac_yixilib", "agac_kesimi"]),
    ("Oyun meydançası", 7, 1, ["park_avadanliq"]),
]
assets = []
ASSETS_BY = {}
aid = 1
for s in streets:
    age = DISTRICTS[s[2] - 1][2]
    for typ, dep, per, cats in ASSET_TYPES:
        k = per if typ not in ("Svetofor", "Oyun meydançası", "Qaz paylayıcı") else (1 if random.random() < 0.5 else 0)
        for _ in range(k):
            inst = max(1960, int(2026 - abs(random.gauss(age, age * 0.35))))
            cond = "pis" if 2026 - inst > 35 and random.random() < 0.6 else ("orta" if 2026 - inst > 15 else "yaxşı")
            code = f"{''.join(w[0] for w in typ.split()).upper()}-{s[0]:03d}-{aid:05d}"
            assets.append((aid, code, typ, dep, s[2], s[0], inst, cond, iso(START + timedelta(days=random.randint(0, DAYS)))))
            for c in cats:
                ASSETS_BY.setdefault((s[0], c), []).append((aid, cond))
            aid += 1

# =====================================================================
# 9. Planlı işlər
# =====================================================================
planned = []
pid = 1
PW_TYPES = [("Planlı su kəsintisi", 1, (6, 14), "Su xəttində təmir işləri", ["su_kesintisi", "su_tezyiqi"]),
            ("İstilik sisteminin təmiri", 2, (24, 72), "Qazanxanada və ya istilik xəttində təmir", ["istilik_yoxdur", "istilik_zeif"]),
            ("Planlı qaz kəsintisi", 2, (5, 10), "Qaz xəttinin yoxlanılması və birləşdirilməsi", ["qaz_kesintisi"]),
            ("Yol təmiri", 5, (72, 480), "Asfalt örtüyünün yenilənməsi", ["yol_cuxuru"]),
            ("Küçə işıqlarının dəyişdirilməsi", 6, (24, 120), "Köhnə lampaların LED ilə əvəzi", ["kuce_isigi"]),
            ("Marşrutun müvəqqəti dəyişməsi", 3, (48, 400), "Təmirlə əlaqədar marşrut dəyişikliyi", ["avtobus_gecikmesi"])]
PW_INDEX = []   # (start, end, set(street_ids), set(categories), pid)
for _ in range(430):
    typ, dep, (hmin, hmax), why, cats = pick(PW_TYPES, [30, 15, 10, 25, 12, 8])
    di = random.randint(1, 12)
    sts = random.sample(STREETS_BY_D[di], k=random.randint(1, 4))
    st = datetime.combine(START + timedelta(days=random.randint(0, DAYS - 1)), datetime.min.time()) + timedelta(hours=random.randint(7, 11))
    en = st + timedelta(hours=random.randint(hmin, hmax))
    planned.append((pid, typ, dep, di, ",".join(str(s[0]) for s in sts), iso(st), iso(en), f"{why}. Bitmə vaxtı: {en:%d.%m.%Y %H:%M}.", "elan edilib"))
    PW_INDEX.append((st, en, {s[0] for s in sts}, set(cats), pid)); pid += 1
# Demo üçün sabitlənmiş planlı işlər (10 dekabr 2026)
DEMO_PW = [
    ("Planlı su kəsintisi", 1, 2, ["Dəniz küçəsi", "Liman küçəsi", "Qumsal küçəsi"], datetime(2026, 12, 10, 9), datetime(2026, 12, 10, 23), "Magistral su xəttində təmir işləri. Su saat 23:00-da veriləcək.", ["su_kesintisi", "su_tezyiqi"]),
    ("İstilik sisteminin təmiri", 2, 3, ["Çinar küçəsi", "Nar küçəsi", "Üzüm küçəsi", "Bulaq küçəsi"], datetime(2026, 12, 9, 8), datetime(2026, 12, 11, 20), "Bağlar qazanxanasında təmir. Radiatorlar zəif isinə bilər.", ["istilik_yoxdur", "istilik_zeif"]),
    ("Yol təmiri", 5, 1, ["Mərkəz prospekti", "Bahar küçəsi"], datetime(2026, 12, 1, 7), datetime(2026, 12, 20, 19), "Asfalt örtüyünün yenilənməsi. Hərəkət bir zolaqdadır.", ["yol_cuxuru"]),
    ("Küçə işıqlarının dəyişdirilməsi", 6, 4, ["Qaya küçəsi", "Zirvə küçəsi"], datetime(2026, 12, 8, 10), datetime(2026, 12, 12, 17), "Lampalar LED ilə əvəz olunur, bəzi işıqlar müvəqqəti sönülüdür.", ["kuce_isigi"]),
]
for typ, dep, di, names, st, en, why, cats in DEMO_PW:
    ids = [SID[n] for n in names]
    planned.append((pid, typ, dep, di, ",".join(map(str, ids)), iso(st), iso(en), why, "elan edilib"))
    PW_INDEX.append((st, en, set(ids), set(cats), pid)); pid += 1

def planned_for(street_id, category, t):
    for st, en, sids, cats, p in PW_INDEX:
        if st <= t <= en and street_id in sids and category in cats:
            return p
    return None

# =====================================================================
# 10. Müraciət mətnləri
# =====================================================================
T = {
    "su_kesintisi": ["{loc} {bina} nömrəli binada {gun} gündür su yoxdur.", "Səhərdən {loc} su kəsilib, heç bir xəbərdarlıq edilməyib.",
                     "{street}, {bina}: mətbəxdə də, hamamda da su yoxdur.", "Bütün məhəllədə su kəsilib, {loc} insanlar su daşıyır."],
    "su_tezyiqi": ["{loc} suyun təzyiqi çox zəifdir, yuxarı mərtəbələrə çatmır.", "{street}, {bina}: axşamlar su damcı-damcı gəlir."],
    "su_sizmasi": ["{loc} yerin altından su çıxır, boru partlayıb.", "{loc} {bina} nömrəli binanın qarşısında su gölməçəsi yaranıb, bir neçə gündür axır."],
    "kanalizasiya": ["{loc} {bina} nömrəli binanın qarşısında kanalizasiya daşıb.", "Zirzəmini kanalizasiya suyu basıb. Ünvan: {street}, {bina}.",
                     "{loc} kanalizasiya tıxanıb, pis iy bütün həyətə yayılıb."],
    "quyu_qapagi": ["{loc} quyunun qapağı yoxdur, uşaqlar üçün çox təhlükəlidir.", "{street}, {bina} qarşısında açıq lyuk var, axşam görünmür."],
    "istilik_yoxdur": ["{loc} {bina} nömrəli binada radiatorlar ümumiyyətlə isinmir.", "{gun} gündür istilik verilmir, evdə uşaq var. {street}, {bina}.",
                       "Yaşlı anam evdə tək qalır, istilik yoxdur. Ünvan: {street}, {bina}.", "Binamızda istilik yoxdur, mənzildə 12 dərəcədir."],
    "istilik_zeif": ["{loc} radiatorlar zəif isinir, yalnız yuxarı hissəsi istidir.", "{street}, {bina}: istilik var, amma çox zəifdir."],
    "qaz_iyi": ["{loc} {bina} nömrəli binanın girişində güclü qaz iyi var!", "Həyətdə qaz borusundan fışıltı səsi gəlir. {street}, {bina}."],
    "qaz_kesintisi": ["{loc} səhərdən qaz yoxdur, yemək bişirə bilmirik.", "{street}, {bina}: qaz təzyiqi çox zəifdir, kombi sönür."],
    "avtobus_gecikmesi": ["{loc} dayanacaqda avtobus 40 dəqiqədən çox gəlmir.", "{marsrut} nömrəli avtobus axşamlar qrafik üzrə işləmir.",
                          "Səhər saatlarında {marsrut} nömrəli avtobusa minmək mümkün olmur, hamısı doludur."],
    "avtobus_davranis": ["{marsrut} nömrəli avtobusun sürücüsü {loc} dayanacaqda dayanmadı.", "{marsrut} nömrəli avtobusun sürücüsü sərnişinlərlə kobud davranır."],
    "svetofor": ["{loc} kəsişmədə svetofor işləmir, maşınlar az qala toqquşur.", "{loc} piyada svetoforu yanmır, uşaqlar məktəbə gedir."],
    "dayanacaq": ["{loc} maşınlar səkiyə park edir, piyadalar keçə bilmir.", "{street}, {bina} qarşısında yük maşınları həmişə dayanır."],
    "zibil_dasinmir": ["{loc} zibil konteynerləri {gun} gündür boşaldılmayıb.", "{street}, {bina} yanındakı konteyner dolub-daşır, iy yayılıb.",
                       "Zibil maşını bu həftə {street} tərəfə heç gəlməyib."],
    "konteyner_zedeli": ["{loc} zibil konteyneri sınıb, zibil yerə tökülür.", "{street}, {bina} yaxınlığında heç konteyner yoxdur."],
    "kuce_temizliyi": ["{loc} küçə süpürülmür, hər yer yarpaq və tozdur.", "{loc} səkilərdə zibil yığılıb qalıb."],
    "tikinti_tullantisi": ["{loc} kimsə tikinti tullantısı atıb, yolun yarısını tutub.", "{street}, {bina} yanında moloz tökülüb."],
    "yol_cuxuru": ["{loc} yolda böyük çuxur var, maşınlar zədələnir.", "{loc} asfalt dağılıb, yağışdan sonra keçmək olmur.", "{street}, {bina} qarşısında yol çökür."],
    "seki": ["{loc} səkinin kafelləri qalxıb, yaşlılar yıxılır.", "{loc} səki yoxdur, piyadalar yolun ortası ilə gedir."],
    "piyada_kecidi": ["{loc} piyada keçidinin xətləri silinib, sürücülər görmür.", "{loc} məktəbin qarşısında piyada keçidi yoxdur."],
    "kuce_isigi": ["{loc} axşamlar küçə işıqları yanmır, çox qaranlıqdır.", "{street}, {bina} qarşısındakı fənər sınıb.", "{loc} işıqlar gündüz yanır, gecə sönür."],
    "isiq_xetti": ["{loc} işıq dirəyindən naqil sallanır, yerə qədər çatır!", "{street}, {bina}: elektrik kabeli açıqda qalıb."],
    "agac_yixilib": ["{loc} külək ağacı yıxıb, yolu bağlayıb.", "{loc} böyük budaq qırılıb maşının üstünə düşüb.", "Ağac yıxılıb elektrik xəttinin üstünə düşüb. {street}, {bina}."],
    "agac_kesimi": ["{loc} quru ağac binanın üstünə əyilib, kəsilməsi lazımdır.", "{street}, {bina}: ağacın budaqları pəncərələrə dəyir."],
    "park_avadanliq": ["{loc} oyun meydançasında yelləncək sınıb.", "{loc} parkda skamyalar dağılıb, oturmaq mümkün deyil."],
    "suvarma": ["{loc} yeni əkilmiş ağaclar suvarılmır, quruyur.", "{loc} çəmənlik saralıb, heç suvarılmır."],
    "arayis": ["Yaşayış yeri barədə arayış almaq üçün hara müraciət etməliyəm?", "Ünvan dəyişikliyi üçün hansı sənədlər lazımdır?"],
    "cavab_gecikir": ["İki həftə əvvəl verdiyim müraciətə hələ cavab yoxdur.", "Bu, eyni məsələ ilə bağlı üçüncü müraciətimdir, heç kim cavab vermir."],
    "sesküy": ["{loc} gecələr səs-küy olur, kafe gec saatlara qədər işləyir.", "{street}, {bina}: gecə tikinti işləri aparılır, yatmaq olmur."],
    "heyvanlar": ["{loc} küçə itləri çoxalıb, uşaqlar qorxur.", "{loc} sahibsiz itlər səhər saatlarında insanlara hücum edir."],
}
OPEN = ["", "", "", "Salam. ", "Salam, ", "Hörmətli Mərkəz! ", "Xahiş edirəm kömək edin. ", "Təcili! "]
CLOSE = ["", "", "", " Xahiş edirəm tədbir görün.", " Artıq ikinci dəfədir müraciət edirəm.", " Nə vaxt həll olunacaq?",
         " Təşəkkür edirəm.", " Şəkil əlavə edirəm.", " Bu, çox ciddi problemdir!"]
RES = {k: v for k, v in {
    "su_kesintisi": "Xəttdəki nasazlıq aradan qaldırıldı, su verildi.", "su_tezyiqi": "Nasos stansiyası tənzimləndi, təzyiq bərpa olundu.",
    "su_sizmasi": "Zədələnmiş boru hissəsi dəyişdirildi.", "kanalizasiya": "Xətt təmizləndi, ərazi dezinfeksiya edildi.",
    "quyu_qapagi": "Yeni qapaq quraşdırıldı.", "istilik_yoxdur": "İstilik xəttindəki hava tıxacı açıldı, radiatorlar isinir.",
    "istilik_zeif": "Sistem tənzimləndi, temperatur normaya düşdü.", "qaz_iyi": "Qəza xidməti sızmanı aradan qaldırdı.",
    "qaz_kesintisi": "Qaz təchizatı bərpa olundu.", "avtobus_gecikmesi": "Daşıyıcıya xəbərdarlıq edildi, interval qısaldıldı.",
    "avtobus_davranis": "Sürücü ilə izahat işi aparıldı.", "svetofor": "İdarəetmə bloku dəyişdirildi.",
    "dayanacaq": "Yol polisinə məlumat verildi.", "zibil_dasinmir": "Konteynerlər boşaldıldı, qrafik yeniləndi.",
    "konteyner_zedeli": "Yeni konteyner quraşdırıldı.", "kuce_temizliyi": "Ərazi təmizləndi.", "tikinti_tullantisi": "Tullantı daşındı, cərimə protokolu tərtib edildi.",
    "yol_cuxuru": "Çuxur asfaltla dolduruldu.", "seki": "Səki təmir edildi.", "piyada_kecidi": "Nişanlanma yeniləndi.",
    "kuce_isigi": "Lampalar dəyişdirildi.", "isiq_xetti": "Naqil izolyasiya edildi və bərkidildi.", "agac_yixilib": "Ağac kəsildi və daşındı.",
    "agac_kesimi": "Budama aparıldı.", "park_avadanliq": "Avadanlıq təmir edildi.", "suvarma": "Suvarma qrafikinə daxil edildi.",
    "arayis": "Vətəndaşa izahat verildi.", "cavab_gecikir": "Müraciət yenidən baxıldı, cavab göndərildi.",
    "sesküy": "Aidiyyəti quruma yönləndirildi.", "heyvanlar": "Aidiyyəti xidmətə məlumat verildi."}.items()}
SURVEY = {5: ["Çox sağ olun, tez həll olundu.", "Əla xidmət!", "Operatora təşəkkür edirəm."],
          4: ["Problem həll olundu, amma bir az gecikdi.", "Yaxşıdır."],
          3: ["Həll olundu, amma iki dəfə zəng etməli oldum.", "Orta."],
          2: ["Çox gec gəldilər.", "Problem tam həll olunmayıb."],
          1: ["Heç kim gəlmədi, amma müraciət bağlanıb!", "Tamamilə narazıyam.", "Problem yenə təkrarlanır."]}
ROUTES = [str(n) for n in (1, 2, 3, 5, 7, 8, 11, 12, 14, 17, 18, 21, 23, 25, 28, 31, 33, 35, 40, 44, 47, 52, 55, 61, 63, 70, 77, 81, 88, 95)]

# kateqoriya çəkiləri
BASE = {"su_kesintisi": 9, "su_tezyiqi": 5, "su_sizmasi": 4, "kanalizasiya": 5, "quyu_qapagi": 2, "istilik_yoxdur": 3, "istilik_zeif": 2,
        "qaz_iyi": 1.5, "qaz_kesintisi": 1.5, "avtobus_gecikmesi": 8, "avtobus_davranis": 2, "svetofor": 2, "dayanacaq": 4,
        "zibil_dasinmir": 10, "konteyner_zedeli": 3, "kuce_temizliyi": 5, "tikinti_tullantisi": 2, "yol_cuxuru": 8, "seki": 4,
        "piyada_kecidi": 2, "kuce_isigi": 6, "isiq_xetti": 1, "agac_yixilib": 1.5, "agac_kesimi": 2.5, "park_avadanliq": 2,
        "suvarma": 1.5, "arayis": 3, "cavab_gecikir": 2, "sesküy": 2, "heyvanlar": 2}
D_BOOST = {3: {"kanalizasiya": 2.2, "su_sizmasi": 2.0, "istilik_yoxdur": 1.4}, 6: {"istilik_yoxdur": 2.2, "istilik_zeif": 1.8, "su_sizmasi": 1.6, "seki": 1.5},
           5: {"avtobus_gecikmesi": 1.8, "yol_cuxuru": 1.8, "tikinti_tullantisi": 2.0}, 2: {"zibil_dasinmir": 1.6}, 4: {"kuce_isigi": 1.8, "agac_yixilib": 1.6},
           9: {"avtobus_gecikmesi": 1.6, "dayanacaq": 1.8, "zibil_dasinmir": 1.3}, 10: {"avtobus_gecikmesi": 2.2, "kuce_isigi": 1.5, "heyvanlar": 2.0},
           7: {"sesküy": 2.5, "avtobus_davranis": 1.6}, 8: {"park_avadanliq": 2.0, "suvarma": 2.0, "agac_kesimi": 1.5}, 12: {"suvarma": 1.5, "park_avadanliq": 1.3}}

def cat_weights(d, di):
    t, rain, wind = WEATHER[d]
    w = dict(BASE)
    heat = d.month in (11, 12, 1, 2, 3)
    if heat:
        cold = max(0, 8 - t)
        w["istilik_yoxdur"] = 3 + cold * 2.2; w["istilik_zeif"] = 2 + cold * 1.2; w["qaz_kesintisi"] += cold * 0.4
    else:
        w["istilik_yoxdur"] = 0.2; w["istilik_zeif"] = 0.1
    if t > 28:
        w["su_kesintisi"] += (t - 28) * 3; w["su_tezyiqi"] += (t - 28) * 2.5; w["suvarma"] += (t - 28) * 1.2
    if rain > 8:
        w["kanalizasiya"] += rain * 0.5; w["yol_cuxuru"] += rain * 0.35; w["quyu_qapagi"] += rain * 0.1
    if wind > 15:
        w["agac_yixilib"] += (wind - 15) * 2.5; w["isiq_xetti"] += (wind - 15) * 1.0; w["kuce_isigi"] += (wind - 15)
    if d.month in (10, 11):
        w["kuce_temizliyi"] += 5
    if di == 2 and d.month in (6, 7, 8):
        w["zibil_dasinmir"] += 10
    for k, f in D_BOOST.get(di, {}).items():
        w[k] *= f
    return w

def day_volume(d):
    base = 34 + 0.006 * (d - START).days              # şəhər böyüdükcə müraciət artır
    base *= {0: 1.25, 1: 1.1, 2: 1.0, 3: 1.0, 4: 0.95, 5: 0.75, 6: 0.65}[d.weekday()]
    if d in HOL: base *= 0.55
    t, rain, wind = WEATHER[d]
    if rain > 20: base *= 1.35
    if wind > 18: base *= 1.2
    if d.month in (12, 1) and t < 3: base *= 1.3
    return max(5, int(random.gauss(base, base * 0.15)))

URG_ORDER = {"aşağı": 0, "orta": 1, "yüksək": 2}

def urgency(code, text, t_out, vulnerable):
    u = CAT[code][3]
    if code == "istilik_yoxdur":
        if t_out < 5: u = "orta"
        if vulnerable or any(x in text for x in ("uşaq", "yaşlı", "xəstə", "anam")): u = "yüksək"
    if code == "agac_yixilib" and "naqil" not in text and "yolu" not in text and "elektrik" not in text: u = "orta"
    if code == "qaz_kesintisi" and t_out < 3: u = "yüksək"
    return u

# =====================================================================
# 11. Müraciətlər, hadisələr, iş sifarişləri, zənglər
# =====================================================================
complaints, events, work_orders, calls, maint = [], [], [], [], []
cmp_id = ev_id = wo_id = call_id = m_id = 1
OPEN_KEY = {}   # (street, cat) -> list of (created, id) open within last days for dedupe chain
SURVEY_COMMENTS = []

# Rayonun şikayət intensivliyi: əhali × infrastrukturun yaşı
D_RATE = [d[1] * (0.6 + d[2] / 40) for d in DISTRICTS]

def staff_factor(did, d):
    if did == 5 and d >= date(2026, 6, 1): return 1.6        # ixtisardan sonra yollar şöbəsi gecikir
    if did == 4 and d >= date(2025, 3, 1) and d < date(2025, 9, 1): return 0.8   # yeni texnika alınıb
    return 1.0

for i in range(DAYS + 1):
    d = START + timedelta(days=i)
    t_out, rain, wind = WEATHER[d]
    for _ in range(day_volume(d)):
        di = random.choices(range(1, 13), weights=D_RATE)[0]
        w = cat_weights(d, di)
        code = random.choices(list(w), weights=list(w.values()))[0]
        dep = CAT[code][2]
        # hot-spot: köhnə infrastruktur olan küçələr daha çox şikayət alır
        st_pool = STREETS_BY_D[di]
        st = random.choices(st_pool, weights=[1 + sum(1 for a in ASSETS_BY.get((s[0], code), []) if a[1] == "pis") * 1.5 for s in st_pool])[0]
        cit = pick(FREQUENT) if random.random() < 0.08 else pick(CIT_BY_D.get(di) or citizens)
        if cit[5] != di:
            st = STREET[cit[6]]; di = cit[5]
        hour = random.choices(range(24), weights=[1, .5, .3, .3, .3, .6, 2, 5, 9, 11, 11, 10, 9, 9, 9, 8, 8, 8, 7, 6, 5, 4, 3, 2])[0]
        created = datetime.combine(d, datetime.min.time()) + timedelta(hours=hour, minutes=random.randint(0, 59))
        if created >= NOW: continue
        text = pick(OPEN) + pick(T[code]).format(loc=loc(st[1]), street=st[1], bina=cit[7], gun=random.randint(2, 6), marsrut=pick(ROUTES)) + pick(CLOSE)
        text = text[0].upper() + text[1:]
        channel = cit[9] if random.random() < 0.7 else pick(["veb", "telefon", "mobil tətbiq", "Telegram", "şəxsən"])
        urg = urgency(code, text, t_out, cit[10])
        pw = planned_for(st[0], code, created)
        dup_of = None
        key = (st[0], code)
        recent = [x for x in OPEN_KEY.get(key, []) if (created - x[0]).total_seconds() < 48 * 3600]
        if recent:
            dup_of = recent[0][1]
            if len(recent) >= 2 and URG_ORDER[urg] < 2:
                urg = ["aşağı", "orta", "yüksək"][URG_ORDER[urg] + 1]
        if pw: urg = "aşağı"
        sla = DEPTS[dep - 1][{"yüksək": 2, "orta": 3, "aşağı": 4}[urg]]
        deadline = created + timedelta(hours=sla)
        staff = field_staff(dep, di, d)
        emp = min(random.sample(staff, k=min(3, len(staff))), key=lambda e: random.random())
        asset = None
        cand = ASSETS_BY.get(key)
        if cand and CAT[code][5]:
            asset = pick(cand, [3 if a[1] == "pis" else (1.5 if a[1] == "orta" else 1) for a in cand])[0]
        # həll müddəti
        f = random.lognormvariate(-0.35, 0.6) * staff_factor(dep, d) * (1.25 if DISTRICTS[di - 1][2] > 40 else 1.0)
        if d.month in (12, 1) and dep == 2: f *= 1.2
        contractor = None
        if CAT[code][5] and random.random() < 0.45 and dep in CONTR_BY_DEPT:
            cpool = CONTR_BY_DEPT[dep]
            if dep == 5 and d >= date(2026, 10, 1):
                cpool = [c for c in cpool if c[0] != 2] or cpool       # Sürət Tikinti dayandırılıb
            contractor = pick(cpool)
            f *= contractor[1]
        if pw or dup_of: f *= 0.6
        res_h = max(0.3, sla * f)
        age_h = (NOW - created).total_seconds() / 3600
        closed = created + timedelta(hours=res_h) if res_h < age_h else None
        reopened = 0
        if closed and random.random() < (0.07 if f > 1.3 else 0.025):
            reopened = 1
            res_h *= 1.6
            closed = created + timedelta(hours=res_h) if res_h < age_h else None
        status = "Bağlandı" if closed else ("Yeni" if age_h < 0.5 else ("Gözləmədə" if random.random() < 0.12 else "İcrada"))
        sat = comment = None
        if closed and random.random() < 0.62:
            late = res_h > sla
            mu = 4.4 - (1.7 if late else 0) - (0.8 if reopened else 0) - (0.3 if dep == 5 and d >= date(2026, 6, 1) else 0)
            sat = max(1, min(5, round(random.gauss(mu, 0.75))))
            if random.random() < 0.35: comment = pick(SURVEY[sat])
        tracking = f"YXM-{created:%y%m}-{cmp_id:06d}"
        complaints.append((cmp_id, tracking, iso(created), cit[0], channel, di, st[0], asset, text, code, dep, urg, sla, iso(deadline),
                           emp[0], status, iso(closed) if closed else None, RES[code] if closed else None, reopened, dup_of, pw, sat, comment))
        OPEN_KEY.setdefault(key, []).append((created, cmp_id))
        if len(OPEN_KEY[key]) > 6: OPEN_KEY[key] = OPEN_KEY[key][-6:]
        # hadisələr (status tarixçəsi)
        op = pick(OPERATORS)
        tl = [(created, "Yeni", op[0], f"Müraciət {channel} kanalı ilə qəbul edildi"),
              (created + timedelta(minutes=random.randint(2, 40)), "Təsnif edildi", op[0], f"{CAT[code][1]} · {urg} təcililik"),
              (created + timedelta(minutes=random.randint(41, 180)), "Təyin edildi", HEADS[dep], f"İcraçı: {emp[1]}")]
        if pw: tl.append((tl[-1][0] + timedelta(minutes=5), "Məlumat verildi", op[0], f"Ünvan planlı iş ərazisindədir (#{pw})"))
        if dup_of: tl.append((tl[-1][0] + timedelta(minutes=5), "Birləşdirildi", op[0], f"Əsas müraciət: #{dup_of}"))
        if closed or age_h > 3:
            tl.append((min(created + timedelta(hours=res_h * 0.3), NOW - timedelta(minutes=5)), "İcrada", emp[0], "Briqada ünvana yola düşdü" if CAT[code][5] else "Araşdırılır"))
        if reopened:
            tl.append((created + timedelta(hours=res_h * 0.55), "Bağlandı", emp[0], "İlkin həll"))
            tl.append((created + timedelta(hours=res_h * 0.62), "Yenidən açıldı", op[0], "Vətəndaş problemin davam etdiyini bildirdi"))
        if status == "Gözləmədə":
            tl.append((min(created + timedelta(hours=res_h * 0.5), NOW - timedelta(minutes=1)), "Gözləmədə", emp[0], pick(["Material gözlənilir", "Podratçı gözlənilir", "Digər qurumdan icazə gözlənilir"])))
        if closed:
            tl.append((closed, "Bağlandı", emp[0], RES[code]))
        for ts, stt, who, note in sorted(tl, key=lambda x: x[0]):
            if ts <= NOW:
                events.append((ev_id, cmp_id, iso(ts), stt, who, note)); ev_id += 1
        # iş sifarişi
        if CAT[code][5] and not pw and not dup_of:
            base_cost = CAT[code][6]
            cost_f = contractor[2] if contractor else 0.8
            cost = round(base_cost * cost_f * random.lognormvariate(0, 0.35), 2)
            wo_start = created + timedelta(hours=res_h * 0.3)
            wo_end = closed
            work_orders.append((wo_id, f"İS-{created:%y}-{wo_id:06d}", cmp_id, dep, contractor[0] if contractor else None, emp[0], asset,
                                iso(min(wo_start, NOW)), iso(wo_end) if wo_end else None, cost if wo_end else None,
                                "tamamlandı" if wo_end else "icrada")); wo_id += 1
            if asset and wo_end:
                maint.append((m_id, asset, iso(wo_end.date()), "qəza təmiri", cost, contractor[0] if contractor else None, wo_id - 1)); m_id += 1
        # zəng
        if channel == "telefon":
            wait = int(random.gauss(55, 30) * (1.9 if d.weekday() == 0 and 8 <= hour <= 11 else 1) * (1.6 if d.month in (12, 1) and t_out < 3 else 1))
            calls.append((call_id, iso(created - timedelta(minutes=random.randint(1, 8))), cit[0], max(3, wait), random.randint(90, 520),
                          op[0], "müraciət yaradıldı", cmp_id)); call_id += 1
        cmp_id += 1
    # müraciətsiz zənglər (məlumat almaq, status soruşmaq)
    for _ in range(int(day_volume(d) * 0.6)):
        hour = random.choices(range(8, 21), weights=[6, 9, 10, 10, 9, 8, 8, 8, 7, 6, 5, 4, 3])[0]
        ts = datetime.combine(d, datetime.min.time()) + timedelta(hours=hour, minutes=random.randint(0, 59))
        if ts >= NOW: continue
        wait = int(random.gauss(55, 30) * (1.9 if d.weekday() == 0 and hour <= 11 else 1))
        res = pick(["məlumat verildi", "status bildirildi", "yönləndirildi", "zəng kəsildi"], [45, 30, 15, 10])
        calls.append((call_id, iso(ts), pick(citizens)[0] if random.random() < 0.8 else None, max(3, wait),
                      random.randint(15, 60) if res == "zəng kəsildi" else random.randint(60, 400), pick(OPERATORS)[0], res, None)); call_id += 1

# Demo: Çinar küçəsindən son 2 gündə 3 açıq kanalizasiya müraciəti
chinar = SID["Çinar küçəsi"]
for h, txt in [(20, "Çinar küçəsində 14 nömrəli binanın qarşısında kanalizasiya daşıb."),
               (14, "Salam, Çinar küçəsində kanalizasiya yenə daşıb, həyətdə gəzmək olmur."),
               (6, "Zirzəmini kanalizasiya suyu basıb. Ünvan: Çinar küçəsi, 18.")]:
    created = NOW - timedelta(hours=h)
    cit = pick([c for c in citizens if c[5] == 3])
    emp = field_staff(1, 3, NOW.date())[0]
    complaints.append((cmp_id, f"YXM-{created:%y%m}-{cmp_id:06d}", iso(created), cit[0], "veb", 3, chinar, None, txt, "kanalizasiya", 1,
                       "yüksək", 4, iso(created + timedelta(hours=4)), emp[0], "İcrada" if h > 6 else "Yeni", None, None, 0,
                       None if h == 20 else cmp_id - (1 if h == 14 else 2), None, None, None))
    events.append((ev_id, cmp_id, iso(created), "Yeni", OPERATORS[0][0], "Müraciət veb kanalı ilə qəbul edildi")); ev_id += 1
    cmp_id += 1

# Profilaktik texniki xidmət
for a in assets:
    for _ in range(random.randint(0, 3)):
        dd = START + timedelta(days=random.randint(0, DAYS))
        maint.append((m_id, a[0], iso(dd), pick(["profilaktik baxış", "planlı təmir", "yoxlama"]), round(random.uniform(20, 300), 2), None, None)); m_id += 1

# =====================================================================
# 12. Nəqliyyat, tullantılar, büdcə, KPI
# =====================================================================
routes = []
for i, r in enumerate(ROUTES, start=1):
    ds = sorted(random.sample(range(1, 13), k=random.randint(2, 4)))
    routes.append((i, r, f"{DISTRICTS[ds[0]-1][0]} – {DISTRICTS[ds[-1]-1][0]}", ",".join(map(str, ds)), random.randint(8, 25), random.randint(6, 20), pick(CONTRACTORS[8:9])[0] if random.random() < 0.3 else "Yenişəhər Avtobus Parkı"))
route_daily = []
for i in range(DAYS + 1):
    d = START + timedelta(days=i)
    t, rain, wind = WEATHER[d]
    for r in routes:
        planned_trips = r[4] * (10 if d.weekday() < 5 else 7)
        weak = 10 in map(int, r[3].split(",")) or 5 in map(int, r[3].split(","))
        perf = random.uniform(0.86, 0.99) - (0.07 if weak else 0) - (0.04 if rain > 15 else 0)
        actual = int(planned_trips * perf)
        delay = round(max(0, random.gauss(4 + (4 if weak else 0) + (3 if rain > 15 else 0), 2)), 1)
        pax = int(planned_trips * random.uniform(35, 70) * (0.6 if d.weekday() >= 5 else 1) * (0.5 if d in HOL else 1))
        route_daily.append((iso(d), r[0], planned_trips, actual, delay, pax))
waste_daily = []
for i in range(DAYS + 1):
    d = START + timedelta(days=i)
    for di, dd in enumerate(DISTRICTS, start=1):
        planned_p = int(dd[1] / 900)
        rate = random.uniform(0.88, 1.0) - (0.08 if di == 2 and d.month in (6, 7, 8) else 0) + (0.05 if date(2025, 3, 1) <= d < date(2025, 9, 1) else 0)
        waste_daily.append((iso(d), di, planned_p, min(planned_p, int(planned_p * rate)), round(dd[1] * random.uniform(0.0009, 0.0012) * (1.25 if di == 2 and d.month in (6, 7, 8) else 1), 1)))
budgets = []
wo_cost = {}
for wo in work_orders:
    if wo[9]:
        k = (wo[3], wo[7][:7]); wo_cost[k] = wo_cost.get(k, 0) + wo[9]
for did, d in enumerate(DEPTS, start=1):
    base = d[5] * 1150 + (40000 if d[6] else 8000)
    m = date(START.year, START.month, 1)
    while m <= NOW.date():
        ym = m.strftime("%Y-%m")
        plan = round(base * (1.0 + 0.06 * (m.year - 2024)), -2)
        actual = round(plan * random.uniform(0.88, 1.05) + wo_cost.get((did, ym), 0) * 0.1, 2)
        if did == 5 and m >= date(2026, 6, 1): actual = round(actual * 1.12, 2)
        budgets.append((did, ym, plan, actual if m < date(NOW.year, NOW.month, 1) else None))
        m = date(m.year + (m.month // 12), m.month % 12 + 1, 1)
kpi = []
for did, d in enumerate(DEPTS, start=1):
    if not d[6]: continue
    for y in (2024, 2025, 2026):
        for q in (1, 2, 3, 4):
            kpi.append((did, f"{y}-Q{q}", {1: 18, 2: 20, 3: 48, 4: 20, 5: 72, 6: 40, 7: 72, 9: 60}[did], 90 if y < 2026 else 92, 4.0 if y == 2024 else 4.2))

TEMPLATES = [
    (1, "qəbul", "Hörmətli {ad}! Müraciətiniz qəbul olundu. İzləmə nömrəsi: {nomre}. Müraciətinizə {sobe} baxacaq. Təxmini icra müddəti: {muddet}. Statusu bu linkdən izləyə bilərsiniz: {link}."),
    (2, "planlı_iş", "Hörmətli {ad}! Ünvanınızda planlı iş aparılır: {is}. İşlər {bitme} tarixində başa çatacaq. Narahatlığa görə üzr istəyirik. İzləmə nömrəsi: {nomre}."),
    (3, "təkrar", "Hörmətli {ad}! Bu problem barədə ərazidən artıq müraciət daxil olub və üzərində iş gedir ({esas_nomre}). Müraciətiniz ona birləşdirildi. İzləmə nömrəsi: {nomre}."),
    (4, "qəza", "Hörmətli {ad}! Müraciətiniz TƏCİLİ kimi qeydə alındı, qəza briqadası məlumatlandırılıb. Təhlükəsizliyiniz üçün: {tovsiye}. Qəza xətti: 012 400 01 01."),
    (5, "gecikmə", "Hörmətli {ad}! {nomre} nömrəli müraciətinizin icrası gecikir. Səbəb: {sebeb}. Yeni təxmini müddət: {muddet}. Narahatlığa görə üzr istəyirik."),
    (6, "bağlandı", "Hörmətli {ad}! {nomre} nömrəli müraciətiniz icra olundu: {netice}. Xidmətimizi 1-dən 5-ə qədər qiymətləndirməyinizi xahiş edirik."),
    (7, "aidiyyət", "Hörmətli {ad}! Müraciətinizdə qaldırılan məsələ Mərkəzin səlahiyyətinə aid deyil. Müraciətiniz {qurum} qurumuna yönləndirildi."),
    (8, "əlavə_məlumat", "Hörmətli {ad}! Müraciətinizə baxmaq üçün əlavə məlumat lazımdır: {sual}. Zəhmət olmasa cavab verin."),
]
POLICIES = [
    ("SLA-01", "Müraciətlərin icra müddətləri", "Hər müraciətə təcililiyə görə icra müddəti (SLA) verilir. Müddət müraciətin qəbul anından hesablanır. Müddətlər departments cədvəlində şöbələr üzrə göstərilib. Müddəti keçmiş müraciət avtomatik olaraq şöbə müdirinə eskalasiya edilir."),
    ("SLA-02", "Eskalasiya qaydası", "İcra müddətinin 75%-i keçdikdə icraçıya xəbərdarlıq göndərilir. Müddət keçdikdə müraciət şöbə müdirinə, 2 qat keçdikdə isə Mərkəzin rəhbərliyinə eskalasiya edilir. Yüksək təcililikli müraciətlərdə 1 saatdan artıq gecikmə dərhal növbə rəhbərinə bildirilir."),
    ("QZ-01", "Qəza protokolu", "Qaz iyi, açıq elektrik naqili, açıq quyu, yıxılmış ağac və işləməyən svetofor barədə müraciət qəza kimi qəbul edilir. Operator vətəndaşa təhlükəsizlik tövsiyəsi verir: qaz iyində elektrik cihazlarını yandırmamaq, pəncərələri açmaq; naqilə yaxınlaşmamaq. Qəza briqadası 30 dəqiqə ərzində yola düşməlidir."),
    ("PI-01", "Planlı işlər haqqında məlumatlandırma", "Planlı kəsinti və ya təmir ərazisindən gələn müraciət üçün ayrıca briqada göndərilmir. Vətəndaşa planlı işin növü və bitmə vaxtı bildirilir. Planlı iş bitdikdən 3 saat sonra problem davam edirsə, müraciət adi qaydada icraya verilir."),
    ("TK-01", "Təkrar və kütləvi müraciətlər", "Eyni küçədən son 48 saatda eyni növdə 2 və daha çox açıq müraciət varsa, yeni müraciət əsas müraciətə birləşdirilir və təcililik bir pillə qaldırılır. Eyni vətəndaşın eyni problemə görə 3-cü müraciəti şöbə müdirinə eskalasiya edilir."),
    ("FD-01", "Şəxsi məlumatların qorunması", "Vətəndaşın adı, telefonu və ünvanı yalnız müraciətin icrası üçün istifadə olunur. Hesabatlarda və ictimai lövhələrdə şəxsi məlumatlar göstərilmir. Müraciət mətnindəki telefon nömrələri və şəxsiyyət vəsiqəsi məlumatları gizlədilir."),
    ("CV-01", "Vətəndaşa cavab üslubu", "Cavab rəsmi-işgüzar üslubda, 'Hörmətli' müraciəti ilə başlayır. Cavabda izləmə nömrəsi, məsul şöbə və təxmini müddət mütləq göstərilir. Bilinməyən məlumat uydurulmur. Cümlələr qısa və aydın olur, texniki terminlərdən qaçılır."),
    ("PD-01", "Podratçılarla iş", "Sahə işləri daxili briqadalar və ya müqaviləli podratçılar tərəfindən görülür. Podratçı iş sifarişini SLA müddətində bağlamalıdır. Rüb ərzində işlərin 20%-dən çoxunu gecikdirən podratçıya xəbərdarlıq edilir, təkrar olarsa müqavilə dayandırılır."),
    ("MM-01", "Məmnunluq sorğusu", "Bağlanan hər müraciətdən sonra vətəndaşa 1-5 bal şkalası ilə sorğu göndərilir. 1-2 bal verilən müraciətlər 48 saat ərzində keyfiyyət nəzarəti şöbəsi tərəfindən yoxlanılır."),
    ("YA-01", "Yenidən açılan müraciətlər", "Vətəndaş bağlanmış müraciət üzrə problemin davam etdiyini bildirərsə, müraciət yenidən açılır və təcililik ən azı orta səviyyəyə qaldırılır. Yenidən açılma faizi şöbənin rüblük göstəricilərinə daxil edilir."),
    ("MS-01", "Qış mövsümü qaydaları", "15 noyabr – 15 mart arasında istilik və qaz müraciətləri prioritetdir. Xarici temperatur 5°C-dən aşağı olduqda istilik yoxdur müraciəti azı orta, həssas qrup olduqda yüksək təcililiklə qəbul edilir."),
    ("HS-01", "Hesabatlılıq", "Hər ay şöbələr üzrə hesabat hazırlanır: müraciət sayı, orta həll müddəti, SLA-ya əməl faizi, yenidən açılma faizi, məmnunluq və xərclər. Hesabat KPI hədəfləri ilə müqayisə edilir və sapmaların səbəbi izah olunur."),
]

# =====================================================================
# 13. Yazmaq
# =====================================================================
SCHEMA = {
    "districts": ("id INTEGER PRIMARY KEY, ad TEXT, ehali INTEGER, infrastruktur_orta_yasi INTEGER, tesvir TEXT", [(i, *d) for i, d in enumerate(DISTRICTS, 1)]),
    "streets": ("id INTEGER PRIMARY KEY, ad TEXT, rayon_id INTEGER", streets),
    "departments": ("id INTEGER PRIMARY KEY, ad TEXT, tesvir TEXT, sla_yuksek_saat INTEGER, sla_orta_saat INTEGER, sla_asagi_saat INTEGER, isci_sayi_plan INTEGER, muraciet_qebul_edir INTEGER, mudir_id INTEGER, telefon TEXT, email TEXT",
                    [(i, d[0], d[1], d[2], d[3], d[4], d[5], d[6], HEADS[i], f"012 400 {i:02d} 00", f"sobe{i}@yenisehar.az") for i, d in enumerate(DEPTS, 1)]),
    "categories": ("kod TEXT PRIMARY KEY, ad TEXT, sobe_id INTEGER, default_tecililik TEXT, acar_sozler TEXT, sahe_isi INTEGER, orta_xerc_azn REAL", CATS),
    "urgency_rules": ("id INTEGER PRIMARY KEY, veziyyet TEXT, tecililik TEXT, izah TEXT", URGENCY_RULES),
    "policies": ("kod TEXT PRIMARY KEY, ad TEXT, metn TEXT", POLICIES),
    "response_templates": ("id INTEGER PRIMARY KEY, nov TEXT, metn TEXT", TEMPLATES),
    "employees": ("id INTEGER PRIMARY KEY, ad_soyad TEXT, cins TEXT, dogum_ili INTEGER, ise_qebul TEXT, isden_cixma TEXT, sobe_id INTEGER, vezife TEXT, rehber_id INTEGER, xidmet_etdiyi_rayonlar TEXT, email TEXT, telefon TEXT, maas_derecesi TEXT, is_rejimi TEXT, max_aktiv_muraciet INTEGER, status TEXT", employees),
    "citizens": ("id INTEGER PRIMARY KEY, ad_soyad TEXT, cins TEXT, dogum_ili INTEGER, telefon TEXT, rayon_id INTEGER, kuce_id INTEGER, bina TEXT, menzil TEXT, ustun_kanal TEXT, hessas_qrup INTEGER, qeydiyyat_tarixi TEXT", citizens),
    "contractors": ("id INTEGER PRIMARY KEY, ad TEXT, voen TEXT, sobeler TEXT, email TEXT, telefon TEXT, qeydiyyat_tarixi TEXT, reytinq REAL", contractors),
    "contracts": ("id INTEGER PRIMARY KEY, podratci TEXT, sobe_id INTEGER, mevzu TEXT, baslama TEXT, bitme TEXT, mebleg_azn REAL, status TEXT", contracts),
    "assets": ("id INTEGER PRIMARY KEY, kod TEXT, nov TEXT, sobe_id INTEGER, rayon_id INTEGER, kuce_id INTEGER, qurasdirma_ili INTEGER, veziyyet TEXT, son_yoxlama TEXT", assets),
    "planned_works": ("id INTEGER PRIMARY KEY, nov TEXT, sobe_id INTEGER, rayon_id INTEGER, kuce_idleri TEXT, baslama TEXT, bitme TEXT, izah TEXT, status TEXT", planned),
    "complaints": ("id INTEGER PRIMARY KEY, tracking_no TEXT UNIQUE, created_at TEXT, citizen_id INTEGER, channel TEXT, district_id INTEGER, street_id INTEGER, asset_id INTEGER, text TEXT, category TEXT, department_id INTEGER, urgency TEXT, sla_hours INTEGER, deadline TEXT, assigned_employee_id INTEGER, status TEXT, closed_at TEXT, resolution TEXT, reopened INTEGER, duplicate_of INTEGER, planned_work_id INTEGER, satisfaction INTEGER, survey_comment TEXT", complaints),
    "complaint_events": ("id INTEGER PRIMARY KEY, complaint_id INTEGER, ts TEXT, status TEXT, employee_id INTEGER, qeyd TEXT", events),
    "work_orders": ("id INTEGER PRIMARY KEY, nomre TEXT, complaint_id INTEGER, sobe_id INTEGER, contractor_id INTEGER, mesul_isci_id INTEGER, asset_id INTEGER, baslama TEXT, bitme TEXT, xerc_azn REAL, status TEXT", work_orders),
    "asset_maintenance": ("id INTEGER PRIMARY KEY, asset_id INTEGER, tarix TEXT, nov TEXT, xerc_azn REAL, contractor_id INTEGER, work_order_id INTEGER", maint),
    "call_center_calls": ("id INTEGER PRIMARY KEY, ts TEXT, citizen_id INTEGER, gozleme_san INTEGER, muddet_san INTEGER, operator_id INTEGER, netice TEXT, complaint_id INTEGER", calls),
    "weather_daily": ("tarix TEXT PRIMARY KEY, temp_orta REAL, temp_min REAL, temp_max REAL, yagis_mm REAL, kulek_ms REAL, hava TEXT", weather),
    "holidays": ("tarix TEXT, ad TEXT", holidays),
    "bus_routes": ("id INTEGER PRIMARY KEY, nomre TEXT, istiqamet TEXT, rayonlar TEXT, avtobus_sayi INTEGER, interval_deq INTEGER, dasiyici TEXT", routes),
    "bus_route_daily": ("tarix TEXT, route_id INTEGER, plan_reys INTEGER, faktiki_reys INTEGER, orta_gecikme_deq REAL, sernisin INTEGER", route_daily),
    "waste_collection_daily": ("tarix TEXT, rayon_id INTEGER, plan_daşıma INTEGER, faktiki_daşıma INTEGER, tullanti_ton REAL", waste_daily),
    "budgets_monthly": ("sobe_id INTEGER, ay TEXT, plan_azn REAL, faktiki_azn REAL", budgets),
    "kpi_targets": ("sobe_id INTEGER, rub TEXT, orta_hell_hedef_saat INTEGER, sla_emel_hedef_faiz INTEGER, memnunluq_hedef REAL", kpi),
}
INDEXES = ["CREATE INDEX ix_c_street ON complaints(street_id, category, status)", "CREATE INDEX ix_c_created ON complaints(created_at)",
           "CREATE INDEX ix_c_dept ON complaints(department_id, status)", "CREATE INDEX ix_c_emp ON complaints(assigned_employee_id, status)",
           "CREATE INDEX ix_c_cit ON complaints(citizen_id)", "CREATE INDEX ix_ev_c ON complaint_events(complaint_id)",
           "CREATE INDEX ix_wo_c ON work_orders(complaint_id)", "CREATE INDEX ix_calls_ts ON call_center_calls(ts)",
           "CREATE INDEX ix_pw ON planned_works(baslama, bitme)", "CREATE INDEX ix_assets_st ON assets(kuce_id)",
           "CREATE INDEX ix_rd ON bus_route_daily(tarix)", "CREATE INDEX ix_wd ON waste_collection_daily(tarix)"]

if os.path.exists(DB): os.remove(DB)
con = sqlite3.connect(DB)
for t, (cols, rows) in SCHEMA.items():
    con.execute(f"CREATE TABLE {t} ({cols})")
    if rows:
        con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(rows[0]))})", rows)
for ix in INDEXES: con.execute(ix)
con.commit()
con.execute("VACUUM")

zpath = os.path.join(HERE, "csv.zip")
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for t, (cols, rows) in SCHEMA.items():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([c.split()[0] for c in cols.split(", ")])
        w.writerows(rows)
        z.writestr(f"{t}.csv", "﻿" + buf.getvalue())
counts = {t: len(r) for t, (_, r) in SCHEMA.items()}
con.close()
print(counts)
print("Cəmi sətir:", sum(counts.values()))
