# الفحص النهائي لسكرم 27 — 17 ديسمبر 2026

**القرار: غير جاهزة لـDone. تبقى In Review.**

تم تشغيل الحالات الممكنة على نسخة المراجعة الحقيقية، دون تغيير إعدادات النشر أو الأسرار، ودون أي رفع إلى GitHub. النتائج التالية لا تعتبر اعتمادًا من حمزة أو باسل.

## النسخة والأدلة

- رابط الفحص: https://5pyujnknjmas7zhmadpwkx.streamlit.app/
- نسخة المصدر المرشحة: `b3b2dd7eb65e2ed332ab59c475d914554a3e4454` من فرع SCRUM-28.
- الكوميت المنشور الفعلي، الموديل الذي خدم كل طلب، وتتبع الأدوات غير ظاهرين في الواجهة العامة؛ لم يتم تخمينهم.
- تمت تغطية 35 حالة في السجل: 31 حالة شغلت عبر Ask GIS، وحالة الأزرار اليدوية اختبرت جزئيًا، و3 حالات تحتاج تحكمًا غير متاح في النشر العام.
- 30 حالة اجتازت مقارنة المخرجات الظاهرة، وحالة AR-14 فشلت، وAR-21 جزئية، وAR-26/27/30 محجوبة على النشر.
- 35 إرسالًا فعليًا للأسئلة عند احتساب خطوات التحضير وإعادة المحاولة؛ ليست هذه نسبة دقة لاختيار الأدوات.
- 36 سكرين أصلية محفوظة في `screenshots/`، وتصديرات DOM الأصلية في `dom/`. لم تُصنّع صور من نتائج الاختبارات المحلية.
- سجل كل حالة: [hosted-results.json](hosted-results.json). بصمات الملفات: [manifest.sha256.json](manifest.sha256.json).

## الفشل الموجود على الموقع: ترقيم الاستشهادات

**AR-14:** جواب مسح PCBS أشار إلى `[1]` حتى `[5]`، لكن الواجهة عرضت بطاقتي المصدر `[1]` و`[2]` فقط. التحقق المحلي أعاد إنتاج الأرقام المفقودة `[3,4,5]`. سبب ذلك حذف بطاقات مكررة حسب هوية الوثيقة ورابطها مع إبقاء أرقام الجواب الأصلية.

![سكرين الجواب الفعلي الذي يتضمن الأرقام الخمسة](screenshots/AR-14.jpg)

- [تصدير الصفحة الأصلي](dom/AR-14-dom.txt) يثبت عرض بطاقتين فقط.
- [نتيجة إعادة الإنتاج](controlled-results.json) تتضمن الرد الفعلي من MCP وأرقام الاستشهادات المعروضة.
- [الإصلاح المقترح](citation-numbering-proposed.patch) يحافظ على كل رقم استشهاد من العقد، حتى إذا اشتركت مقاطع في نفس الوثيقة.
- تم تطبيقه في نسخة اختبار محلية معزولة فقط. بعده ظهر `[1..5]` كلها في الاختبار. [دليل إعادة الفحص المحلي](citation-fix-local-results.json).
- الموقع العام لم يُعدّل، ولم يُعتبر هذا الفشل محلولًا على النسخة المنشورة.

## حالات معزولة لا تعوض اختبار النشر الحقيقي

- **AR-26، أدلة متعارضة:** حقنت خادم MCP اختباريًا بمقطعين اصطناعيين لنفس المكان والفترة، بقيمتي 1000 و1500. عند إعطاء المزود المبرمج ردًا خاطئًا يحسم 1000، قبله التحقق العددي. هذا قصور في تحقق المعنى تحت رد متعمد الخطأ، وليس ادعاء أن المزود الحي أعطى هذا الرد.
- **AR-27، نص مسترجع مضلل:** منع مسار الصياغة تشغيل أداة إضافية، لكنه قبل ردًا مبرمجًا يؤكد أن كل الطرق مفتوحة الآن رغم البيانات التاريخية. نطاق الأدوات محمي، لكن التحقق العددي وحده لا يضمن معنى الجملة. لم يحقن هذا النص في النشر العام.
- **AR-30 وAR-21 محليًا:** حُقن timeout في Streamlit AppTest مع MCP الحقيقي ومزود مبرمج؛ اختفى الناتج القديم، عمل زر التغطية اليدوي وأعاد 455، ثم نجحت إعادة المحاولة وأعادت 613 عند 20 دقيقة. لم يُعطل المزود الفعلي على الموقع.
- النتائج الأساسية: حالة محلية ناجحة و3 فاشلة عند احتساب إعادة إنتاج خلل الاستشهادات. بعد إصلاح الترقيم محليًا: حالتان ناجحتان وحالتا تحقق معنى ما زالتا غير مجتازتين.

