<p align="center"><img src="docs/images/banner.svg" alt="uptimerobot-mcp" width="100%"></p>

<p align="center">
  <a href="https://github.com/RicardovSantos/uptimerobot-mcp/actions/workflows/ci.yml"><img src="https://github.com/RicardovSantos/uptimerobot-mcp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776ab" alt="Python 3.12">
  <img src="https://img.shields.io/badge/licen%C3%A7a-MIT-green" alt="MIT">
</p>

Servidor [MCP](https://modelcontextprotocol.io) para o Claude (ou qualquer cliente MCP) vigiar sites pelo [UptimeRobot](https://uptimerobot.com), inclusive no plano grátis: listar monitores, ver quedas e % no ar, criar, pausar, retomar e editar. **Apagar é em duas etapas**, com prévia e confirmação explícita.

<p align="center"><img src="docs/images/fluxo-confirmacao.svg" alt="Da pergunta à ação no UptimeRobot" width="90%"></p>

## Por que eu fiz este MCP

| Problema | Solução |
|---|---|
| Eu precisava saber quando um site da empresa ou de um cliente sai do ar, sem conferir um por um. | Monitores criados em lote pela conversa, ligados aos contatos de alerta. Apagar exige prévia e confirmação. |

## Ferramentas

| Ferramenta | O que faz |
|---|---|
| `testar_conexao` | Confere a chave e mostra a conta (limite, no ar, fora do ar, pausados) |
| `listar_monitores` | Lista com situação, intervalo e % no ar em 30 dias; filtros por situação e busca |
| `ver_monitor` | Detalhe: 24h/7d/30d, SSL, últimos eventos, tempos de resposta |
| `contatos_de_alerta` | Quem recebe o aviso e se está ativo |
| `criar_monitores` | Um monitor HTTP por site (máx. 6 por chamada), ligado aos contatos ativos; pula duplicados |
| `pausar_monitor` / `retomar_monitor` | Para e volta a monitorar |
| `editar_monitor` | Nome, URL e intervalo |
| `preparar_apagar` → `confirmar_acao` | Apagar, só com prévia e OK explícito |
| `acoes_pendentes`, `cancelar_acao`, `historico_acoes` | Controle e auditoria |

## Começando

```bash
git clone https://github.com/RicardovSantos/uptimerobot-mcp
cd uptimerobot-mcp
cp .env.example .env        # preencha as duas chaves (veja abaixo)
docker compose up --build   # ou: pip install -r requirements.txt && python -m app.server
```

Endpoint: `http://127.0.0.1:8000/<MCP_SECRET>/mcp`. Para expor na internet, coloque um proxy reverso com HTTPS na frente. No Claude: *Configurações → Conectores → Adicionar conector personalizado*. Clientes que enviam cabeçalho também podem usar `Authorization: Bearer <MCP_SECRET>`.

### Variáveis de ambiente

| Variável | Obrigatória | Onde obter / para quê |
|---|---|---|
| `UPTIMEROBOT_API_KEY` | **sim** | UptimeRobot → *My Settings → Integrations & API → Main API Key*. Guarde no painel de segredos do host, **nunca** no repositório |
| `MCP_SECRET` | **sim** | Segredo do endpoint, mínimo 24 caracteres. Gere com `python -c "import secrets;print(secrets.token_urlsafe(32))"`. Sem ele o servidor não sobe |
| `AUDITORIA_ARQUIVO` | não | Padrão `/data/auditoria.jsonl`. Monte `/data` como volume para manter a auditoria entre deploys |
| `VALIDADE_CONFIRMACAO_S` | não | Quanto tempo uma prévia vale (padrão 900 s) |
| `PORT` / `LOG_LEVEL` | não | Padrão `8000` / `INFO` |

No plano grátis o UptimeRobot aceita 10 chamadas por minuto; o cliente embutido tem um limitador que espera sozinho.

## Testes

```bash
pip install -r requirements.txt pytest
python -m pytest -q
```

Os testes usam transporte HTTP simulado, sem rede nem chave real. O CI roda testes e varredura de segredos (gitleaks) a cada push.

## Segurança e limitações

Veja [SECURITY.md](SECURITY.md). Em resumo: segredo obrigatório e comparado em tempo constante, 404 para qualquer caminho sem o segredo, chave da API mascarada em tudo e fora da URL, imagem sem root, apagar só com confirmação. Limitações assumidas: o segredo pode ir na URL (logs de proxy podem registrá-la), a proteção contra DNS rebinding do SDK está desligada, e não há TLS embutido.

## Licença

[MIT](LICENSE) · Ricardo Santos
