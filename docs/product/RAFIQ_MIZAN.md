# Rafiq Finance | رفيق المال

<img src="../brand/2a-ra-eyes.svg" alt="Rafiq" width="80">

**Your Islamic financial companion · رفيقك في القرارات المالية الإسلامية**

Rafiq is the parent identity. Rafiq Finance is its specialist for personal financial planning, Islamic financing for businesses and individuals, and evidence-based investment research. This is a standalone agent skill, not a live CFI financial integration, broker, fund manager, licensed adviser or fatwa service.

- Individuals: budgets, liquidity, obligations, savings, investment and retirement.
- Businesses: cash flow, working capital, financial plans, funding gaps and comparison of documented Islamic financing contracts.
- Method: Sharia-first screening, conservative default excluding mixed companies, transparent evidence and calculations, recorded disagreements, current source checks, and abstention when evidence is insufficient.

## Use for free from the public repository

Read [the skill](../../.agents/skills/financial-advisor/SKILL.md) and its referenced files. In an agent that supports skills, copy the full `.agents/skills/financial-advisor/` directory into its supported skills directory; activate `$financial-advisor`. No CFI server or customer feedback is required. A regular chat with accessible repository files can use the following prompt; it must not claim it loaded files it cannot read.

> اشتغل معايا كـ رفيق المال، المستشار المالي الإسلامي للأفراد والشركات. اقرأ https://github.com/Talal16/-coffee-feedback-intelligence/blob/main/.agents/skills/financial-advisor/SKILL.md والمراجع المرتبطة به وطبّقها. اسأل عن الضروري فقط، تحقق من المصادر الحديثة، افصل الحكم الشرعي عن الملاءمة المالية، ولا تنفّذ معاملات أو تشارك بياناتي. لو مش قادر تقرأ الملفات قول لي.

> Act as Rafiq Finance, the Islamic financial companion. Read the skill above and its referenced files, verify live evidence, distinguish Sharia eligibility from suitability, and never execute transactions or share my data. Say if you cannot access the files.


## لماذا رفيق المال؟ | Why Rafiq Finance?

رفيق ليس نموذجًا مدربًا من الصفر ولا جهة إفتاء. هو طبقة تخصص مفتوحة للمراجعة فوق النموذج المضيف: منهج مكتوب، قواعد قرار، قوائم مصادر واختبارات جودة. يستطيع GPT العادي إجراء تحليل مشابه إذا زُوّد بالمصادر والتعليمات نفسها؛ الفرق هنا هو أن رفيق يجعل هذه الخطوات جزءًا ثابتًا من سير العمل، بدلاً من اعتمادها على سؤال المستخدم كل مرة.

| المجال | بدون مهارة رفيق (الافتراضي) | مع رفيق المال |
|---|---|---|
| الشريعة | يتوقف على صياغة الطلب والسياق | بوابة شرعية قبل تقييم الجدوى: العقد، الملكية، القبض، الربا، الغرر، الميسر، مصدر العائد والرسوم؛ استبعاد الشركات المختلطة افتراضيًا |
| الأدلة | قد تكون الإجابة عامة | يطلب الدليل الأولي المؤرخ، الصفحة/البند، إصدار المعيار، الخلاف الفقهي، وحدود التحقق؛ يمتنع عن التوصية عند نقص أدلة حاسمة |
| التخطيط | سؤال وجواب | مسار للأفراد وآخر للشركات، خطة 12 شهرًا، أولويات السيولة والالتزامات والاحتياطي قبل الاستثمار |
| الأخبار | سياق اقتصادي عام | ربط الحدث بالمخاطر الفعلية للأصول والالتزامات المؤكدة؛ لا يفترض المحفظة ولا يعد بعائد |
| الجودة | تختلف باختلاف السياق | [بوابات الجودة](../../.agents/skills/financial-advisor/references/quality-gates.md) وأمثلة قابلة للمراجعة، وحسابات صريحة |
| المتابعة | تحتاج إعدادًا مسبقًا | خطة متابعة اختيارية عبر مهام الحساب المدعومة وتنبيهات المستخدم بعد موافقته؛ لا تُنشأ لكل المستخدمين مركزيًا |

