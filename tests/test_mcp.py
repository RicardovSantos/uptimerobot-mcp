"""Testes com uma API do UptimeRobot de mentira (httpx.MockTransport). Nada sai para a internet."""

import asyncio
import json
import os
import sys
from urllib.parse import parse_qs

import httpx
import pytest

CHAVE = "u9999999-aaaabbbbccccddddeeee1111"
SEGREDO = "segredo-de-teste-com-mais-de-24-chars"

os.environ["UPTIMEROBOT_API_KEY"] = CHAVE
os.environ["MCP_SECRET"] = SEGREDO
os.environ["AUDITORIA_ARQUIVO"] = "/tmp/mcp-uptimerobot-teste/auditoria.jsonl"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import server, uptime  # noqa: E402


class FalsaAPI:
    def __init__(self):
        self.monitores = [{"id": 1, "friendly_name": "Já existe", "url": "https://ja.existe.com.br", "type": 1,
                           "status": 2, "interval": 300, "custom_uptime_ratio": "99.98"}]
        self.contatos = [{"id": "100", "friendly_name": "Dono", "type": 2, "status": 2, "value": "alerta@exemplo.com"},
                         {"id": "200", "friendly_name": "Inativo", "type": 2, "status": 0, "value": "inativo@exemplo.com"}]
        self.chamadas = []
        self.proximo = 10

    def __call__(self, req: httpx.Request) -> httpx.Response:
        metodo = req.url.path.rsplit("/", 1)[-1]
        corpo = {k: v[0] for k, v in parse_qs(req.content.decode()).items()}
        self.chamadas.append((metodo, corpo))
        if corpo.get("api_key") != CHAVE:
            return httpx.Response(200, json={"stat": "fail", "error": {
                "type": "invalid_parameter", "message": f"api_key {corpo.get('api_key')} is invalid"}})
        if metodo == "getAccountDetails":
            return httpx.Response(200, json={"stat": "ok", "account": {
                "email": "dono@exemplo.com", "monitor_limit": 50, "monitor_interval": 5,
                "up_monitors": 1, "down_monitors": 0, "paused_monitors": 0}})
        if metodo == "getMonitors":
            ms = self.monitores
            if corpo.get("monitors"):
                ms = [m for m in ms if str(m["id"]) == corpo["monitors"]]
            return httpx.Response(200, json={"stat": "ok", "pagination": {"total": len(ms)}, "monitors": ms})
        if metodo == "getAlertContacts":
            return httpx.Response(200, json={"stat": "ok", "alert_contacts": self.contatos})
        if metodo == "newMonitor":
            self.proximo += 1
            self.monitores.append({"id": self.proximo, "friendly_name": corpo["friendly_name"], "url": corpo["url"],
                                   "type": 1, "status": 1, "interval": int(corpo["interval"])})
            return httpx.Response(200, json={"stat": "ok", "monitor": {"id": self.proximo, "status": 1}})
        if metodo == "editMonitor":
            return httpx.Response(200, json={"stat": "ok", "monitor": {"id": int(corpo["id"])}})
        if metodo == "deleteMonitor":
            self.monitores = [m for m in self.monitores if str(m["id"]) != corpo["id"]]
            return httpx.Response(200, json={"stat": "ok", "monitor": {"id": int(corpo["id"])}})
        return httpx.Response(404)


@pytest.fixture()
def api():
    falsa = FalsaAPI()
    server.ur = uptime.UptimeRobot(CHAVE, transport=httpx.MockTransport(falsa))
    server.pendencias._acoes.clear()
    return falsa


def rodar(coro):
    return asyncio.run(coro)


def test_conexao_ok_e_sem_vazar_chave(api):
    saida = rodar(server.testar_conexao())
    assert "dono@exemplo.com" in saida and CHAVE not in saida
    assert api.chamadas[0][1]["api_key"] == CHAVE  # a chave vai no corpo...


def test_chave_errada_nao_aparece_no_erro(api):
    server.ur = uptime.UptimeRobot("u1111111-errada", transport=httpx.MockTransport(api))
    saida = rodar(server.testar_conexao())
    assert saida.startswith("Erro:") and "u1111111-errada" not in saida


def test_criar_pula_duplicado_e_liga_so_contato_ativo(api):
    saida = json.loads(rodar(server.criar_monitores(
        ["ja.existe.com.br", "Novo Site | novo.com.br", "https://outro.com.br/"])))
    assert [c["url"] for c in saida["criados"]] == ["https://novo.com.br", "https://outro.com.br/"]
    assert saida["ja_existiam"][0]["id"] == "1"
    novos = [c for m, c in api.chamadas if m == "newMonitor"]
    assert len(novos) == 2
    assert all(c["alert_contacts"] == "100_0_0" and c["interval"] == "300" and c["type"] == "1" for c in novos)
    assert novos[0]["friendly_name"] == "Novo Site"


def test_criar_duas_vezes_nao_duplica(api):
    rodar(server.criar_monitores(["novo.com.br"]))
    segunda = json.loads(rodar(server.criar_monitores(["novo.com.br"])))
    assert segunda["criados"] == [] and len(segunda["ja_existiam"]) == 1


def test_criar_valida_antes_de_chamar_a_api(api):
    assert rodar(server.criar_monitores(["site.com.br", "isso não é url"])).startswith("Erro:")
    assert rodar(server.criar_monitores([f"s{i}.com.br" for i in range(7)])).startswith("Erro:")
    assert rodar(server.criar_monitores(["https://u:senha@site.com.br"])).startswith("Erro:")
    assert not [m for m, _ in api.chamadas if m == "newMonitor"]


def test_apagar_so_com_confirmacao_irreversivel(api):
    previa = rodar(server.preparar_apagar("1"))
    assert "PRÉVIA" in previa and "IRREVERSÍVEL" in previa
    codigo = previa.split("Código: ")[1].split()[0]
    assert "irreversível" in rodar(server.confirmar_acao(codigo))
    assert len(api.monitores) == 1  # nada apagado ainda
    assert "Feito" in rodar(server.confirmar_acao(codigo, confirmo_irreversivel=True))
    assert api.monitores == []
    assert "inválido" in rodar(server.confirmar_acao(codigo, confirmo_irreversivel=True))  # uso único


def test_id_invalido(api):
    assert rodar(server.pausar_monitor("1; drop")).startswith("Erro:")
    assert "pausado" in rodar(server.pausar_monitor("1"))
    assert api.chamadas[-1][1]["status"] == "0"


def test_limitador_espera_quando_enche(monkeypatch):
    relogio = [1000.0]
    esperas = []

    async def dormir(s):
        esperas.append(s)
        relogio[0] += s

    monkeypatch.setattr(uptime.time, "monotonic", lambda: relogio[0])
    monkeypatch.setattr(uptime.asyncio, "sleep", dormir)
    cli = uptime.UptimeRobot(CHAVE, limite_por_min=2,
                             transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"stat": "ok"})))

    async def tres():
        for _ in range(3):
            await cli.chamar("getAccountDetails")

    rodar(tres())
    assert len(esperas) == 1 and 59 < esperas[0] < 62


def test_chave_url():
    assert uptime.chave_url("https://Site.com.br/") == uptime.chave_url("site.com.br")


def test_app_http_fecha_sem_segredo():
    app = server.criar_app()

    async def pedir(caminho, cab=None):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            return (await c.get(caminho, headers=cab or {})).status_code

    assert rodar(pedir("/health")) == 200
    assert rodar(pedir("/mcp")) == 404
    assert rodar(pedir("/errado/mcp")) == 404
    assert rodar(pedir("/mcp", {"Authorization": "Bearer errado"})) == 404