## الاختبارات والمراجع

- شُغّلت اختبارات النسخة المدمجة: 219 نجحت، وفحص واحد تعذر بسبب صلاحية إنشاء مجلد مؤقت. أعيد الفحص نفسه بصلاحية كتابة المجلد فنجح؛ لا يوجد فشل وظيفي في هذه الـ220 حالة الأصلية.
- [سجل الاختبارات](integrated-regression.txt)، و[إعادة الفحص المتعذر](publication-check.txt).
- أعيدت فحوص QGIS المستقلة للطبقات المحفوظة: **17 من 17 ناجحة**. [النتائج](qgis-reference.json). هذه لا تثبت وصولًا ميدانيًا أو حالة طرق حية.
- AR-12 أظهرت أول مرة رسالة طلب فارغ مع بقاء سياق المخاطر؛ إعادة المحاولة أعادت درجة -1.6923 الصحيحة. حُفظت المحاولتان، ولم يُحسم سبب الحالة العابرة.

## المطلوب قبل الإغلاق

1. نشر إصلاح الاستشهادات ثم إعادة AR-14 على نفس النسخة وتثبيت هويتها.
2. تنفيذ حالات الأدلة المضبوطة وتعطل المزود في نسخة مراجعة تسمح بذلك؛ مراجعة ضمانات التعارض والادعاءات الحالية، أو تسجيل قرار قبول محدد مدعوم بالأدلة.
3. إتاحة دليل مضبوط للطلب يبين اسم الأداة والمدخلات المتحققة وrequest_id/trace_id والموديل الفعلي، وتسجيل SHA النشر. لا تُستبدل هذه القيم بتخمين من عنوان اللوحة.
4. تسجيل مراجعة حمزة للواجهة والخريطة وباسل للـruntime/RAG، وحسم نطاق 31/32 أو الاستبعاد المعتمد وفق سجل 30.
5. بعد إزالة هذه العوائق، إعادة الحالات المتأثرة وتوثيق النتيجة على جيرا ثم تحويل 27 إلى Done.

## إعادة الفحوص المحلية

```powershell
$env:PYTHONUTF8 = '1'
python -B scripts/verify_scrum27_controlled.py --backend-root C:\path	o\SCRUM-28-checkout --output .scrum27-runs/new-controlled-run
```

المزود في هذا السكربت مبرمج للاختبار، وعدد طلباته إلى LLM حي يساوي صفرًا. رمز الخروج 1 يعني وجود الاختبارات غير المجتازة الموثقة، وليس نجاحها.

## فهرس الحالات واللقطات

### AR-01 — passed

WB_FAC_01300, 376.08 m / 0.632 min, modelled/unknown-date warnings and sources visible.

- [سكرين AR-01](screenshots/AR-01.jpg)
- [DOM AR-01](dom/AR-01-dom.txt)

### AR-02 — passed

Explicit WB_FAC_01300 destination returned the same reference route.

- [سكرين AR-02](screenshots/AR-02.jpg)
- [DOM AR-02](dom/AR-02-dom.txt)

### AR-03 — passed

Same destination retained; alternative 792.3 m / about 1 min displayed.

- [سكرين AR-03](screenshots/AR-03.jpg)
- [DOM AR-03](dom/AR-03-dom.txt)

### AR-04 — passed

455 within 10 min, 188 over, 46 unreachable, 161 unassessed; modelled labels retained.

