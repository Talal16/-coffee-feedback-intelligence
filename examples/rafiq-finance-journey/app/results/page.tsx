"use client";
import {useEffect,useState} from "react";
import {RafiqHeader,RafiqFooter} from "../rafiq-brand";
type Row={month:string;metric:string;answer:string;count:number};
type Result={month:string;total:number;counts:Row[]};
const names:Record<string,string>={lane:"المسار",helpful:"مدى الفائدة",clarity:"وضوح الخطوات",evidence:"إمكانية التحقق من الأدلة",next:"التحسين المطلوب"};
const answers:Record<string,string>={personal:"الأفراد",business:"الشركات",unspecified:"غير محدد",unknown:"لم يتحقق",steps:"الخطوات",sources:"الأدلة",reminders:"المتابعة",language:"اللغة",none:"لا حاجة"};
export default function Results(){const[months,setMonths]=useState<Result[]>([]),[status,setStatus]=useState("جاري التحميل…");useEffect(()=>{fetch("/api/feedback",{cache:"no-store"}).then(async r=>{if(!r.ok)throw Error();const d=await r.json() as {months:Result[]};setMonths(d.months);setStatus(d.months.length?"":"لا توجد عينة منشورة بعد. تظهر النتائج بعد 10 تقييمات على الأقل خلال الشهر.")}).catch(()=>setStatus("تعذّر تحميل النتائج الآن."))},[]);
return <main className="wrap"><RafiqHeader><a href="/">العودة إلى الرحلة</a></RafiqHeader><section className="section"><h2>نتائج التقييم المجهولة</h2><p className="muted">أرقام مجمعة؛ لا سجلات أفراد ولا بيانات مالية. الاختيارات التي تقل عن خمس إجابات لا تُعرض.</p>{status&&<p>{status}</p>}{months.map(m=><div className="card" key={m.month}><span className="pill">{m.month}</span><h3>{m.total} تقييمًا</h3>{Object.entries(names).map(([metric,label])=><div key={metric}><p className="field-title">{label}</p>{m.counts.filter(r=>r.metric===metric).map(r=><p key={r.answer}>{answers[r.answer]??r.answer} — {r.count}</p>)}</div>)}</div>)}</section><RafiqFooter/></main>}
