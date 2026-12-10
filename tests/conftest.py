import json
import os
import tempfile
from types import SimpleNamespace as NS

# Testlər öz müvəqqəti bazasında işləyir və real API-yə heç vaxt qoşulmur
_qovluq = tempfile.TemporaryDirectory()
os.environ |= {"YXM_DB": os.path.join(_qovluq.name, "test.db"), "YXM_INDI": "2026-12-10T20:30",
               "ANTHROPIC_API_KEY": "saxta", "ANTHROPIC_MODEL": "claude-opus-5-5"}

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import agentler, axin, baza  # noqa: E402
from app.main import app  # noqa: E402


class SaxtaClaude:
    """Hər agent üçün ssenari: alət çağırışları siyahısı, sonra JSON cavab(lar).

    Dəyər istisnadırsa atılır, funksiyadırsa son mesajlarla çağırılır.
    """
    def __init__(self):
        self.ssenari, self.sorgular = {}, []
        self.analiz_qur()
        self.beta = NS(messages=NS(create=self.create))

    def qur(self, agent, *addimlar):
        self.ssenari[agent] = list(addimlar)

    def analiz_qur(self, etik=None, uygunsuzluqlar=(), **deyis):
        """Analiz agenti: bütün alətləri çağırır və tapılan hər faktı olduğu kimi yazır."""
        alet = [(ad, {}) for ad in ("citizen_history", "overdue_complaints", "assets_on_street", "invoices", "weather_on")]
        if etik:
            alet.append(("ethics_reports", etik))

        def cavab(mesajlar):
            faktlar = []
            for m in mesajlar:
                for b in m["content"] if m["role"] == "user" and isinstance(m["content"], list) else []:
                    x = json.loads(b["content"]) if not b.get("is_error") else []
                    faktlar += x if isinstance(x, list) else []
            t = [{"fakt_id": f["fakt_id"], "risk": f["en_az_risk"], "izah": "İZAH", "tovsiye": "TÖVSİYƏ"} for f in faktlar]
            return {"tapintilar": t, "uygunsuzluqlar": list(uygunsuzluqlar),
                    "sebeb": "Tapıntı var." if t or uygunsuzluqlar else "Problem aşkar edilmədi."} | deyis
        self.qur("Analiz", alet, cavab, cavab, cavab)

    def create(self, **p):
        agent = p["system"].splitlines()[0].removeprefix("# ").split()[0]
        self.sorgular.append((agent, p))
        a = self.ssenari[agent].pop(0)
        if isinstance(a, Exception):
            raise a
        if callable(a):
            a = a(p["messages"]) if agent == "Analiz" else a(json.loads(p["messages"][0]["content"]))
        usage = NS(input_tokens=100, output_tokens=20, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        if isinstance(a, list):
            blok = [NS(type="tool_use", id=f"t{i}", name=ad, input=g) for i, (ad, g) in enumerate(a)]
            return NS(content=blok, stop_reason="tool_use", model="saxta-model", usage=usage)
        return NS(content=[NS(type="text", text=json.dumps(a, ensure_ascii=False))], stop_reason="end_turn", model="saxta-model", usage=usage)


@pytest.fixture
def claude(monkeypatch):
    c = SaxtaClaude()
    monkeypatch.setattr(agentler, "_istemci", c)
    monkeypatch.setattr(axin, "basla", axin._tehlukesiz)  # testdə arxa plan yox, ardıcıl
    monkeypatch.setattr(axin, "analiz_basla", axin._analiz_et)
    monkeypatch.setattr(baza, "lovhe_parolu", lambda: "")  # real .env-dəki parol testə təsir etməsin
    return c


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def temiz_baza():
    yield
    with baza.yazi() as con:
        for sql in ("DELETE FROM complaint_events WHERE complaint_id > 38037", "DELETE FROM complaints WHERE id > 38037",
                    "DELETE FROM citizens WHERE id > 25000", "DELETE FROM muraciet_novbesi", "DELETE FROM agent_log"):
            con.execute(sql)
