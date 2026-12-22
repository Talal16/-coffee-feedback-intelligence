# CFI demo — filming script · سكريبت التصوير

**Everything in this demo is synthetic.** The cafe «مقهى حبة النيل · Nile Bean Café (demo)», its two branches,
its logo and every review are made up. Feedback rows carry `SYNTHETIC-DEMO-` external IDs and
`synthetic_demo: true` in their raw payload. The "Google reviews" rows are a hand-written sample: nothing is
collected from Google. No real people, phone numbers or businesses.

## 1. Run it (one command)

Needs Python 3.12+ with the backend installed (`pip install -e .[dev]`) and Node 20+.

```powershell
python scripts/demo.py
```

It recreates `.demo/demo.db` (SQLite), runs the migrations, seeds the demo, installs the app packages if they
are missing, and starts:

| App | URL |
|---|---|
| API | http://localhost:8000 |
| Owner dashboard | http://localhost:5173 |
| Customer PWA | http://localhost:5174/q/… |
| Staff PWA | http://localhost:5175 |

The logins (one key per role), the customer links and the poster paths are printed and saved to
`.demo/logins.txt`. Posters: `.demo/poster-zamalek-a4.pdf`, `.demo/poster-maadi-a4.pdf` and `-share.png`.
`python scripts/demo.py --seed-only` seeds and prints without starting anything. Ctrl+C stops everything.
Run it again for a clean take: every run starts from a fresh database with new keys.

| Demo user | Key in logins.txt | CFI role | Can |
|---|---|---|---|
| Owner | owner key | owner | everything; the only one who approves actions |
| Branch manager | branch manager key | admin | split actions into tasks, verify tasks, reply to customers |
| Staff | staff key | analyst | see tasks and mark them done in the staff PWA |

## 2. What is already in the data

| Loop step | Seeded state |
|---|---|
| 1. Feedback arrives | 72 reviews over 3 weeks, two branches (Zamalek, Maadi), from QR, a Google reviews sample and WhatsApp, Arabic and English |
| 2. Insights | Quality-validated, then a baseline analysis run with evidence |
| 3. Action proposed → approved | «تقليل وقت الانتظار وقت الزحمة · Cut peak-hour waiting time», backed by 29 complaints, approved by the owner |
| 4. Split → done | 4 tasks (2 branches × manager/staff), all done and verified 7 days ago |
| 5. Before/after | Raw branch averages rose. Both show **review_source_mix** because some channels have fewer than ten ratings per side. |
| 6. «اتصلّحت» | The customer who complained from the Zamalek QR sees Rafiq's «اتصلّحت، جرّب تاني وقولنا» |

The Competitors tab holds three invented competitors (every name says "demo", links use example.com) with synthetic
opinions. They are stored apart from the cafe's own feedback.

Two more actions are left for live shots:
- «تحسين التكييف في الدور التاني» (Maadi): approved and split, **tasks open** → staff ticks them on camera.
- «تقوية الواي فاي وإضافة فيش»: **proposed** → the owner approves it on camera.

## 3. Shot list · ترتيب اللقطات (≈3 minutes)

### Shot 1 — the poster · البوستر (10s)
- **AR:** «ده البوستر اللي على الترابيزة: لوجو المحل، الكود، و"رفيق بيسمعك".» Show `.demo/poster-zamalek-share.png`.
- **EN:** "This is the poster on every table: the cafe's logo, the QR, and Rafiq."

### Shot 2 — a customer gives feedback · العميل بيقيّم (25s)
- Open the **Customer PWA** link (phone view: browser devtools → mobile, or scan the poster from a phone on the same
  network). Pick 2 stars, type «الطلب اتأخر»، send.
- **AR:** «العميل مش محتاج يسجّل. بيقيّم في ثواني، وبياخد رقم متابعة على موبايله.»
- **EN:** "No sign-up. A rating in seconds, and the customer can follow it from the phone."

