"""Yenişəhər Xidmətləri Mərkəzi: vətəndaş forması, izləmə səhifəsi və əməkdaş lövhəsi."""
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import analiz, axin, baza
from app.baza import sirket

QOVLUQ = Path(__file__).resolve().parent
STATUSLAR = ["Yeni", "İcrada", "Gözləmədə"]


@asynccontextmanager
async def omur(app):
    axin.yarimciqlari_davam_etdir()
    yield


app = FastAPI(title="Yenişəhər Xidmətləri Mərkəzi", docs_url=None, redoc_url=None, openapi_url=None, lifespan=omur)
app.mount("/static", StaticFiles(directory=QOVLUQ / "static"), name="static")
sablon = Jinja2Templates(directory=QOVLUQ / "templates")
sablon.env.filters["tarix"] = baza.tarix


@app.get("/")
def ana_sehife():
    return RedirectResponse("/muraciet")


# ------------------------------------------------------------------ vətəndaş

def forma_goster(request, deyerler=None, xetalar=None):
    return sablon.TemplateResponse(request, "muraciet.html", {"d": deyerler or {}, "xetalar": xetalar or {}},
                                   status_code=422 if xetalar else 200)


@app.get("/muraciet")
def muraciet_formasi(request: Request):
    return forma_goster(request)


@app.post("/muraciet")
def muraciet_gonder(request: Request, ad_soyad: str = Form(""), telefon: str = Form(""), metn: str = Form("")):
    d = {"ad_soyad": " ".join(ad_soyad.split()), "telefon": telefon.strip(), "metn": metn.strip()}
    telefon = baza.telefon_formati(d["telefon"])
    xetalar = {}
    if not 3 <= len(d["ad_soyad"]) <= 100:
        xetalar["ad_soyad"] = "Ad və soyadınızı yazın."
    if not telefon:
        xetalar["telefon"] = "Nömrəni belə yazın: 050 123 45 67."
    if not 5 <= len(d["metn"]) <= 2000:
        xetalar["metn"] = "Problemi 5–2000 simvolla təsvir edin."
    if xetalar:
        return forma_goster(request, d, xetalar)
    nomre, kod = baza.novbeye_yaz(d["ad_soyad"], telefon, d["metn"])
    axin.basla(nomre)
    return RedirectResponse(izle_linki(nomre, kod), status_code=303)


def izle_linki(nomre, kod):
    return f"/izle/{nomre}?kod={kod}"


def izle_melumati(nomre, kod, unvan_xetasi=None):
    """Nömrələr ardıcıldır, ona görə ad, cavab, icraçı və ünvan yalnız gizli kodla göstərilir."""
    novbe = baza.novbe_tap(nomre)
    if not novbe:
        raise HTTPException(404, "Müraciət tapılmadı")
    sahib = secrets.compare_digest(kod.encode(), novbe["kod"].encode())
    loglar = {x["agent"]: x for x in baza.loglar(nomre, novbe["cehd"])}
    if "Cavab" in loglar and "Qəbul" not in loglar:  # server yenidən başlayıb, ilk addımlar əvvəlki cəhddədir
        loglar = {x["agent"]: x for x in baza.loglar(nomre)}
    addimlar = []
    for agent in axin.AGENTLER:
        x = loglar.get(agent, {"veziyyet": "gözləyir", "qisa": None})
        veziyyet, qisa = x["veziyyet"], x["qisa"]
        if agent == "Qəbul" and veziyyet == "bitdi" and not sahib:
            qisa = "Küçə tapıldı"
        if agent == "Cavab" and novbe["veziyyet"] == "hazır":  # agent alınmasa da hazır mətn göstərilir
            veziyyet, qisa = "bitdi", "Rəsmi cavab hazırdır"
        if agent == "Analiz" and not (sahib and veziyyet == "bitdi"):
            qisa = {"bitdi": "Müraciət baza ilə tutuşduruldu", "xəta": "Tamamlanmadı, müraciətinizə təsir etmir"}.get(veziyyet)
        addimlar.append({"agent": agent, "veziyyet": veziyyet, "qisa": qisa})
    # Cavab hazır olandan sonra da analiz bitənə qədər səhifə yenilənir
    davam = novbe["veziyyet"] == "işlənir" or (novbe["veziyyet"] == "hazır" and novbe["analiz"] == "gözləyir")
    return {"n": novbe, "davam": davam, "sahib": sahib, "addimlar": addimlar, "unvan_xetasi": unvan_xetasi,
            "m": baza.muraciet_tap(nomre) if novbe["veziyyet"] == "hazır" else None,
            "cavab": (novbe["cavab"] or "").replace("{ad}", novbe["ad_soyad"]) if sahib else None}


@app.get("/izle/{nomre}")
def izle(request: Request, nomre: str, kod: str = ""):
    return sablon.TemplateResponse(request, "izle.html", izle_melumati(nomre, kod), headers={"Cache-Control": "no-store"})


