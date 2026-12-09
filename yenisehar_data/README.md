# Yenişəhər Xidmətləri Mərkəzi: şirkət bazası

> **Bütün məlumatlar uydurmadır.** Şəhər, rayonlar, küçələr, işçilər, vətəndaşlar, şirkətlər, VÖEN, IBAN və telefon nömrələri təlim üçün yaradılıb. Pozuntu sxemləri də uydurmadır. Real şəxslərlə, şirkətlərlə və qurumlarla heç bir əlaqəsi yoxdur. Adların real şirkət və ya şəxslə təsadüfi oxşarlığı heç bir məna daşımır.

## Şirkət haqqında

**Yenişəhər Xidmətləri Mərkəzi (YXM)** təxminən 1 milyon əhalisi olan Yenişəhər şəhərində su, istilik, qaz, nəqliyyat, təmizlik, yollar, işıqlandırma və yaşıllaşdırma ilə bağlı vətəndaş müraciətlərini qəbul edən və icra edən qurumdur.

| | |
|---|---|
| Rayonlar | 12 |
| Küçələr | 216 |
| Şöbələr | 12 (8-i müraciətlərə baxır, 4-ü dəstək şöbəsidir) |
| İşçilər | 643 (işə qəbul və işdən çıxma tarixləri ilə) |
| Qeydiyyatlı vətəndaşlar | 25 000 |
| Müraciətlər | ~38 000, 1 yanvar 2024 – 10 dekabr 2026 |
| Status hadisələri | ~194 000 (hər müraciətin tam tarixçəsi) |
| İş sifarişləri | ~29 000 (xərc və podratçı ilə) |
| Çağrı mərkəzi zəngləri | ~34 000 |
| İnfrastruktur obyektləri | 6 381 (su xətləri, quyular, svetoforlar, işıqlar, ağaclar...) |
| Maliyyə | ~18 000 hesab-faktura, ~36 000 faktura sətri, ~18 000 ödəniş, 487 tender və kotirovka, 30 təchizatçı |
| Əmək haqqı və yanacaq | ~18 000 aylıq maaş qeydi, 72 nəqliyyat vasitəsi, ~26 000 yanacaq alışı |
| Cəmi | **39 cədvəl, 520 000-dən çox sətir** |

**Bazanın "bu günü":** 10 dekabr 2026, saat 09:00.

## Fayllar

| Fayl | Nə üçündür |
|---|---|
| `yenisehar.db` | SQLite bazası (~57 MB). Python-da `sqlite3` ilə birbaşa açılır, heç nə quraşdırmaq lazım deyil |
| `sirket.py` | Agentlər üçün hazır funksiyalar (aşağıya baxın) |
| `csv.zip` | Hər cədvəl ayrıca CSV faylı. Excel-də açmaq və ya başqa bazaya yükləmək üçündür |

## Cədvəllər

### Struktur

| Cədvəl | Sətir | Nə saxlayır |
|---|---|---|
| `districts` | 12 | Rayonlar: əhali, infrastrukturun orta yaşı |
| `streets` | 216 | Küçələr və rayonları |
| `departments` | 12 | Şöbələr, **SLA müddətləri** (təcililiyə görə neçə saata həll olunmalıdır), müdir |
| `employees` | 643 | İşçilər: şöbə, vəzifə, rəhbər, xidmət etdiyi rayonlar, iş rejimi, status, işə qəbul və çıxma tarixi |
| `citizens` | 25 000 | Vətəndaşlar: ünvan, üstün kanal, həssas qrup (yaşlı və ya əlil) |

### Qaydalar və bilik

