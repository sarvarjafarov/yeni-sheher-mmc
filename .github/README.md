# Yenişəhər Xidmətləri Mərkəzi: şirkət datası

Code Academy · AI for Everyone təlimi üçün **uydurma şirkətin** hazır bazası. Bu baza üzərində vətəndaş müraciətlərini qəbul edən, yoxlayan, şöbələrə paylayan və hesabat hazırlayan agentlər sistemi qurulur.

> Bütün məlumatlar uydurmadır: şəhər, küçələr, işçilər, vətəndaşlar, şirkətlər, bank hesabları və pozuntu sxemləri təlim üçün yaradılıb. Real şəxslərlə və qurumlarla heç bir əlaqəsi yoxdur.

## İçində nə var

Hər şey bir qovluqdadır: **`yenisehar_data/`**

| Fayl | Nə üçündür |
|---|---|
| `yenisehar.db` | Hazır SQLite bazası (~57 MB, 39 cədvəl). Heç nə quraşdırmadan işləyir |
| `sirket.py` | Agentlər üçün 20-dən çox hazır funksiya: küçəni tapmaq, planlı işləri və oxşar müraciətləri yoxlamaq, işçi seçmək, hesabat |
| `README.md` | Cədvəllərin izahı, demo ssenariləri və bazada gizlənmiş "hekayələr" |
| `csv.zip` | Hər cədvəl ayrıca CSV kimi (Excel və ya Postgres üçün) |

**Baza:** təxminən 1 milyon əhalisi olan şəhər, 12 rayon, 216 küçə, 12 şöbə, 643 işçi, 25 000 vətəndaş, 2024–2026-cı illər üzrə ~38 000 müraciət və onların ~194 000 status hadisəsi, ~29 000 iş sifarişi, ~34 000 zəng, 6 381 infrastruktur obyekti, 18 podratçı, büdcə, hava, nəqliyyat və tullantı statistikası, daxili qaydalar. Üstəlik **maliyyə qatı** var: tenderlər, hesab-fakturalar, ödənişlər, əmək haqqı, yanacaq və audit agentinin tapması üçün gizlədilmiş uydurma pozuntu sxemləri. Cəmi 39 cədvəl, 520 000-dən çox sətir.

## Datanı öz layihənizə necə əlavə etməli

Hansı yol sizə rahatdırsa, onu seçin. Hər üçünün nəticəsi eynidir: layihənizdə `yenisehar_data/` qovluğu yaranır.

### 1-ci yol: Claude Code və ya Codex ilə (ən asanı)

VS Code-da öz layihənizi açın və agentə bunu yazın:

```text
https://github.com/sarvarjafarov/yenisehar-data reposundakı yenisehar_data qovluğunu
mənim layihəmə əlavə et. Sonra yenisehar_data/README.md faylını oxu
və python yenisehar_data/sirket.py əmri ilə işlədiyini yoxla.
```

### 2-ci yol: Git əmrləri ilə (tarixçə ilə birlikdə)

Layihənizin qovluğunda terminalı açın:

```bash
git remote add sirket https://github.com/sarvarjafarov/yenisehar-data.git
git pull sirket main --allow-unrelated-histories --no-rebase --no-edit
```

Konflikt olmayacaq: bu repodakı bütün fayllar ayrıca `yenisehar_data/` qovluğundadır, sizin fayllarınıza toxunulmur.

### 3-cü yol: ZIP ilə

Bu səhifədə yaşıl **Code** düyməsinə, sonra **Download ZIP** düyməsinə basın. Arxivi açın və `yenisehar_data` qovluğunu layihənizin içinə köçürün.

## Yoxlama

```bash
python yenisehar_data/sirket.py
```

Ekranda şöbələr, demo ssenariləri və şöbələr üzrə qısa hesabat görünməlidir.

## CLAUDE.md faylına əlavə edin

```markdown
## Şirkət datası
Şirkətin məlumatları yenisehar_data/ qovluğundadır.
Cədvəllərin izahı: yenisehar_data/README.md
Bazaya müraciət üçün yenisehar_data/sirket.py faylındakı hazır funksiyalardan istifadə et,
yeni SQL sorğusu yazmazdan əvvəl orada uyğun funksiya olub-olmadığını yoxla.
```