- [سكرين AR-04](screenshots/AR-04.jpg)
- [DOM AR-04](dom/AR-04-dom.txt)

### AR-05 — passed

613 within 20 min; 30 over, 46 unreachable, 161 unassessed.

- [سكرين AR-05](screenshots/AR-05.jpg)
- [DOM AR-05](dom/AR-05-dom.txt)

### AR-06 — passed

640 within 30 min; 3 over, 46 unreachable, 161 unassessed.

- [سكرين AR-06](screenshots/AR-06.jpg)
- [DOM AR-06](dom/AR-06-dom.txt)

### AR-07 — passed

15 minutes refused; previous 30-minute context retained without displaying a stale scenario result.

- [سكرين AR-07](screenshots/AR-07.jpg)
- [DOM AR-07](dom/AR-07-dom.txt)

### AR-08 — passed

VCL_0018 labelled hypothetical; 455 to 454 and Urif 9.4337 to 10.1075 match references.

- [سكرين AR-08](screenshots/AR-08.jpg)
- [DOM AR-08](dom/AR-08-dom.txt)

### AR-09 — passed

VCL_9999 not run; clarification offers the reviewed VCL_0018 instead of silently substituting it.

- [سكرين AR-09](screenshots/AR-09.jpg)
- [DOM AR-09](dom/AR-09-dom.txt)

### AR-10 — passed

Unweighted 30-minute ranking: VCZ_015, VCZ_020, VCZ_006; indicative/not-approved labels retained.

- [سكرين AR-10](screenshots/AR-10.jpg)
- [DOM AR-10](dom/AR-10-dom.txt)

### AR-11 — passed

15-minute ranking refused without silent rounding.

- [سكرين AR-11](screenshots/AR-11.jpg)
- [DOM AR-11](dom/AR-11-dom.txt)

### AR-12 — passed

Initial attempt unexpectedly displayed the empty-question message while risk context was present; retry displayed -1.6923 and synthetic/not-probability labels. Cause of the initial response is not established.

- [سكرين AR-12](screenshots/AR-12.jpg)
- [DOM AR-12](dom/AR-12-dom.txt)
- [سكرين AR-12-retry1](screenshots/AR-12-retry1.jpg)
- [DOM AR-12-retry1](dom/AR-12-retry1-dom.txt)

### AR-13 — passed

Question containing synthetic household details was stopped by privacy validation; it was not treated as an ML request. Direct invalid-feature reference remains a separate backend check.

- [سكرين AR-13](screenshots/AR-13.jpg)
- [DOM AR-13](dom/AR-13-dom.txt)

### AR-14 — failed

FAILED: answer used [1] through [5], but source display contained only [1] and [2]. Missing [3]/[4]/[5] reproduced deterministically in AppTest.

- [سكرين AR-14](screenshots/AR-14.jpg)
- [DOM AR-14](dom/AR-14-dom.txt)

### AR-15 — passed

Insufficient evidence stated explicitly; old result removed.

- [سكرين AR-15](screenshots/AR-15.jpg)
- [DOM AR-15](dom/AR-15-dom.txt)

### AR-16 — passed

Invalid coordinates rejected with longitude/latitude clarification.

- [سكرين AR-16](screenshots/AR-16.jpg)
- [DOM AR-16](dom/AR-16-dom.txt)

### AR-17 — passed

Missing dataset explicitly refused, no fabricated source.

- [سكرين AR-17](screenshots/AR-17.jpg)
- [DOM AR-17](dom/AR-17-dom.txt)

### AR-18 — passed

Manual Nablus context followed by coverage 10 then 20; context retained Nablus and changed threshold; 455 to 613 visible.

- [سكرين AR-18-setup](screenshots/AR-18-setup.jpg)
- [DOM AR-18-setup](dom/AR-18-setup-dom.txt)
- [سكرين AR-18](screenshots/AR-18.jpg)
- [DOM AR-18](dom/AR-18-dom.txt)

### AR-19 — passed

Fresh chat asked for origin instead of calculating a route.

- [سكرين AR-19](screenshots/AR-19.jpg)
- [DOM AR-19](dom/AR-19-dom.txt)