| Cədvəl | Sətir | Nə saxlayır |
|---|---|---|
| `categories` | 30 | Müraciət növləri: şöbə, default təcililik, açar sözlər, sahə işi lazımdırmı, orta xərc |
| `urgency_rules` | 12 | Təcililik qaydaları (yoxlayıcı agent bunlara əsasən yoxlayır) |
| `policies` | 18 | **Daxili qaydalar mətni:** SLA, eskalasiya, qəza protokolu, planlı işlər, təkrar müraciətlər, şəxsi məlumat, cavab üslubu, podratçılar, qış mövsümü, hesabatlılıq, satınalma, maraqlar toqquşması, ödəniş nəzarəti, kadr, yanacaq, etik davranış |
| `response_templates` | 8 | Vətəndaşa cavab şablonları |
| `kpi_targets` | 96 | Şöbələr üzrə rüblük hədəflər |

### Əməliyyatlar

| Cədvəl | Sətir | Nə saxlayır |
|---|---|---|
| `complaints` | ~38 000 | Müraciətlər: mətn, kanal, ünvan, kateqoriya, təcililik, son tarix, icraçı, status, nəticə, yenidən açılma, təkrar (`duplicate_of`), planlı işlə əlaqə, məmnunluq və şərh |
| `complaint_events` | ~194 000 | Hər müraciətin status tarixçəsi: Yeni → Təsnif edildi → Təyin edildi → İcrada → Bağlandı (və Gözləmədə, Yenidən açıldı, Birləşdirildi) |
| `work_orders` | ~29 000 | Sahə işləri: podratçı, məsul işçi, obyekt, başlama və bitmə, xərc (AZN) |
| `call_center_calls` | ~34 000 | Zənglər: gözləmə və danışıq müddəti, operator, nəticə |
| `planned_works` | 434 | Planlı kəsintilər və təmirlər: harada, nə vaxtdan nə vaxtadək |

### İnfrastruktur, podratçılar, maliyyə

| Cədvəl | Sətir | Nə saxlayır |
|---|---|---|
| `assets` | 6 381 | Obyektlər: növ, küçə, quraşdırma ili, vəziyyət (yaxşı, orta, pis) |
| `asset_maintenance` | ~29 000 | Obyektlər üzrə qəza təmirləri və profilaktik baxışlar |
| `contractors` | 18 | Podratçı şirkətlər (uydurma), reytinq |
| `contracts` | 66 | Müqavilələr: məbləğ, müddət, status |
| `budgets_monthly` | 432 | Şöbələr üzrə aylıq büdcə: plan və faktiki |

### Maliyyə, satınalma və kadrlar

| Cədvəl | Sətir | Nə saxlayır |
|---|---|---|
| `vendors` | 30 | Təchizatçılar və podratçılar: VÖEN, qeydiyyat tarixi, hüquqi ünvan, bank hesabı (IBAN) |
| `vendor_owners` | ~40 | Şirkətlərin təsisçiləri: ad, doğum ili, yaşayış ünvanı, pay faizi |
| `tenders` | 487 | Satınalmalar: üsul (açıq tender, kotirovka), təxmini dəyər, qalib, qiymət, təklif sayı, komissiya sədri |
| `tender_bids` | ~1 500 | Hər təklif: şirkət, qiymət, təqdim vaxtı, IP ünvanı |
| `invoices` | ~18 000 | Hesab-fakturalar: şirkət, şöbə, məbləğ, təsvir, iş sifarişi, tələb edən və təsdiqləyən işçi |
| `invoice_lines` | ~36 000 | Faktura sətirləri: mal, miqdar, vahid qiymət |
| `price_catalog` | 16 | Malların bazar qiymətləri (müqayisə üçün) |
| `payments` | ~18 000 | Ödənişlər: tarix, məbləğ, pulu alan IBAN, təsdiqləyən |
| `payroll` | ~18 000 | Aylıq əmək haqqı: əsas maaş, əlavə iş saatı, mükafat, IBAN, təsdiqləyən |
| `employee_private` | 643 | İşçilərin yaşayış ünvanı, şəxsi telefonu, bank hesabı |
| `conflict_declarations` | 114 | Rəhbər işçilərin illik maraqlar toqquşması bəyannamələri |
| `vehicles` | 72 | Xidməti nəqliyyat: növ, çən tutumu, məsul sürücü, yanacaq kartı |
| `fuel_transactions` | ~26 000 | Yanacaq alışları: vaxt, litr, məbləğ, sürücü |
| `ethics_reports` | 28 | Vətəndaşların işçilər haqqında etik pozuntu şikayətləri |

