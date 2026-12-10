"""Agentlər: hər biri prompts/ qovluğundakı öz promptu, öz alətləri və JSON sxemi ilə Claude-u çağırır.

Agentin nəticəsi qəbul edilməzdən əvvəl kodla bazaya qarşı yoxlanır. Səhv varsa, agentə səbəbi
yazılır və düzəltməsi istənir. Faktlar agentin sözündən yox, alətlərin qaytardığı nəticədən götürülür.
"""
import json
import os
import re
from dataclasses import dataclass, field

import anthropic

from app import baza
from app.baza import sirket

TECILILIK = ["aşağı", "orta", "yüksək"]
# QZ-01: bu növlər həmişə qəzadır
QEZA_NOVLERI = {"qaz_iyi", "isiq_xetti", "quyu_qapagi", "agac_yixilib", "svetofor"}
QEZA_XETTI = "Dərhal qəza xəttinə zəng edin: 012 400 01 01."
# Agent pul tələbini gözdən qaçırmasın
_ISTEDI = r"(?:istə(?:di|dilər|yir|yirlər|yib|yiblər)|tələb)\b"
PUL_TELEBI = re.compile(rf"rüşvət|\b(?:pul|manat|hədiyyə)\w*(?:\s+\w+){{0,3}}\s+{_ISTEDI}|\b{_ISTEDI}(?:\s+\w+){{0,2}}\s+(?:pul|manat)", re.I)
MAKS_ADDIM = 10  # bir agentin API çağırışlarının yuxarı həddi
MAKS_DUZELIS = 2
# Təhlükəsizlik filtri sorğunu səhvən rədd etsə, API onu özü başqa modelə yönləndirsin
FALLBACK_MODELLERI = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
_istemci = None


class AgentXetasi(Exception):
    """Agent nəticə verə bilmədi. Mətni jurnala yazılır, vətəndaşa göstərilmir."""


@dataclass
class Netice:
    """Bir agentin işi: qərarı və jurnal üçün məlumat."""
    cixis: dict = None
    faktlar: list = field(default_factory=list)   # bazadan tapılanlar, oxunaqlı cümlələr
    aletler: list = field(default_factory=list)   # [{"ad", "giris"}]
    xam: list = field(default_factory=list)       # [(ad, giris, nəticə)]: yoxlama üçün, jurnala yazılmır
    model: str = None
    giris_token: int = 0
    cixis_token: int = 0


def istemci():
    global _istemci
    if _istemci is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise AgentXetasi("ANTHROPIC_API_KEY mühit dəyişəni təyin olunmayıb")
        _istemci = anthropic.Anthropic(timeout=90.0)
    return _istemci


# ------------------------------------------------------------------ alətlər: (nəticə, jurnal üçün fakt)

def _find_street(indi, metn):
    k = sirket.find_street(metn)
    if not k:
        return {"tapildi": False}, f"Küçə tapılmadı: “{metn[:80]}”"
    return {"tapildi": True, **k}, f"{k['ad']}, {k['rayon']} rayonu"


def _categories(indi):
    r = sirket.categories()
    return r, f"{len(r)} müraciət növü oxundu"


def _departments(indi):
    r = [{k: s[k] for k in ("id", "ad", "tesvir", "sla_yuksek_saat", "sla_orta_saat", "sla_asagi_saat")}
         for s in sirket.departments()]
    return r, f"{len(r)} şöbə oxundu"


def _urgency_rules(indi):
    r = sirket.urgency_rules()
    return r, f"{len(r)} təcililik qaydası oxundu"


def _planned_works_at(indi, street_id):
    r = sirket.planned_works_at(street_id, indi)
    if not r:
        return [], "Küçədə planlı iş yoxdur"
    return ([{"id": p["id"], "nov": p["nov"], "baslama": p["baslama"], "bitme": p["bitme"], "izah": p["izah"]} for p in r],
            "Küçədə planlı iş: " + "; ".join(f"{p['nov']}, bitir {baza.tarix(p['bitme'])}" for p in r))


def _similar_open_complaints(indi, street_id, category):
    r = sirket.similar_open_complaints(street_id, category, 48, indi)
    if not r:
        return [], f"Son 48 saatda oxşar açıq müraciət yoxdur ({category})"
    esas = esas_muraciet(r)
    return ([{"id": m["id"], "nomre": m["tracking_no"], "tarix": m["created_at"], "status": m["status"],
              "metn": baza.maskala(m["text"]), "esas": m["id"] == esas["id"]} for m in r],
            f"Son 48 saatda {len(r)} oxşar açıq müraciət: " + ", ".join(m["tracking_no"] for m in r))


def esas_muraciet(oxsarlar):
    """Birləşdirmə üçün əsas müraciət: başqasına birləşdirilməmiş ən köhnəsi, yoxdursa sadəcə ən köhnəsi."""
    return next((m for m in oxsarlar if not m["duplicate_of"]), oxsarlar[0])