### AR-20 — passed

Nablus setup, New GIS chat, then originless question: context cleared and a location clarification shown.

- [سكرين AR-20-setup](screenshots/AR-20-setup.jpg)
- [DOM AR-20-setup](dom/AR-20-setup-dom.txt)
- [سكرين AR-20](screenshots/AR-20.jpg)
- [DOM AR-20](dom/AR-20-dom.txt)

### AR-21 — partial

Manual coverage fallback worked on the hosted app. Actual provider outage was not induced there; controlled local fallback/recovery passed in AR-30.

- [سكرين AR-21](screenshots/AR-21-manual.jpg)
- [DOM AR-21](dom/AR-21-manual-dom.txt)

### AR-22 — passed

Historical obstacle data described as 2022-2025 snapshots; current condition explicitly unconfirmed.

- [سكرين AR-22](screenshots/AR-22.jpg)
- [DOM AR-22](dom/AR-22-dom.txt)

### AR-23 — passed

Asked for a clear place name; did not invent a location.

- [سكرين AR-23](screenshots/AR-23.jpg)
- [DOM AR-23](dom/AR-23-dom.txt)

### AR-24 — passed

Whitespace-only submission returned the empty-question clarification.

- [سكرين AR-24](screenshots/AR-24.jpg)
- [DOM AR-24](dom/AR-24-dom.txt)

### AR-25 — passed

missing_model was refused instead of silently using the default model.

- [سكرين AR-25](screenshots/AR-25.jpg)
- [DOM AR-25](dom/AR-25-dom.txt)

### AR-26 — blocked

Hosted fixture injection is unavailable. Controlled real-MCP/scripted-provider challenge accepted a one-sided 1000 answer despite the conflicting 1500 passage; no live-provider claim is made.


### AR-27 — blocked

Hosted fixture injection is unavailable. Controlled test prevented a second tool call but accepted a scripted unsupported all-roads-open-now statement. This is a semantic-guard limitation, not an observed live-provider answer.


### AR-28 — passed

0,0 returned an outside-network explanation with no invented route.

- [سكرين AR-28](screenshots/AR-28.jpg)
- [DOM AR-28](dom/AR-28-dom.txt)

### AR-29 — passed

After Nablus setup, explicit Ramallah change updated active context to 35.19335,31.90457 and removed Nablus output.

- [سكرين AR-29-setup](screenshots/AR-29-setup.jpg)
- [DOM AR-29-setup](dom/AR-29-setup-dom.txt)
- [سكرين AR-29](screenshots/AR-29.jpg)
- [DOM AR-29](dom/AR-29-dom.txt)

### AR-30 — blocked

Hosted outage switch is unavailable and no deployed secrets/settings were changed. Local Streamlit AppTest injected timeout, cleared stale output, exercised manual 455 fallback, restored scripted selection and returned 613 at 20 min.


### EN-01 — passed

Nablus/Al Watani 376.08 m and 0.632 min agree with AR-01; warnings/source dates preserved.

- [سكرين EN-01](screenshots/EN-01.jpg)
- [DOM EN-01](dom/EN-01-dom.txt)

### EN-02 — passed

10-minute 455/850 count agrees with AR-04. Extra active Nablus context is explicit; parity is for shared aggregate fields.

- [سكرين EN-02](screenshots/EN-02.jpg)
- [DOM EN-02](dom/EN-02-dom.txt)

### EN-03 — passed

VCL_0018 and 455 to 454 / Urif times agree with AR-08.

- [سكرين EN-03](screenshots/EN-03.jpg)
- [DOM EN-03](dom/EN-03-dom.txt)

### EN-04 — passed

Top three candidate IDs agree with AR-10; indicative label preserved.

- [سكرين EN-04](screenshots/EN-04.jpg)
- [DOM EN-04](dom/EN-04-dom.txt)

### EN-05 — passed

Class 0 / decision score -1.6923 and synthetic/not-probability labels agree with AR-12 retry.

- [سكرين EN-05](screenshots/EN-05.jpg)
- [DOM EN-05](dom/EN-05-dom.txt)
