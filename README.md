# André Store Bot — Deploy no Render

## Arquivos do projeto

```
andre_store_bot.py   ← código do bot
requirements.txt     ← dependências Python
Procfile             ← comando de inicialização
render.yaml          ← configuração do Render
```

---

## Passo a passo para hospedar no Render

### 1. Suba os arquivos para o GitHub
Crie um repositório no GitHub e envie todos os arquivos acima.

### 2. Crie o serviço no Render
1. Acesse [render.com](https://render.com) e faça login
2. Clique em **New → Background Worker**
3. Conecte seu repositório GitHub
4. O Render vai detectar o `render.yaml` automaticamente

### 3. Configure as variáveis de ambiente
No painel do Render, vá em **Environment** e adicione:

| Variável            | Descrição                        | Obrigatória |
|---------------------|----------------------------------|-------------|
| `BOT_TOKEN`         | Token do @BotFather              | ✅ Sim      |
| `ADMIN_IDS`         | ID(s) do admin (ex: `123456789`) | ✅ Sim      |
| `ASAAS_KEY`         | Chave API Asaas                  | Opcional    |
| `MP_TOKEN`          | Token Mercado Pago               | Opcional    |
| `PAGBANK_TOKEN`     | Token PagBank                    | Opcional    |
| `EFIBANK_CLIENT_ID` | Client ID EfiBank                | Opcional    |
| `EFIBANK_CLIENT_SECRET` | Client Secret EfiBank        | Opcional    |
| `SUITPAY_EMAIL`     | E-mail SuitPay                   | Opcional    |
| `SUITPAY_TOKEN`     | Token SuitPay                    | Opcional    |
| `PRIMEPAG_TOKEN`    | Token PrimePag                   | Opcional    |
| `PUSHINPAY_TOKEN`   | Token PushinPay                  | Opcional    |

### 4. Deploy
Clique em **Deploy** — o Render vai instalar as dependências e iniciar o bot automaticamente.

---

## Notas importantes

- Use o plano **Free** do Render para testes. Para produção, recomenda-se o plano pago para evitar hibernação.
- O banco de dados SQLite (`andre_store.db`) fica salvo localmente no servidor. Se precisar de persistência entre redeploys, considere usar um volume persistente no Render ou migrar para PostgreSQL.
- Os logs ficam disponíveis em tempo real no painel do Render.