def _response_template(indi, nov):
    return {"metn": sirket.response_template(nov)}, f"Cavab şablonu: {nov}"


def _sxem(**saheler):
    return {"type": "object", "properties": saheler, "required": list(saheler), "additionalProperties": False}


METN, TAM, MENTIQI = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
BOS = {"type": "null"}
SABLONLAR = ["qəza", "planlı_iş", "təkrar", "qəbul"]

ALETLER = {
    "find_street": (_find_street, "Mətndə adı keçən küçəni və rayonunu bazada tapır.", _sxem(metn=METN)),
    "categories": (_categories, "Bütün müraciət növlərini qaytarır.", _sxem()),
    "departments": (_departments, "Müraciət qəbul edən şöbələri və icra müddətlərini qaytarır.", _sxem()),
    "urgency_rules": (_urgency_rules, "Təcililik qaydalarını qaytarır.", _sxem()),
    "planned_works_at": (_planned_works_at, "Küçədə hazırda gedən planlı işləri qaytarır.", _sxem(street_id=TAM)),
    "similar_open_complaints": (_similar_open_complaints, "Son 48 saatda eyni küçədən eyni növdə açıq müraciətləri qaytarır.",
                                _sxem(street_id=TAM, category=METN)),
    "response_template": (_response_template, "Cavab şablonunu qaytarır.", _sxem(nov={"type": "string", "enum": SABLONLAR})),
}


# ------------------------------------------------------------------ ümumi dövrə

