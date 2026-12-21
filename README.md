# Visão de Ofertas — robô de disparo de óculos

Irmão do Bolso Feliz: mesmo motor (Shopee afiliados → filtro e pontuação → frase da IA → WhatsApp pela UAZAPI),
mas só publica **óculos**. Roda no GitHub Actions, sem depender do computador: o workflow **Plantao** fica ligado ~5h30 rodando um ciclo a cada 5 minutos e agenda o próximo sozinho (igual ao Bolso Feliz). O cron de 5 minutos fica como reserva.

## O que muda em relação ao Bolso Feliz

- **Só óculos.** O rodízio alterna entre 7 tipos: sol feminino, sol masculino, polarizado (esses 3 com prioridade),
  armação de grau, luz azul, esportivo e infantil (`apps/api/rodizio.py`).
- **Filtro de nome.** Todo produto precisa ter "óculos" ou "armação" no nome e não pode ser acessório
  (estojo, cordão, flanela, lente de contato...). Ajuste em `nome_deve_conter` / `nome_nao_pode_conter` no `settings.json`.
- **Ritmo:** 7 mensagens por hora, das 9h às 21h.
- **Assinatura própria:** "👓 Visão de Ofertas — óculos com desconto todo dia!" (`modules/copywriter/writer.py`).
- **Histórico separado** em `data/ofertas.db`. Não repete o mesmo óculos por 20 dias; se faltar produto inédito, pode repetir um enviado há mais de 72 horas (`repetir_apos_horas`).
- Para pausar, troque `"modo": "automatico"` por `"modo": "teste"` no `settings.json`.

## Segredos (Settings → Secrets and variables → Actions)

| Nome | Valor |
| --- | --- |
| `SHOPEE_APP_ID` / `SHOPEE_APP_SECRET` | app de afiliado da Shopee (pode ser o mesmo do Bolso Feliz) |
| `UAZAPI_URL` | `https://appokapi.orkesio.dev` (Server URL do painel) |
| `UAZAPI_INSTANCE_TOKEN` | o **Token principal** da inbox no painel |
| `WHATSAPP_GROUP_ID` | ID do grupo de óculos (termina em `@g.us`) |
| `GROQ_API_KEY` | opcional: IA grátis da Groq para a frase de abertura |

## Testar no computador

```
cd apps/api
pip install -r requirements.txt
python whatsapp_setup.py grupos   # lista os grupos e IDs do número conectado
python visao.py testar            # monta uma mensagem de óculos e mostra (não envia)
python visao.py enviar-um         # envia uma agora
```

No GitHub: **Actions → Visao de Ofertas → Run workflow** com `whats-status` (confere a conexão), `whats-teste` (texto de teste no grupo), `testar` ou `enviar-um`.