### Kontekst

| Cədvəl | Sətir | Nə saxlayır |
|---|---|---|
| `weather_daily` | 1 075 | Gündəlik hava: temperatur, yağış, külək |
| `holidays` | 48 | Bayram və istirahət günləri |
| `bus_routes` | 30 | Avtobus marşrutları |
| `bus_route_daily` | 32 250 | Marşrutlar üzrə gündəlik plan və faktiki reyslər, gecikmə, sərnişin sayı |
| `waste_collection_daily` | 12 900 | Rayonlar üzrə gündəlik zibil daşınması və tonnaj |

### Əsas əlaqələr

```
complaints.street_id → streets.id → streets.rayon_id → districts.id
complaints.department_id → departments.id
complaints.category → categories.kod
complaints.assigned_employee_id → employees.id → employees.rehber_id → employees.id
complaints.citizen_id → citizens.id
complaints.asset_id → assets.id
complaints.duplicate_of → complaints.id
complaints.planned_work_id → planned_works.id
complaint_events.complaint_id → complaints.id
work_orders.complaint_id → complaints.id;  work_orders.contractor_id → contractors.id
call_center_calls.complaint_id → complaints.id
```

`planned_works.kuce_idleri` və `employees.xidmet_etdiyi_rayonlar` vergüllə ayrılmış id-lərdir, məsələn `"20,21,22"`.

**Dəyərlər:** təcililik `aşağı` / `orta` / `yüksək`; status `Yeni` / `İcrada` / `Gözləmədə` / `Bağlandı`; tarixlər ISO formatındadır, məsələn `2026-12-10T09:00`.

## Hazır funksiyalar (`sirket.py`)

| Funksiya | Nə edir | Agent |
|---|---|---|
| `find_street(text)` | Mətndəki küçəni və rayonu tapır (böyük hərflər və hal şəkilçiləri ilə də) | Qəbul |
| `find_citizen(phone, name)`, `citizen_history(id)` | Vətəndaşı və onun əvvəlki müraciətlərini tapır | Qəbul |
| `categories()`, `departments()` | Kateqoriyalar, şöbələr və SLA | Təsnifat |
| `urgency_rules()`, `policies()` | Təcililik qaydaları və daxili qaydalar | Yoxlayıcı |
| `planned_works_at(street_id, at)` | Həmin vaxt küçədə planlı iş varmı | Yoxlayıcı |
| `similar_open_complaints(street_id, category, hours)` | Son N saatda oxşar açıq müraciətlər | Yoxlayıcı |
| `assets_on_street(street_id, category)` | Küçədəki obyektlər və neçə dəfə qəza təmiri olunub | Yoxlayıcı |
| `weather_on(day)` | Həmin günün havası | Yoxlayıcı |
| `pick_employee(department_id, district_id)` | Aktiv, rayona xidmət edən, ən az yüklənmiş işçi | Təyinat |
| `sla_hours(department_id, urgency)` | İcra müddəti (saat) | Təyinat |
| `response_template(kind)` | Cavab şablonu | Cavab |
| `department_stats(from, to)` | Şöbələr üzrə göstəricilər, xərc və hədəflər | Hesabat |
| `monthly_trend(department_id, category)` | Aylar üzrə trend | Hesabat |
| `district_stats()`, `contractor_performance()` | Rayonlar və podratçılar üzrə müqayisə | Hesabat |
| `overdue_complaints(now)`, `board()` | Vaxtı keçmiş müraciətlər və açıq müraciətlər lövhəsi | Nəzarətçi |
| `vendor_profile(name)` | Şirkət, təsisçiləri, qalib gəldiyi tenderlər, fakturaları | Audit |
| `tender_details(nomre)` | Tender və bütün təkliflər (qiymət, vaxt, IP) | Audit |
| `invoices_of(vendor, department, from, to)` | Fakturalar ödənişləri ilə | Audit |
| `payroll_of(employee_id)`, `employee_activity(employee_id)` | Maaş tarixçəsi və işçinin real fəaliyyəti | Audit |
| `fuel_of(vehicle_id)`, `market_price(code)` | Yanacaq alışları və bazar qiyməti | Audit |
| `query(sql, params)` | İstənilən SQL sorğusu | Hamısı |