def _cagir(**parametrler):
    """Bir API çağırışı. SDK müvəqqəti xətalarda özü təkrar cəhd edir."""
    model = os.environ.get("ANTHROPIC_MODEL")
    if not model:
        raise AgentXetasi("ANTHROPIC_MODEL mühit dəyişəni təyin olunmayıb")
    if model in FALLBACK_MODELLERI:
        parametrler |= {"fallbacks": "default", "betas": ["server-side-fallback-2026-07-01"]}
    try:
        return istemci().beta.messages.create(model=model, max_tokens=16000, **parametrler)
    except anthropic.AuthenticationError as e:
        raise AgentXetasi("API açarı qəbul edilmədi (401)") from e
    except anthropic.PermissionDeniedError as e:
        raise AgentXetasi("API açarının bu modelə icazəsi yoxdur (403)") from e
    except anthropic.NotFoundError as e:
        raise AgentXetasi(f"Model tapılmadı: {model}") from e
    except anthropic.RateLimitError as e:
        raise AgentXetasi("API limiti dolub (429)") from e
    except anthropic.APIStatusError as e:
        raise AgentXetasi(f"API xətası ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AgentXetasi("API-yə qoşulmaq alınmadı") from e


def _isle(n, prompt, menbe, sxem, giris, yoxla, indi, effort="low"):
    """Agenti işlədir və n-i doldurur. yoxla(cixis) səhvin izahını, hər şey düzdürsə None qaytarır.

    menbe: ALETLER-dəki alət adları və ya {ad: (funksiya, izah, sxem)}.
    """
    if not isinstance(menbe, dict):
        menbe = {ad: ALETLER[ad] for ad in menbe}
    sistem = (baza.KOK / "prompts" / f"{prompt}.md").read_text(encoding="utf-8")
    aletler = [{"name": ad, "description": izah, "strict": True, "input_schema": giris_sxemi} for ad, (_, izah, giris_sxemi) in menbe.items()]
    mesajlar = [{"role": "user", "content": json.dumps(giris, ensure_ascii=False, indent=1)}]
    duzelis = 0
    for _ in range(MAKS_ADDIM):
        cavab = _cagir(system=sistem, tools=aletler, messages=mesajlar, cache_control={"type": "ephemeral"},
                       output_config={"effort": effort, "format": {"type": "json_schema", "schema": sxem}})
        n.model = cavab.model
        u = cavab.usage
        n.giris_token += u.input_tokens + (u.cache_creation_input_tokens or 0) + (u.cache_read_input_tokens or 0)
        n.cixis_token += u.output_tokens
        mesajlar.append({"role": "assistant", "content": cavab.content})

        if cavab.stop_reason == "tool_use":
            neticeler = []
            for blok in cavab.content:
                if blok.type != "tool_use":
                    continue
                cixis = {"type": "tool_result", "tool_use_id": blok.id}
                try:
                    if blok.name not in menbe:
                        raise ValueError(f"belə alət yoxdur: {blok.name}")
                    netice, fakt = menbe[blok.name][0](indi, **blok.input)
                    n.aletler.append({"ad": blok.name, "giris": blok.input})
                    n.xam.append((blok.name, blok.input, netice))
                    if fakt not in n.faktlar:
                        n.faktlar.append(fakt)
                    cixis["content"] = json.dumps(netice, ensure_ascii=False)
                except (TypeError, ValueError) as e:
                    cixis |= {"content": f"Xəta: {e}", "is_error": True}
                neticeler.append(cixis)
            mesajlar.append({"role": "user", "content": neticeler})
            continue
        if cavab.stop_reason != "end_turn":
            raise AgentXetasi(f"Model cavabı yarımçıq qaldı: {cavab.stop_reason}")

        metn = "".join(b.text for b in cavab.content if b.type == "text")
        try:
            cixis = json.loads(metn)
            sehv = yoxla(cixis)
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            sehv = f"Cavab JSON formatına uyğun deyil: {e!r}"
        if sehv is None:
            n.cixis = cixis
            return n
        if duzelis == MAKS_DUZELIS:
            raise AgentXetasi(f"Agentin cavabı yoxlamadan keçmədi: {sehv}")
        duzelis += 1
        mesajlar.append({"role": "user", "content": f"Cavab yoxlamadan keçmədi: {sehv} Düzəlt və tam JSON-u yenidən ver."})
    raise AgentXetasi("Agent addım həddini keçdi")


# ------------------------------------------------------------------ agentlər

def qebul(n, metn, unvan_elave, indi):
    def yoxla(c):
        tapilan = {netice["id"] for ad, _, netice in n.xam if netice.get("tapildi")}
        if not n.xam:
            return "find_street aləti çağırılmayıb."
        if c["kuce_id"] is None:
            return None if (c["sual"] or "").startswith("Ünvanı dəqiqləşdirin") else "sual “Ünvanı dəqiqləşdirin” ilə başlamalıdır."
        return None if c["kuce_id"] in tapilan else "kuce_id find_street nəticəsində yoxdur."

    return _isle(n, "qebul", ["find_street"],
                 _sxem(kuce_id={"anyOf": [TAM, BOS]}, sual={"anyOf": [METN, BOS]}, tehluke=MENTIQI, sebeb=METN),
                 {"muraciet": metn, "deqiqlesdirilmis_unvan": unvan_elave}, yoxla, indi)


def tesnifat(n, metn, indi):
    kat = {k["kod"]: k for k in sirket.categories()}

    def yoxla(c):
        if c["sobe_id"] != kat[c["kateqoriya"]]["sobe_id"]:
            return f"{c['kateqoriya']} kateqoriyasının şöbəsi {kat[c['kateqoriya']]['sobe_id']}-dir."

    return _isle(n, "tesnifat", ["categories", "departments"],
                 _sxem(kateqoriya={"type": "string", "enum": list(kat)}, sobe_id=TAM,
                       tecililik={"type": "string", "enum": TECILILIK}, sebeb=METN),
                 {"muraciet": metn}, yoxla, indi)


def yoxlayici(n, metn, kuce, tesnifat_qerari, indi):
    kat = {k["kod"]: k for k in sirket.categories()}
    qayda_idleri = {q["id"] for q in sirket.urgency_rules()}

    def yoxla(c):
        cagirilib = {ad for ad, _, _ in n.xam}
        if "urgency_rules" not in cagirilib:
            return "urgency_rules aləti çağırılmayıb."
        planli = next((r for ad, g, r in n.xam if ad == "planned_works_at" and g["street_id"] == kuce["id"]), None)
        oxsar = next((r for ad, g, r in n.xam if ad == "similar_open_complaints" and g["street_id"] == kuce["id"]
                      and g["category"] == c["kateqoriya"]), None)
        if planli is None:
            return f"planned_works_at aləti {kuce['id']} id-li küçə üçün çağırılmayıb."
        if oxsar is None:
            return f"similar_open_complaints aləti {kuce['id']} və {c['kateqoriya']} üçün çağırılmayıb."
        if c["planli_is_id"] is not None and c["planli_is_id"] not in {p["id"] for p in planli}:
            return "planli_is_id alətin nəticəsində yoxdur."
        esas = next((m["id"] for m in oxsar if m["esas"]), None)
        if c["esas_muraciet_id"] != esas:
            return f"esas_muraciet_id {esas} olmalıdır (oxşar müraciətlərdə əsas işarəli olan)." if esas else "Oxşar müraciət yoxdur, esas_muraciet_id null olmalıdır."
        if not set(c["qaydalar"]) <= qayda_idleri:
            return "qaydalar siyahısında olmayan id var."
        if c["kateqoriya"] in QEZA_NOVLERI and c["tecililik"] != "yüksək":
            return "Bu növ qəza sayılır, təcililik yüksək olmalıdır."
        if PUL_TELEBI.search(metn) and not c["pul_telebi"]:
            return "Mətndə pul tələbindən danışılır, pul_telebi true olmalıdır."
        if c["pul_telebi"] and c["tecililik"] != "yüksək":
            return "Pul tələbi olan müraciətdə təcililik yüksək olmalıdır."
        if len(oxsar) >= 2 and c["planli_is_id"] is None:
            en_azi = min(TECILILIK.index(tesnifat_qerari["tecililik"]) + 1, 2)
            if TECILILIK.index(c["tecililik"]) < en_azi:
                return f"2 və daha çox oxşar müraciət var, təcililik azı {TECILILIK[en_azi]} olmalıdır."
        eynidir = c["kateqoriya"] == tesnifat_qerari["kateqoriya"] and c["tecililik"] == tesnifat_qerari["tecililik"]
        if c["raziyam"] != eynidir:
            return "raziyam sahəsi qərara uyğun deyil: kateqoriya və təcililik dəyişməyibsə true, dəyişibsə false olmalıdır."

    return _isle(n, "yoxlayici", ["urgency_rules", "planned_works_at", "similar_open_complaints"],
                 _sxem(raziyam=MENTIQI, kateqoriya={"type": "string", "enum": list(kat)},
                       tecililik={"type": "string", "enum": TECILILIK}, qaydalar={"type": "array", "items": TAM},
                       planli_is_id={"anyOf": [TAM, BOS]}, esas_muraciet_id={"anyOf": [TAM, BOS]}, pul_telebi=MENTIQI, sebeb=METN),
                 {"muraciet": metn, "kuce": {"id": kuce["id"], "ad": kuce["ad"], "rayon": kuce["rayon"]},
                  "tesnifat": {k: tesnifat_qerari[k] for k in ("kateqoriya", "tecililik", "sebeb")},
                  "indi": indi.isoformat(timespec="minutes")}, yoxla, indi, effort="medium")


def cavab(n, faktlar, indi):
    """faktlar: nomre, sobe, son_tarix, qeza, problem, planli_is, esas_nomre, qeza_protokolu."""
    gozlenen = sablon_novu(faktlar)
    mecburi = [faktlar["nomre"], faktlar["sobe"], faktlar["son_tarix"]]
    if faktlar["qeza"]:
        mecburi.append(QEZA_XETTI)
    if faktlar["planli_is"]:
        mecburi.append(faktlar["planli_is"]["bitme"])
    if faktlar["esas_nomre"]:
        mecburi.append(faktlar["esas_nomre"])

    def yoxla(c):
        m = c["cavab"]
        if c["sablon"] != gozlenen or not any(g["nov"] == gozlenen for _, g, _ in n.xam):
            return f"Bu hal üçün “{gozlenen}” şablonu response_template ilə götürülməlidir."
        if not m.startswith("Hörmətli {ad}!"):
            return "Cavab “Hörmətli {ad}!” ilə başlamalıdır."
        if re.search(r"[{}]", m.replace("{ad}", "")):
            return "Cavabda doldurulmamış yer qalıb."
        if "briqada" in m.lower():
            return "Sistem briqadaya xəbər göndərmir, briqada barədə yazma."
        catmayan = [x for x in mecburi if x not in m]
        if catmayan:
            return "Cavabda hərfi-hərfinə olmalıdır: " + "; ".join(catmayan)
        icazeli = re.sub(r"\D", "", sirket.response_template("qəza"))
        for nomre in re.findall(r"\b0\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}\b", m):
            if re.sub(r"\D", "", nomre) != icazeli:
                return f"Faktlarda olmayan telefon nömrəsi: {nomre}"

    return _isle(n, "cavab", ["response_template"], _sxem(sablon={"type": "string", "enum": SABLONLAR}, cavab=METN, sebeb=METN),
                 faktlar, yoxla, indi)


def sablon_novu(f):
    return "qəza" if f["qeza"] else "planlı_iş" if f["planli_is"] else "təkrar" if f["esas_nomre"] else "qəbul"


def ehtiyat_cavab(f):
    """Cavab agenti işləməsə: yalnız bazadakı faktlardan sadə mətn."""
    m = "Hörmətli {ad}! " + (f"{QEZA_XETTI} Təhlükəli yerə yaxınlaşmayın. " if f["qeza"] else "")
    m += f"Müraciətiniz qəbul olundu. İzləmə nömrəsi: {f['nomre']}. Müraciətinizə {f['sobe']} şöbəsi ən gec {f['son_tarix']} tarixinədək baxacaq."
    if f["planli_is"]:
        m += f" Ünvanınızda planlı iş aparılır: {f['planli_is']['nov']}. Bu iş {f['planli_is']['bitme']} tarixində başa çatacaq."
    if f["esas_nomre"]:
        m += f" Bu problem barədə artıq müraciət var ({f['esas_nomre']}), müraciətiniz ona birləşdirildi."
    return m
