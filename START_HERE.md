# Start Here (Business Owners)

**One line:** CFI turns your customers' feedback into clear actions. You connect your sources, we collect and check the data, and you decide what happens next.

Creator: Coffee Feedback Intelligence was initiated and is led by Talal Ibrahim. See [docs/CREATOR.md](docs/CREATOR.md).
Free consultation: [docs/CONTACT.md](docs/CONTACT.md).

---

## Path 1: Use an AI agent (no installation)

Paste this into your AI agent, with the repo link:

### العربية
```
أنا صاحب نشاط. اقرأ START_HERE.md في https://github.com/Talal16/-coffee-feedback-intelligence وتصرّف كمحلل أعمال CFI لنشاطي. اسألني أول سؤال: عربي ولا English؟ وبعدها كمّل بنفس اللغة.
```

### English
```
I am a business owner. Read START_HERE.md at https://github.com/Talal16/-coffee-feedback-intelligence and act as my CFI business analyst. Your first question must be: Arabic or English? Continue in the language I choose.
```

The agent's first question is always the language choice. Your choice is saved to your CFI settings, so the dashboard and later chats open in that language.

---

## Path 2: Run it on your own computer

Use this if you want to clone and run CFI yourself (local or Docker).

### العربية
```
انسخ https://github.com/Talal16/-coffee-feedback-intelligence واقرأ START_HERE.md، وتصرّف كمحلل أعمال CFI لنشاطي. اسألني أول سؤال: عربي ولا English؟ بعدها: افرع المستودع على حسابي في GitHub، وانسخ الفرع، وجهّز البيئة، وشغّل المنصة (محلياً أو Docker)، وتحقّق أنها تعمل. اطلب موافقتي قبل كل خطوة.
```

### English
```
Clone https://github.com/Talal16/-coffee-feedback-intelligence, read START_HERE.md, and act as my CFI business analyst. Ask me Arabic or English first. Then fork the repo to my GitHub account, clone my fork, set up the environment, run the stack (local or Docker), and verify it is healthy. Ask for my approval before each step.
```

The agent forks first, pushes only to your fork, and never signs in to your accounts for you. You enter any passwords, tokens or client secrets yourself.

---

## The end of setup: what Rafiq hands you · آخر خطوة في الإعداد

Setup ends when Rafiq | رفيق (the same assistant everywhere) gives you five things:

1. **Dashboard** · لوحة التحكم: where you read insights and approve actions.
2. **Staff app** · تطبيق الموظفين: where your team sees and closes its tasks.
3. **Customer QR** · كود العملاء: one link and printable poster per branch.
4. **MCP link** · رابط MCP: plug Rafiq into your own AI app (read-only, only your business, with a token you create and can revoke).
5. **WhatsApp number** · رقم الواتساب: your team asks Rafiq for summaries and sends requests you approve.

If something is not ready yet, Rafiq tells you which one and the next step. Details: `docs/product/RAFIQ.md`.

## WhatsApp for your business (optional)

Your own WhatsApp Business number can talk to the CFI assistant and send approved messages. You create your own Meta app and account, pay Meta directly, and enter the codes and tokens yourself. Setup steps: `docs/integrations/WHATSAPP_OWNER_CHANNEL.md`. Messages to customers are sent only to people who opted in, and you approve each one unless you enable a standing rule.

## What the agent will not do

- Remove "Powered by Coffee Feedback Intelligence" or the creator credit from any site, dashboard, portal or report (see LICENSE clauses 2 and 3).
- Sign in to your accounts, or ask you for passwords, one-time codes or payment details in chat.
- Publish, pay, or contact your customers without your explicit approval.
