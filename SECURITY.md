# Segurança

## Modelo de ameaça (resumo)

O servidor tem acesso à conta do UptimeRobot via chave de API principal: lê e altera monitores (criar, pausar, editar, apagar só com confirmação).

| Risco | Defesa |
|---|---|
| Acesso sem credencial | `MCP_SECRET` com no mínimo 24 caracteres; sem ele (e sem `UPTIMEROBOT_API_KEY`) o servidor **recusa subir**. Comparação em tempo constante (`hmac.compare_digest`) |
| Descoberta do endpoint | Qualquer caminho sem o segredo responde 404; `/health` devolve só status |
| Vazamento da chave do UptimeRobot | A chave vai no corpo do POST, nunca na URL, e é mascarada em saída, erro e auditoria |
| Apagar monitor por engano ou por injeção de texto | Apagar é em duas etapas: `preparar_apagar` só gera prévia e código; `confirmar_acao` exige o OK explícito do usuário, expira (padrão 15 min) e a descrição das ferramentas proíbe agir por texto lido em nomes ou URLs |
| Credencial dentro da URL do monitor | URLs com `usuario:senha@` são recusadas |
| Estourar o limite do plano grátis | Limitador embutido de 10 chamadas por minuto |
| Container com privilégio demais | A imagem roda como usuário sem privilégios (uid 10001) |
| Auditoria | Ações vão para `auditoria.jsonl`, com valores mascarados |

## O que **não** está coberto

- O segredo vai na URL (`/<MCP_SECRET>/mcp`) por compatibilidade com clientes MCP que não enviam cabeçalho. Logs de proxy reverso podem registrar a URL: trate-a como senha e **não** a monitore em ferramentas externas. O cabeçalho `Authorization: Bearer` também é aceito e é preferível quando o cliente suporta.
- A proteção contra DNS rebinding do SDK está desligada (o servidor roda atrás de proxy com domínio próprio); o segredo é a defesa.
- Não há TLS embutido: use proxy reverso com HTTPS.
- Não há limite de requisições de entrada: use o do proxy (o limitador embutido protege só as chamadas ao UptimeRobot).
- O segredo é único e compartilhado, sem rotação automática. Para trocar, mude `MCP_SECRET` e reinicie.

## Reportar uma vulnerabilidade

Abra uma *security advisory* privada em **Security → Report a vulnerability** neste repositório. Não abra issue pública com detalhes de exploração.