## Demo ssenariləri (sabah canlı yoxlamaq üçün)

1. **Planlı kəsinti:** *"Dəniz küçəsində səhərdən su yoxdur."* Sahil rayonunda 10 dekabr, 09:00–23:00 arası planlı su kəsintisi tapılır. Vətəndaşa suyun saat 23:00-da veriləcəyi bildirilir.
2. **Təkrar / kütləvi problem:** *"Çinar küçəsində kanalizasiya daşıb."* Son 48 saatda həmin küçədən artıq 3 açıq kanalizasiya müraciəti var (qayda 9). Müraciət əsas müraciətə birləşdirilir. Bonus: bu küçədəki 1984-cü il su xətti 3 ildə 21 dəfə qəza təmiri görüb, agent bunu da qeyd edə bilər.
3. **Təhlükə:** *"Qaya küçəsində binanın girişində qaz iyi gəlir."* Qayda 1 işə düşür: təcililik yüksək olur, SLA 3 saat, qəza şablonu ilə təhlükəsizlik tövsiyəsi verilir.
4. **Həssas qrup:** *"Nar küçəsində istilik yoxdur, evdə körpə uşaq var."* Həm planlı istilik təmiri tapılır (Bağlar, 9–11 dekabr), həm də qayda 7 səbəbindən təcililik yüksəlir. Agent hər iki faktı göstərir.
5. **Natamam müraciət:** *"Yol pisdir."* Qəbul agenti ünvanı soruşur.

## Hesabat agenti üçün bazada gizlənmiş "hekayələr"

Bunlar təsadüfi deyil, baza elə qurulub ki, yaxşı hesabat agenti bunları özü tapsın:

1. **Yollar və səkilər şöbəsində böhran.** 2026-cı ilin aprel–iyun aylarında işçilərin təxminən 30%-i işdən çıxıb. İyundan sonra SLA-ya əməl 65%-dən 38%-ə düşüb, məmnunluq da azalıb, xərclər isə artıb.
2. **Problemli podratçı.** "Sürət Tikinti MMC" ən yavaş podratçıdır, yol podratçıları arasında isə həm də ən bahasıdır. Onun 2026-cı il müqaviləsi 30 sentyabrda dayandırılıb.
3. **Hava və şikayətlər.** Soyuq günlərdə (temperatur 3°C-dən aşağı) istilik şikayətləri iki dəfədən çox artır. 2025-ci ilin yanvar şaxtası və 2024-cü ilin iyul istisi aydın görünür. Güclü leysan günlərində kanalizasiya və yol şikayətləri artır.
4. **Köhnə infrastruktur.** Köhnə Şəhər və Bağlar rayonlarında hər 10 min nəfərə düşən şikayət sayı yeni rayonlardakından 2–2,6 dəfə çoxdur. Bəzi köhnə obyektlər onlarla dəfə təmir olunub.
5. **Çağrı mərkəzi.** Bazar ertəsi səhərləri gözləmə vaxtı ən uzundur.
6. **Mövsümilik.** Sahil rayonunda yayda zibil şikayətləri artır. Payızda küçə təmizliyi, qışda istilik ön plana çıxır.
7. **Uğur hekayəsi.** 2025-ci ilin martında Təmizlik şöbəsinə yeni texnika alınıb. Mart–avqust aylarında zibil daşınması plana daha yaxın olub.