@app.get("/izle/{nomre}/addimlar")
def izle_addimlar(request: Request, nomre: str, kod: str = ""):
    return sablon.TemplateResponse(request, "addimlar.html", izle_melumati(nomre, kod), headers={"Cache-Control": "no-store"})


def sahibi_yoxla(nomre, kod):
    novbe = baza.novbe_tap(nomre)
    if not novbe or not secrets.compare_digest(kod.encode(), novbe["kod"].encode()):
        raise HTTPException(404, "Müraciət tapılmadı")


@app.post("/izle/{nomre}/unvan")
def unvan_gonder(request: Request, nomre: str, kod: str = Form(""), unvan: str = Form("")):
    sahibi_yoxla(nomre, kod)
    unvan = " ".join(unvan.split())
    if not 3 <= len(unvan) <= 200:
        return sablon.TemplateResponse(request, "izle.html", izle_melumati(nomre, kod, "Küçənin adını yazın, məsələn: Çinar küçəsi, 14."),
                                       status_code=422)
    if baza.yeniden_basla(nomre, "ünvan", unvan):
        axin.basla(nomre)
    return RedirectResponse(izle_linki(nomre, kod), status_code=303)


@app.post("/izle/{nomre}/yeniden")
def yeniden_cehd(nomre: str, kod: str = Form("")):
    sahibi_yoxla(nomre, kod)
    if baza.yeniden_basla(nomre, "xəta"):
        axin.basla(nomre)
    return RedirectResponse(izle_linki(nomre, kod), status_code=303)


# ------------------------------------------------------------------ əməkdaş

def emekdas(giris: HTTPBasicCredentials | None = Depends(HTTPBasic(auto_error=False, realm="Lovhe"))):
    """Lövhəni LOVHE_PAROL ilə qoruyur. Parol yazılmayıbsa, False: lövhə açılır, amma gizli tapıntılar göstərilmir."""
    parol = baza.lovhe_parolu()
    if not parol:
        if os.environ.get("RENDER"):  # Render bu dəyişəni özü təyin edir: internetdə lövhə parolsuz açılmasın
            raise HTTPException(503, "Lövhə bağlıdır: LOVHE_PAROL mühit dəyişəni təyin olunmayıb")
        return False
    if giris is None or not secrets.compare_digest(giris.password.encode(), parol.encode()):
        raise HTTPException(401, "Parol lazımdır", headers={"WWW-Authenticate": 'Basic realm="Lovhe"'})
    return True


def gorunen(tapintilar, parolla):
    """Parolsuz lövhədə maliyyə və etik tapıntılar, həmçinin agentin sərbəst mətni göstərilmir."""
    if parolla:
        return tapintilar
    return [{k: t[k] for k in ("nov", "subut", "risk")} for t in tapintilar if t["nov"] not in analiz.GIZLI_NOVLER]


@app.get("/lovhe")
def lovhe(request: Request, parolla: bool = Depends(emekdas)):
    analizler = {nomre: gorunen(t, parolla) for nomre, t in baza.analizler().items()}
    indi = baza.simdi().isoformat(timespec="minutes")
    sobeler = {s["ad"]: {"id": s["id"], "ad": s["ad"], "say": 0, "gecikib": 0, "statuslar": {st: [] for st in STATUSLAR}}
               for s in sirket.departments()}
    muracietler = sirket.board()
    for m in muracietler:
        m["gecikib"] = m["deadline"] < indi
        m["tapinti"] = len(analizler.get(m["tracking_no"], []))
        s = sobeler[m["sobe"]]
        s["say"] += 1
        s["gecikib"] += m["gecikib"]
        s["statuslar"][m["status"]].append(m)
    return sablon.TemplateResponse(request, "lovhe.html", {
        "sobeler": list(sobeler.values()), "cemi": len(muracietler),
        "gecikib": sum(m["gecikib"] for m in muracietler), "indi": indi, "parolla": parolla,
    }, headers={"Cache-Control": "no-store"})


@app.get("/lovhe/{nomre}")
def jurnal(request: Request, nomre: str, parolla: bool = Depends(emekdas)):
    m = baza.muraciet_tap(nomre)
    if not m:
        raise HTTPException(404, "Müraciət tapılmadı")
    novbe, tapintilar = baza.novbe_tap(nomre), baza.analizler(nomre).get(nomre)
    loglar = baza.loglar(nomre)
    if not parolla:
        for x in loglar:
            if x["agent"] == "Analiz":  # gizli tapıntının olması belə bilinməsin
                x |= {"qerar": "Təfərrüatlar üçün lövhə parolu lazımdır", "sebeb": None, "faktlar": []}
    return sablon.TemplateResponse(request, "jurnal.html", {
        "m": m, "loglar": loglar, "parolla": parolla, "analiz": novbe and novbe["analiz"],
        "tapintilar": None if tapintilar is None else gorunen(tapintilar, parolla), "hadiseler": baza.hadiseler(m["id"]),
        "gecikib": m["status"] != "Bağlandı" and m["deadline"] < baza.simdi().isoformat(timespec="minutes")},
        headers={"Cache-Control": "no-store"})