### Shot 3 — the owner sees the insight · صاحب المحل بيشوف الصورة (30s)
- Dashboard → paste the **owner key** → Overview / insights. Switch language with the AR/EN toggle.
- **AR:** «رفيق جمع كل الآراء من الكود وجوجل وواتساب، ونضّفها، وطلّع أهم المشاكل بالأدلة.»
- **EN:** "Rafiq gathers QR, Google and WhatsApp feedback, checks it, and shows the top problems with evidence."

### Shot 4 — approve an action · الموافقة على إجراء (20s)
- Dashboard → Actions → «تقوية الواي فاي وإضافة فيش» → **Approve**.
- **AR:** «رفيق بيقترح، وانت اللي بتقرر. مفيش حاجة بتتنفّذ من غير موافقتك.»
- **EN:** "Rafiq proposes; you decide. Nothing runs without the owner's approval."

### Shot 5 — split into tasks · تقسيم المهام (20s)
- Same action → split → both branches, roles *branch manager* + *staff*.
- **AR:** «الإجراء بيتقسم لمهام لكل فرع ولكل دور.»
- **EN:** "The action becomes tasks for each branch and role."

### Shot 6 — staff complete tasks · الموظف بيخلّص المهمة (25s)
- **Staff PWA** (http://localhost:5175) → paste the **staff key** → the Maadi task «تحسين التكييف» → note → Done.
- **AR:** «الموظف بيشوف مهامه على الموبايل ويقفلها بضغطة.»
- **EN:** "Staff see their tasks on the phone and close them in one tap."

### Shot 7 — before/after · قبل وبعد (30s)
- Dashboard → Actions → «تقليل وقت الانتظار» → loop panel → before/after per branch. Inspect the source warning in both branches.
- **AR:** «المتوسط زاد في الفرعين، لكن عيّنة كل قناة لسه صغيرة. هنكمّل الفترة ونقيس الانتظار نفسه قبل قرار التوسّع.»
- **EN:** "Both branch averages rose. We need more ratings per channel and actual wait times to judge the change."

### Shot 8 — the customer hears back · العميل بيعرف إنها اتصلّحت (20s)
- Open the **follow link** from `logins.txt` (`…#follow=…`) → My feedback.
  The complaint shows **Resolved** and Rafiq's message «اتصلّحت، جرّب تاني وقولنا».
- **AR:** «والعميل اللي اشتكى بيوصله إن المشكلة اتحلّت. كده الدايرة اتقفلت.»
- **EN:** "And the customer who complained hears it's fixed. The loop is closed."

### Shot 9 — competitors · المنافسين (30s)
- Dashboard → **Competitors**. Two fictional competitors are confirmed and one suggestion is waiting: press
  «أيوه، منافس». Then show the three boxes and send one suggestion for approval.
- **AR:** «رفيق بيشوف الناس بتقول إيه عن منافسينك، ويقولك إنت أحسن في إيه، هم أحسن في إيه، وإيه اللي محدش بيعمله كويس.»
- **EN:** "Rafiq reads what people say about your competitors: where you win, where they win, and what nobody does well."
- Say on camera that it is public opinion, not verified fact, and that the competitors in the demo are made up.

### Closing · الختام (10s)
- **AR:** «من الرأي للتحسين: رفيق · Powered by CFI. مفتوح المصدر.»
- **EN:** "From feedback to improvement: Rafiq, powered by CFI. Open source."
  Keep "Powered by Coffee Feedback Intelligence" visible (LICENSE clauses 2 and 3).

## 4. Notes
- Time is shifted in the seed so before/after has data on both sides (tasks dated 7 days ago).
- No WhatsApp message is sent: the seed adds no WhatsApp contacts, and real sends would still need approval.
- Rate limits stay on: the public QR form accepts 5 submissions a minute per device.
- Code: `cfi/services/demo_seed.py` (seed), `scripts/demo.py` (runner), `tests/test_demo_seed.py`.