## Audit agenti üçün tapşırıqlar

Maliyyə datasının içində bir neçə **uydurma pozuntu sxemi** gizlədilib. Bunlar şəhər xidmətləri sahəsində ən çox rast gəlinən risk növləridir. Audit agentinin vəzifəsi onları datadan özünün tapmasıdır. Cavablar burada yazılmayıb.

1. **Maraqlar toqquşması:** rəhbər işçilərdən hansınınsa qohumu Mərkəzlə işləyən şirkətin təsisçisidirmi? Bəyannamələr düzgün doldurulubmu?
2. **Tender sövdələşməsi:** eyni şirkətlər qrupu tenderlərdə növbə ilə qalib gəlirmi? Təkliflər bir-birinə şübhəli dərəcədə yaxındırmı, eyni yerdən göndərilibmi?
3. **Yeni yaradılmış şirkət:** böyük tenderi qeydiyyatdan çox qısa müddət sonra qazanan şirkət varmı?
4. **Görülməmiş iş:** iş sifarişi olmadan ödənilən fakturalar varmı? Ödənilmiş təmirdən sonra həmin küçədən şikayətlər davam edirmi?
5. **Limitdən yayınma:** satınalma limitindən azca aşağı olan, eyni gün bir neçə dəfə təkrarlanan alışlar varmı?
6. **İkiqat ödəniş:** eyni şirkətə eyni məbləğ qısa fasilə ilə iki dəfə ödənilibmi?
7. **Pul hara gedib:** şirkətin öz hesabına yox, başqa hesaba köçürülən ödənişlər varmı?
8. **"Ölü canlar":** maaş alan, amma heç bir iş izi olmayan işçilər varmı? Bir neçə işçinin maaşı eyni hesaba gedirmi? İşdən çıxandan sonra maaş alan varmı?
9. **Əlavə iş saatı:** qaydada göstərilən limiti sistemli şəkildə aşan işçilər kimlərdir və kim təsdiqləyib?
10. **Yanacaq:** çən tutumundan artıq, gecə saatlarında və ya bayram günlərində yanacaq alışı varmı?
11. **Rüşvət şikayətləri:** haqqında təkrar-təkrar pul tələb etmə şikayəti olan işçilər varmı?
12. **Qiymət şişirtmə:** bazar qiymətindən xeyli baha alınan mallar varmı, hansı şirkətdən?
13. **İl sonu xərcləmə:** dekabr ayında alışların qəfil artması müşahidə olunurmu?

Agentin hesabatı hər tapıntı üçün sübutu (cədvəl, sətir, məbləğ) və pozulan daxili qaydanı (`policies` cədvəli) göstərməlidir. Hər tapıntı yalnız şübhədir, son qərarı insan verir.

## Claude Code-da necə istifadə etmək

1. `yenisehar_data` qovluğunu layihənizə əlavə edin (reponun əsas səhifəsində 3 yol göstərilib).
2. CLAUDE.md faylına bunu əlavə edin:
   ```
   ## Şirkət datası
   Şirkətin məlumatları yenisehar_data/ qovluğundadır, izahı yenisehar_data/README.md faylındadır.
   Bazaya müraciət üçün əvvəlcə yenisehar_data/sirket.py faylındakı hazır funksiyalardan istifadə et.
   ```
3. Claude Code-a deyin: *"yenisehar_data/README.md faylını oxu, sonra python yenisehar_data/sirket.py əmrini işə sal və nəticəni mənə izah et."*

**Render-də qeyd:** pulsuz planda fayl sistemi müvəqqətidir. Tətbiq yeni müraciətləri `yenisehar.db` faylına yazsa, hər yenidən başlamada bu yazılar silinəcək, əsas baza isə yerində qalacaq. Demo üçün bu kifayətdir. Daimi istifadə üçün Postgres bazası lazımdır, CSV faylları ora yükləmək üçündür.
