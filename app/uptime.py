"""Cliente da API v2 do UptimeRobot (https://api.uptimerobot.com/v2).

A chave principal vai no corpo do POST (nunca na URL, nunca em log nem em mensagem de erro).
Limite do plano grátis: 10 chamadas por minuto. O cliente espera sozinho quando a janela enche.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import deque
from typing import Any
from urllib.parse import urlsplit

import httpx

log = logging.getLogger("uptimerobot-mcp")

BASE = "https://api.uptimerobot.com/v2"

STATUS = {0: "pausado", 1: "ainda não checado", 2: "no ar", 8: "parece fora do ar", 9: "fora do ar"}
TIPO = {1: "HTTP(s)", 2: "palavra-chave", 3: "ping", 4: "porta", 5: "heartbeat"}
CONTATO_TIPO = {1: "SMS", 2: "e-mail", 3: "Twitter", 4: "webhook", 5: "Pushbullet", 6: "Zapier", 7: "Pro SMS",
                9: "Slack", 10: "Voz", 11: "Telegram", 12: "Discord", 14: "Google Chat", 15: "Teams"}
CONTATO_STATUS = {0: "não ativado", 1: "pausado", 2: "ativo"}


class ErroUptime(Exception):
    """Mensagem já segura para mostrar (sem chave, sem corpo cru)."""


def normalizar_url(entrada: str) -> str:
    """'studio.exemplo.com.br' -> 'https://studio.exemplo.com.br'. Rejeita o que não é site público."""
    u = (entrada or "").strip()
    if not u or re.search(r"\s", u):
        raise ErroUptime(f"Endereço inválido: '{entrada}'.")
    if "://" not in u:
        u = "https://" + u
    partes = urlsplit(u)
    if partes.scheme not in ("http", "https") or not partes.hostname or "." not in partes.hostname:
        raise ErroUptime(f"Endereço inválido: '{entrada}'. Use algo como https://meusite.com.br.")
    if partes.username or partes.password:
        raise ErroUptime("Não coloque usuário e senha na URL do monitor.")
    return u


def chave_url(url: str) -> str:
    """Forma comparável de uma URL (sem esquema, sem barra final, minúscula)."""
    p = urlsplit(url if "://" in url else "https://" + url)
    return ((p.hostname or "") + (f":{p.port}" if p.port else "") + (p.path or "").rstrip("/")
            + (f"?{p.query}" if p.query else "")).lower()


class UptimeRobot:
    def __init__(self, api_key: str, base: str = BASE, limite_por_min: int = 10,
                 transport: httpx.AsyncBaseTransport | None = None):
        self._key = api_key
        self._http = httpx.AsyncClient(base_url=base, timeout=30.0, transport=transport,
                                       headers={"Accept": "application/json", "Cache-Control": "no-cache"})
        self._limite = limite_por_min
        self._chamadas: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def fechar(self) -> None:
        await self._http.aclose()

    async def _vaga(self) -> None:
        async with self._lock:
            while True:
                agora = time.monotonic()
                while self._chamadas and agora - self._chamadas[0] >= 60:
                    self._chamadas.popleft()
                if len(self._chamadas) < self._limite:
                    self._chamadas.append(agora)
                    return
                await asyncio.sleep(max(0.2, 60 - (agora - self._chamadas[0]) + 0.2))

    def _limpo(self, texto: str) -> str:
        return str(texto).replace(self._key, "••••") if self._key else str(texto)

    async def chamar(self, metodo: str, **params: Any) -> dict:
        corpo = {"api_key": self._key, "format": "json",
                 **{k: str(v) for k, v in params.items() if v not in (None, "")}}
        r = None
        for tentativa in range(2):
            await self._vaga()
            try:
                r = await self._http.post(f"/{metodo}", data=corpo)
            except httpx.HTTPError as e:
                raise ErroUptime(f"Não consegui falar com o UptimeRobot ({type(e).__name__}).") from None
            if r.status_code == 429 and tentativa == 0:
                log.info("429 do UptimeRobot; esperando 61 s")
                await asyncio.sleep(61)
                continue
            break
        assert r is not None
        if r.status_code == 429:
            raise ErroUptime("Limite de chamadas do UptimeRobot atingido (10/min no plano grátis). Espere um minuto.")
        try:
            dados = r.json()
        except ValueError:
            raise ErroUptime(f"Resposta inesperada do UptimeRobot (HTTP {r.status_code}).") from None
        if not isinstance(dados, dict):
            raise ErroUptime("Resposta inesperada do UptimeRobot.")
        if dados.get("stat") == "fail":
            e = dados.get("error") or {}
            tipo, msg = str(e.get("type") or "erro"), self._limpo(e.get("message") or "")
            dica = ""
            if tipo in ("invalid_parameter", "api_key_not_found") and "api_key" in (msg + tipo).lower():
                dica = " Confira a chave principal em Integrations & API no UptimeRobot."
            raise ErroUptime(f"O UptimeRobot recusou ({metodo}): {tipo} {msg}".strip() + dica)
        if r.status_code >= 400:
            raise ErroUptime(f"O UptimeRobot respondeu HTTP {r.status_code} em {metodo}.")
        return dados

    # ------------------------------------------------------------ atalhos

    async def conta(self) -> dict:
        return (await self.chamar("getAccountDetails")).get("account") or {}

    async def monitores(self, limite_total: int = 500, **filtros: Any) -> list[dict]:
        saida: list[dict] = []
        offset = 0
        while len(saida) < limite_total:
            d = await self.chamar("getMonitors", offset=offset, limit=50, **filtros)
            itens = [m for m in d.get("monitors") or [] if isinstance(m, dict)]
            saida.extend(itens)
            total = int((d.get("pagination") or {}).get("total") or 0)
            offset += 50
            if not itens or offset >= total:
                break
        return saida[:limite_total]

    async def contatos_alerta(self) -> list[dict]:
        d = await self.chamar("getAlertContacts", limit=50)
        return [c for c in d.get("alert_contacts") or [] if isinstance(c, dict)]

    async def novo_monitor(self, nome: str, url: str, intervalo_s: int, contatos: str = "") -> dict:
        d = await self.chamar("newMonitor", type=1, friendly_name=nome, url=url, interval=intervalo_s,
                              alert_contacts=contatos)
        return d.get("monitor") or {}

    async def editar(self, monitor_id: str, **campos: Any) -> dict:
        d = await self.chamar("editMonitor", id=monitor_id, **campos)
        return d.get("monitor") or {}

    async def apagar(self, monitor_id: str) -> dict:
        d = await self.chamar("deleteMonitor", id=monitor_id)
        return d.get("monitor") or {}