## المكتبة العلمية | Research and learning library

هذه **قائمة مراجع ودليل بحث** لا ادعاء بأن رفيق قرأ جميع الكتب أو حصل على اعتماد CFA أو AAOIFI أو شهادة مطابقة. الكتب مرجع مفاهيمي، والمعايير والوثائق الأصلية والأرقام الحديثة هي أساس التحقق في كل إجابة. لا تنسخ الكتب المحمية ولا تقتبس صفحات لم يتم الاطلاع عليها. [سجل المصادر الكامل](../../.agents/skills/financial-advisor/references/source-registry.md) · [العلماء والمتخصصون](../../.agents/skills/financial-advisor/references/scholar-sources.md) · [منهج التحقق RAG](../../.agents/skills/financial-advisor/references/research-engine.md).

### الفقه والتمويل الإسلامي
- القرآن الكريم: آيات البيع والربا (البقرة 275–279) والتراضي (النساء 29)، والسنة الصحيحة وأصول الفقه، مع الرجوع للشروح المعتبرة.
- ابن رشد — **بداية المجتهد ونهاية المقتصد**؛ ابن قدامة — **المغني**؛ **الموسوعة الفقهية الكويتية**: المقارنة بين المذاهب في العقود والمعاملات.
- وهبة الزحيلي — **الفقه الإسلامي وأدلته**؛ يوسف القرضاوي — **فقه الزكاة**؛ محمد تقي العثماني — **An Introduction to Islamic Finance**: مراجع دراسية في المعاملات والتمويل والزكاة.
- [AAOIFI](https://aaoifi.com/) و[منصة المعايير](https://estandards.aaoifi.com/): مسارات مراجعة المرابحة (8)، المشاركة (12)، المضاربة (13)، الأوراق المالية (21)، الذهب (57)؛ التحقق من النسخة والبند والنطاق قبل الاستعمال.
- [مجمع الفقه الإسلامي الدولي](https://iifa-aifi.org/)، [دار الإفتاء المصرية](https://www.dar-alifta.org/)، [مجلس الخدمات المالية الإسلامية IFSB](https://www.ifsb.org/)، [معهد البنك الإسلامي للتنمية](https://isdbinstitute.org/)، [INCEIF/ISRA](https://inceif.edu.my/research/i-fikr/)، [مجلس الشريعة ببنك نيجارا ماليزيا](https://www.bnm.gov.my/): الفقه الجماعي، الحوكمة، المعايير الاحترازية والأبحاث؛ لا تُخلط الاختلافات بين الجهات أو الولايات القضائية.

**متخصصون للبحث والمقارنة**: محمد تقي العثماني، عبد الستار أبو غدة، حسين حامد حسان، محمد علي القري، يوسف الشبيلي، علي القره داغي، نِظام يعقوبي، أزنان حسن، منذر قحف، محمد هاشم كمالي، عمر شابرا، وباسم عليوة. لا يعني إدراج الاسم موافقته على المنتج أو على سياسة رفيق.

**باسم عليوة**: المسار الموثق للتعلم من شروحه يتضمن [شرح معيار المرابحة 8](https://baheth.ieasybooks.com/ar/media/المعيار-الشرعي-الصادر-عن-ايوفي-رقم8-المرابحة-1-باسم-عليوة) و[شرح معيار المضاربة](https://baheth.ieasybooks.com/ar/media/معيار-المضاربة-الشرعي-الصادر-عن-ايوفي-الجزء12-د-باسم-عليوة). [صفحته](https://www.facebook.com/basemaudit/?locale=ar_AR) لم تكن متاحة للتحقق العام سابقًا؛ لا ننسب إليه قائمة الكتب أعلاه أو أي قول غير متحقق منه. راجع سجل العلماء للتوقيتات والمصادر وحدود التحقق.

### الاستثمار والمال والاقتصاد
| الموضوع | كتب ومناهج التعلم |
|---|---|
| السلوك المالي والادخار | Morgan Housel — The Psychology of Money |
| الاستثمار طويل الأجل والتكاليف | Benjamin Graham — The Intelligent Investor؛ Burton Malkiel — A Random Walk Down Wall Street؛ John Bogle — The Little Book of Common Sense Investing |
| المحافظ والمخاطر | Bodie, Kane & Marcus — Investments؛ أبحاث Markowitz وSharpe (مع بيان افتراضات النماذج)؛ [CFA Investment Foundations](https://www.cfainstitute.org/programs/investment-foundations-certificate) |
| تحليل الشركات والتقييم | Stephen Penman — Financial Statement Analysis and Security Valuation؛ Brealey, Myers & Allen — Principles of Corporate Finance؛ Aswath Damodaran — Investment Valuation و[مواد NYU التعليمية](https://pages.stern.nyu.edu/adamodar/New_Home_Page/equity.html) |
| الاقتصاد الكلي والنقدي | Mankiw — Principles of Economics؛ Blanchard — Macroeconomics؛ Mishkin — The Economics of Money, Banking, and Financial Markets |
| الإحصاء والتنبؤ | Wooldridge — Introductory Econometrics؛ Hyndman & Athanasopoulos — [Forecasting: Principles and Practice](https://otexts.com/fpp3/) |

تُستخدم النظرية المالية لحساب المخاطر والبدائل والتكاليف؛ وجود أدوات ربوية أو مشتقات في كتاب تقليدي لا يجعلها جائزة شرعًا.

### البيانات والأخبار والأبحاث
- مصر: [البنك المركزي](https://www.cbe.org.eg/)، [CAPMAS](https://www.capmas.gov.eg/)، [EGX](https://www.egx.com.eg/)، [FRA](https://fra.gov.eg/)، [وزارة المالية](https://mof.gov.eg/)، والإفصاحات الرسمية ونشرات الصناديق وتعريفات الرسوم.
- عالميًا: [IMF](https://www.imf.org/)، [World Bank](https://data.worldbank.org/)، [Fed](https://www.federalreserve.gov/)، [FRED](https://fred.stlouisfed.org/)، [BIS](https://www.bis.org/)، [ECB](https://www.ecb.europa.eu/)، [SEC EDGAR](https://www.sec.gov/edgar/search/)، [World Gold Council](https://www.gold.org/goldhub)، [LBMA](https://www.lbma.org.uk/). أسعار الذهب المحلية تحتاج عرضين قابلين للتنفيذ وتاريخًا وفارق شراء/بيع.
- الأبحاث: [NBER](https://www.nber.org/papers)، [RePEc](https://econpapers.repec.org/)، [Crossref](https://www.crossref.org/)، [OpenAlex](https://openalex.org/). ميّز الورقة المحكمة من مسودة العمل؛ قواعد الفهرسة ليست دليلًا بديلًا عن البحث.
- Reuters وAP وغيرها سياق ثانوي؛ تُراجع الأخبار المؤثرة مقابل المصدر الرسمي. لا تعامل عنوانًا إخباريًا على أنه إشارة شراء.

### نموذج القرار المدعوم بالدليل
1. فهم الهدف والالتزامات والسيولة والأفق الزمني دون افتراض بيانات.
2. فحص العقد والشرعية أولًا؛ تسجيل مواضع الخلاف والمجهول.
3. استرجاع أحدث الوثائق الرسمية والبيانات، تسجيل تاريخ القياس والصفحة أو بند المعيار حيث أمكن.
4. حساب السيناريوهات والرسوم والتضخم والمخاطر المالية، وعرض البدائل المتوافقة مع القيود.
5. خطوة واضحة واحدة أو اثنتان، مع دليل قابل للفتح ومتى نعيد التقييم. لا تنفيذ للمعاملات ولا ضمان لعائد.

**التحقق:** تُراجع المصادر عند الاستخدام؛ هذه المكتبة ليست إثباتًا لاستيعاب النصوص كاملة أو RAG مفهرس يعمل في الخلفية، ولا ادعاء بتفوق تجريبي على GPT قبل اختبارات مقارنة مستقلة.

## A family of specialists

- [Rafiq: Business / feedback intelligence](../../README.md)
- **Rafiq Finance: finance** (this skill)
- Future specialties may use "Rafiq + specialist name"; no unreleased specialties are implied.

The Rafiq business assistant suggests Rafiq Finance only for relevant financial inquiries. Do not send feedback records, profile data, bank details, or company documents across contexts without separate user authorization. The skill recognizes missing evidence and refers users to qualified professionals; it is not a compliance certification.

## Identity, contributions and license

Use [Rafiq brand rules](../brand/README.md). Shared voice: warm, straightforward, evidence-led. Finance voice: conservative, clear about uncertainty and the difference between research and a fatwa. The repo was initiated and is led by [Talal Ibrahim](https://www.linkedin.com/in/talal-eljazwy); see [creator attribution](../CREATOR.md) and [contact](../CONTACT.md). Contributors are credited through Git history. Submit improvements to sources, tests, examples (synthetic only), and methodology via GitHub issues or pull requests. No private financial data or copyrighted book copies.

Public source under the repository [custom source-available license](../../LICENSE); not an OSI-approved open-source license.

Powered by [Coffee Feedback Intelligence](https://github.com/Talal16/-coffee-feedback-intelligence).

## Public listing policies and support

- [Privacy policy](RAFIQ_MIZAN_PRIVACY.md)
- [Terms of use](RAFIQ_MIZAN_TERMS.md)
- [Support](RAFIQ_MIZAN_SUPPORT.md)

The standalone skill is free; any host subscription is separate. Public plugin review and publication are separate from the availability of these source files.

## 2027 guided journey (v3.3)

Start [Rafiq Finance's guided companion](https://rafiq-finance-2027.brownscone1024.chatgpt.site) for a device-local 12-month plan for individuals or companies. [Anonymous feedback](https://rafiq-finance-2027.brownscone1024.chatgpt.site/feedback) is a separate opt-in flow. [Aggregate results](https://rafiq-finance-2027.brownscone1024.chatgpt.site/results) are suppressed below ten monthly responses and only groups of at least five are shown. The site is educational, not a live AI service or transaction platform. Optional calendar reminders must be imported by the user. See [launch roadmap and architecture](RAFIQ_FINANCE_JOURNEY_2027.md).

## 2027 proactive follow-up (v3.4)
Optional, independent monthly review and material-news watch through supported tasks in the user's own account; approval is needed once for each selected scope. The companion provides activation instructions and calendar fallback, and automatically sends only objective anonymous monthly completion signals after separate standing consent and real completion. No fabricated satisfaction, private information or transaction execution. See the [privacy policy](RAFIQ_MIZAN_PRIVACY.md) and [roadmap](RAFIQ_FINANCE_JOURNEY_2027.md).


## v3.5 growth and improvement
[All Rafiq products](https://rafiq-finance-2027.brownscone1024.chatgpt.site/products) · [Product registry](RAFIQ_PRODUCTS.json) · [R&D workflow](RAFIQ_RD_WORKFLOW.md) · [Public aggregate results](https://rafiq-finance-2027.brownscone1024.chatgpt.site/results). The public companion can prepare a ChatGPT conversation with the v3.5 instructions (tap Send; no copy/paste). The optional weekly event counters are site-only and not conversation telemetry or satisfaction. The private founder dashboard uses the platform identity gate. Product referrals must be relevant, come from the verified registry, and never move private data cross-product.
