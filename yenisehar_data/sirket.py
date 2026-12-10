"""Yenişəhər Xidmətləri Mərkəzi bazası üçün hazır funksiyalar.

Agentlər bu funksiyaları "alət" kimi istifadə edə bilər:
    from yenisehar_data.sirket import find_street, planned_works_at, similar_open_complaints

Yoxlamaq üçün işə salın:
    python yenisehar_data/sirket.py
"""
import os
import re
import sqlite3
from datetime import datetime, timedelta

DB_PATH = os.environ.get("YXM_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "yenisehar.db")


def connect(path=DB_PATH):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def query(sql, params=()):
    """İstənilən SQL sorğusu: nəticəni siyahı (dict) kimi qaytarır."""
    with connect() as con:
        return [dict(r) for r in con.execute(sql, params).fetchall()]


_rows = query


def _now(now):
    return (now or datetime.now()).isoformat(timespec="minutes")


# ------------------------------------------------------------------ arayış məlumatları

def departments(only_complaints=True):
    """Şöbələr və onların icra müddətləri (SLA, saatla)."""
    sql = "SELECT * FROM departments" + (" WHERE muraciet_qebul_edir = 1" if only_complaints else "")
    return query(sql)


def categories():
    """Müraciət növləri: hansı şöbəyə aiddir, default təcililik, açar sözlər, sahə işi tələb edirmi."""
    return query("SELECT * FROM categories")


def urgency_rules():
    """Təcililik qaydaları (yoxlayıcı agent üçün)."""
    return query("SELECT * FROM urgency_rules")


def policies():
    """Şirkətin daxili qaydaları: SLA, eskalasiya, qəza protokolu, cavab üslubu və s."""
    return query("SELECT * FROM policies")


def response_template(kind):
    """Cavab şablonu: qəbul, planlı_iş, təkrar, qəza, gecikmə, bağlandı, aidiyyət, əlavə_məlumat."""
    rows = query("SELECT metn FROM response_templates WHERE nov = ?", (kind,))
    return rows[0]["metn"] if rows else None


# ------------------------------------------------------------------ qəbul və yoxlama

def find_street(text):
    """Mətndə adı keçən küçəni və onun rayonunu tapır. Tapmasa None qaytarır."""
    streets = query("SELECT s.id, s.ad, s.rayon_id, d.ad AS rayon FROM streets s JOIN districts d ON d.id = s.rayon_id")
    low = " " + text.replace("I", "ı").replace("İ", "i").lower() + " "  # Azərbaycan əlifbası: I→ı, İ→i
    for s in sorted(streets, key=lambda x: -len(x["ad"])):
        name, kind = s["ad"].lower().rsplit(" ", 1)  # "Çinar küçəsi" -> "çinar", "küçəsi"
        if re.search(r"(?<!\w)" + re.escape(name) + r"\s+" + kind[:4], low):  # "çinar küç..."
            return s
    return None


def find_citizen(phone=None, name=None):
    """Vətəndaşı telefon nömrəsinə və ya ada görə tapır."""
    if phone:
        digits = re.sub(r"\D", "", phone)[-9:]
        return [c for c in query("SELECT * FROM citizens") if re.sub(r"\D", "", c["telefon"]).endswith(digits)]
    if name:
        return query("SELECT * FROM citizens WHERE ad_soyad LIKE ?", (f"%{name}%",))
    return []


def citizen_history(citizen_id, limit=10):
    """Vətəndaşın əvvəlki müraciətləri (təkrar narazılığı aşkar etmək üçün)."""
    return query("SELECT tracking_no, created_at, category, status, satisfaction FROM complaints WHERE citizen_id = ? "
                 "ORDER BY created_at DESC LIMIT ?", (citizen_id, limit))


def planned_works_at(street_id, at=None):
    """Verilən vaxtda həmin küçədə gedən planlı işlər (kəsinti, təmir)."""
    at = _now(at)
    rows = query("SELECT * FROM planned_works WHERE baslama <= ? AND bitme >= ?", (at, at))
    return [r for r in rows if str(street_id) in r["kuce_idleri"].split(",")]


def similar_open_complaints(street_id, category, hours=48, now=None):
    """Son N saatda eyni küçədən gələn, hələ bağlanmamış eyni növ müraciətlər."""
    now = now or datetime.now()
    since = (now - timedelta(hours=hours)).isoformat(timespec="minutes")
    return query("SELECT * FROM complaints WHERE street_id = ? AND category = ? AND status != 'Bağlandı' AND created_at >= ? "
                 "ORDER BY created_at", (street_id, category, since))


def assets_on_street(street_id, category=None):
    """Küçədəki infrastruktur obyektləri, vəziyyəti və son təmirləri (köhnə obyekt = təkrar qəza riski)."""
    rows = query("""SELECT a.*, (SELECT COUNT(*) FROM asset_maintenance m WHERE m.asset_id = a.id AND m.nov = 'qəza təmiri') AS qeza_temiri_sayi
                    FROM assets a WHERE a.kuce_id = ?""", (street_id,))
    if category:
        dep = query("SELECT sobe_id FROM categories WHERE kod = ?", (category,))
        if dep: rows = [r for r in rows if r["sobe_id"] == dep[0]["sobe_id"]]
    return sorted(rows, key=lambda r: -r["qeza_temiri_sayi"])


def weather_on(day):
    """Həmin günün havası (temperatur, yağış, külək). day: '2026-12-10' və ya date."""
    rows = query("SELECT * FROM weather_daily WHERE tarix = ?", (str(day)[:10],))
    return rows[0] if rows else None


# ------------------------------------------------------------------ təyinat

def sla_hours(department_id, urgency):
    """Şöbəyə və təcililiyə görə icra müddəti (saat)."""
    col = {"yüksək": "sla_yuksek_saat", "orta": "sla_orta_saat", "aşağı": "sla_asagi_saat"}[urgency]
    return query(f"SELECT {col} AS h FROM departments WHERE id = ?", (department_id,))[0]["h"]


def pick_employee(department_id, district_id):
    """Həmin rayona xidmət edən, aktiv və ən az açıq müraciəti olan işçini seçir."""
    rows = query("""
        SELECT e.*, (SELECT COUNT(*) FROM complaints c WHERE c.assigned_employee_id = e.id AND c.status != 'Bağlandı') AS aktiv_muraciet
        FROM employees e
        WHERE e.sobe_id = ? AND e.status = 'aktiv' AND e.vezife NOT LIKE 'Şöbə müdiri%'""", (department_id,))
    local = [r for r in rows if str(district_id) in r["xidmet_etdiyi_rayonlar"].split(",")] or rows
    free = [r for r in local if r["aktiv_muraciet"] < r["max_aktiv_muraciet"]] or local
    return min(free, key=lambda r: r["aktiv_muraciet"]) if free else None


# ------------------------------------------------------------------ hesabat və nəzarət

def department_stats(date_from="2026-01-01", date_to="2026-12-31"):
    """Şöbələr üzrə: müraciət sayı, açıq, orta həll müddəti, SLA-ya əməl, yenidən açılma, məmnunluq, xərc və hədəflər."""
    return query("""
        SELECT d.id, d.ad AS sobe, COUNT(*) AS cemi, SUM(c.status != 'Bağlandı') AS aciq,
               ROUND(AVG(CASE WHEN c.closed_at IS NOT NULL THEN (julianday(c.closed_at) - julianday(c.created_at)) * 24 END), 1) AS orta_hell_saat,
               ROUND(100.0 * SUM(c.closed_at IS NOT NULL AND c.closed_at <= c.deadline) / NULLIF(SUM(c.closed_at IS NOT NULL), 0), 1) AS sla_emel_faiz,
               ROUND(100.0 * AVG(c.reopened), 1) AS yeniden_acilma_faiz,
               ROUND(AVG(c.satisfaction), 2) AS memnunluq,
               (SELECT ROUND(SUM(w.xerc_azn)) FROM work_orders w WHERE w.sobe_id = d.id AND w.baslama BETWEEN ? AND ?) AS xerc_azn,
               (SELECT k.orta_hell_hedef_saat FROM kpi_targets k WHERE k.sobe_id = d.id ORDER BY k.rub DESC LIMIT 1) AS hedef_saat,
               (SELECT k.sla_emel_hedef_faiz FROM kpi_targets k WHERE k.sobe_id = d.id ORDER BY k.rub DESC LIMIT 1) AS hedef_sla,
               (SELECT k.memnunluq_hedef FROM kpi_targets k WHERE k.sobe_id = d.id ORDER BY k.rub DESC LIMIT 1) AS hedef_memnunluq
        FROM complaints c JOIN departments d ON d.id = c.department_id
        WHERE c.created_at BETWEEN ? AND ?
        GROUP BY d.id ORDER BY cemi DESC""", (date_from, date_to + "T23:59", date_from, date_to + "T23:59"))


def monthly_trend(department_id=None, category=None):
    """Aylar üzrə müraciət sayı və SLA-ya əməl (trend qrafiki üçün)."""
    where, params = [], []
    if department_id: where.append("department_id = ?"); params.append(department_id)
    if category: where.append("category = ?"); params.append(category)
    sql = ("SELECT substr(created_at, 1, 7) AS ay, COUNT(*) AS say, "
           "ROUND(100.0 * SUM(closed_at <= deadline) / NULLIF(SUM(closed_at IS NOT NULL), 0), 1) AS sla_emel_faiz, "
           "ROUND(AVG(satisfaction), 2) AS memnunluq FROM complaints")
    if where: sql += " WHERE " + " AND ".join(where)
    return query(sql + " GROUP BY ay ORDER BY ay", params)


def district_stats():
    """Rayonlar üzrə: müraciət sayı, hər 10 min əhaliyə düşən müraciət və infrastrukturun yaşı."""
    return query("""SELECT d.ad AS rayon, d.ehali, d.infrastruktur_orta_yasi, COUNT(*) AS cemi,
                           ROUND(COUNT(*) * 10000.0 / d.ehali, 1) AS her_10min_nefere
                    FROM complaints c JOIN districts d ON d.id = c.district_id GROUP BY d.id ORDER BY her_10min_nefere DESC""")


def contractor_performance():
    """Podratçılar: iş sayı, orta icra müddəti, orta xərc, yenidən açılma."""
    return query("""SELECT k.ad AS podratci, COUNT(*) AS is_sayi,
                           ROUND(AVG((julianday(w.bitme) - julianday(w.baslama)) * 24), 1) AS orta_icra_saat,
                           ROUND(AVG(w.xerc_azn), 1) AS orta_xerc_azn, ROUND(100.0 * AVG(c.reopened), 1) AS yeniden_acilma_faiz
                    FROM work_orders w JOIN contractors k ON k.id = w.contractor_id JOIN complaints c ON c.id = w.complaint_id
                    WHERE w.bitme IS NOT NULL GROUP BY k.id ORDER BY orta_icra_saat DESC""")


def overdue_complaints(now=None):
    """Son tarixi keçmiş, hələ bağlanmamış müraciətlər (nəzarətçi agent üçün)."""
    return query("SELECT * FROM complaints WHERE status != 'Bağlandı' AND deadline < ? ORDER BY deadline", (_now(now),))


def board(now=None):
    """Lövhə üçün: açıq müraciətlər status və şöbə üzrə."""
    return query("""SELECT c.tracking_no, c.created_at, c.status, c.urgency, c.text, d.ad AS sobe, s.ad AS kuce, e.ad_soyad AS icraci, c.deadline
                    FROM complaints c JOIN departments d ON d.id = c.department_id JOIN streets s ON s.id = c.street_id
                    JOIN employees e ON e.id = c.assigned_employee_id WHERE c.status != 'Bağlandı' ORDER BY c.deadline""")


# ------------------------------------------------------------------ maliyyə və audit

def vendor_profile(name):
    """Təchizatçı haqqında hər şey: qeydiyyat, ünvan, təsisçilər, qalib gəldiyi tenderlər, fakturalar və ödənişlər."""
    v = query("SELECT v.*, s.ad AS kuce FROM vendors v JOIN streets s ON s.id = v.kuce_id WHERE v.ad LIKE ?", (f"%{name}%",))
    if not v:
        return None
    v = v[0]
    v["tesisciler"] = query("SELECT o.ad_soyad, o.dogum_ili, o.pay_faiz, s.ad AS kuce, o.bina FROM vendor_owners o "
                            "JOIN streets s ON s.id = o.kuce_id WHERE o.vendor_id = ?", (v["id"],))
    v["tenderler"] = query("SELECT nomre, mevzu, elan_tarixi, usul, texmini_deyer_azn, qalib_qiymet_azn, teklif_sayi, komissiya_sedri_id, qeyd "
                           "FROM tenders WHERE qalib_vendor_id = ? ORDER BY elan_tarixi", (v["id"],))
    v["fakturalar"] = query("SELECT COUNT(*) AS say, ROUND(SUM(mebleg_azn), 2) AS cemi_azn, SUM(work_order_id IS NULL) AS is_sifarissiz "
                            "FROM invoices WHERE vendor_id = ?", (v["id"],))[0]
    return v


def tender_details(nomre):
    """Tender və bütün təkliflər: qiymət, təqdim vaxtı, IP ünvanı."""
    t = query("SELECT * FROM tenders WHERE nomre = ?", (nomre,))
    if not t:
        return None
    t = t[0]
    t["teklifler"] = query("SELECT v.ad AS sirket, b.qiymet_azn, b.teqdim_vaxti, b.ip_unvan, b.netice FROM tender_bids b "
                           "JOIN vendors v ON v.id = b.vendor_id WHERE b.tender_id = ? ORDER BY b.qiymet_azn", (t["id"],))
    return t


def invoices_of(vendor_name=None, department_id=None, date_from="2024-01-01", date_to="2026-12-31"):
    """Hesab-fakturalar, ödənişləri ilə birlikdə (filtrlə)."""
    sql = ("SELECT i.*, v.ad AS sirket, p.tarix AS odenis_tarixi, p.alan_iban, v.iban AS sirketin_iban FROM invoices i "
           "JOIN vendors v ON v.id = i.vendor_id LEFT JOIN payments p ON p.invoice_id = i.id WHERE i.tarix BETWEEN ? AND ?")
    params = [date_from, date_to]
    if vendor_name: sql += " AND v.ad LIKE ?"; params.append(f"%{vendor_name}%")
    if department_id: sql += " AND i.sobe_id = ?"; params.append(department_id)
    return query(sql + " ORDER BY i.tarix", params)


def payroll_of(employee_id):
    """İşçinin aylıq əmək haqqı tarixçəsi."""
    return query("SELECT * FROM payroll WHERE employee_id = ? ORDER BY ay", (employee_id,))


def employee_activity(employee_id):
    """İşçinin real fəaliyyəti: icra etdiyi müraciətlər, status hadisələri, haqqında etik şikayətlər."""
    return query("""SELECT (SELECT COUNT(*) FROM complaints WHERE assigned_employee_id = ?) AS muracietler,
                           (SELECT COUNT(*) FROM complaint_events WHERE employee_id = ?) AS hadiseler,
                           (SELECT COUNT(*) FROM ethics_reports WHERE haqqinda_employee_id = ?) AS etik_sikayetler""",
                 (employee_id, employee_id, employee_id))[0]


def fuel_of(vehicle_id):
    """Nəqliyyat vasitəsinin yanacaq alışları və çən tutumu."""
    return query("SELECT f.*, v.cen_tutumu_litr, v.dovlet_nomresi FROM fuel_transactions f JOIN vehicles v ON v.id = f.vehicle_id "
                 "WHERE f.vehicle_id = ? ORDER BY f.vaxt", (vehicle_id,))


def market_price(code):
    """Malın bazar qiyməti (qiymət kataloqu)."""
    rows = query("SELECT * FROM price_catalog WHERE kod = ?", (code,))
    return rows[0] if rows else None


if __name__ == "__main__":
    demo_now = datetime(2026, 12, 10, 20, 30)  # sabahkı demo vaxtı
    counts = query("SELECT (SELECT COUNT(*) FROM complaints) m, (SELECT COUNT(*) FROM employees) i, (SELECT COUNT(*) FROM citizens) v, "
                   "(SELECT COUNT(*) FROM assets) a, (SELECT COUNT(*) FROM work_orders) w")[0]
    print(f"Baza: {counts['m']} müraciət, {counts['i']} işçi, {counts['v']} vətəndaş, {counts['a']} infrastruktur obyekti, {counts['w']} iş sifarişi")

    s = find_street("Dəniz küçəsində səhərdən su yoxdur")
    print("\n1) Planlı iş:", s["ad"], "/", s["rayon"], "->", [(p["nov"], p["bitme"]) for p in planned_works_at(s["id"], demo_now)])

    s = find_street("Çinar küçəsində kanalizasiya daşıb")
    sim = similar_open_complaints(s["id"], "kanalizasiya", 48, demo_now)
    print("2) Təkrar:", s["ad"], "-> son 48 saatda açıq kanalizasiya müraciəti:", len(sim))

    e = pick_employee(1, s["rayon_id"])
    print("3) Təyinat:", e["ad_soyad"], f"({e['vezife']}), açıq müraciəti: {e['aktiv_muraciet']}; SLA yüksək:", sla_hours(1, "yüksək"), "saat")

    a = assets_on_street(s["id"], "kanalizasiya")[:1]
    if a: print("4) Problemli obyekt:", a[0]["kod"], a[0]["nov"], "| quraşdırılıb:", a[0]["qurasdirma_ili"], "| qəza təmiri:", a[0]["qeza_temiri_sayi"], "dəfə")

    print("\n5) 2026 hesabatı (şöbələr):")
    for r in department_stats()[:5]:
        print(f"   {r['sobe']:<30} {r['cemi']:>5} müraciət | SLA {r['sla_emel_faiz']}% (hədəf {r['hedef_sla']}%) | məmnunluq {r['memnunluq']}")
    print("6) Vaxtı keçmiş açıq müraciətlər:", len(overdue_complaints(demo_now)))

    fin = query("SELECT (SELECT COUNT(*) FROM invoices) f, (SELECT ROUND(SUM(mebleg_azn)) FROM payments) p, (SELECT COUNT(*) FROM tenders) t, "
                "(SELECT COUNT(*) FROM vendors) v")[0]
    print(f"\n7) Maliyyə: {fin['f']} hesab-faktura, {fin['t']} tender/kotirovka, {fin['v']} təchizatçı, cəmi ödəniş {fin['p']:,.0f} AZN")
