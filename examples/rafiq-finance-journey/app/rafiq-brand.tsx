"use client";
import {useEffect,useState} from "react";
import {RAFIQ_IDENTITY as ID} from "./identity";

// Logo destination: founder-configured canonical URL, else this site's home page.
// No production domain is invented here.
export const platformUrl=process.env.NEXT_PUBLIC_RAFIQ_PLATFORM_URL||ID.platformUrl||"/";

const SKILL_URL="https://github.com/Talal16/-coffee-feedback-intelligence/blob/main/.agents/skills/financial-advisor/SKILL.md";

// Prompt sent to ChatGPT when a visitor starts a conversation. It initialises the identity kit
// for that conversation only, and carries no figures or personal data from this site.
export const chatPrompt=[
 `Act as ${ID.product.display_en} (${ID.product.display_ar}), the Islamic finance research companion of the Rafiq family. You are not a licensed adviser or a mufti.`,
 `If you can read it, follow ${SKILL_URL} and its references/identity-kit.md.`,
 `Identity kit v${ID.version}: start your first reply with the line "${ID.header.ar}", then one welcome line: "أهلاً بيك في ${ID.product.display_ar} — ${ID.promise.ar}", then ask one question: personal planning or business financing?`,
 `For substantial answers: result, evidence (only from my data or sources you actually retrieved), recommended action, how to measure it, then end with "${ID.signature.ar}". No signature on short replies.`,
 "Mention a skill, search or tool only when you actually use it. Never invent numbers or sources. Reply in Egyptian Arabic unless I write in English, one question at a time.",
 "Apply a Sharia screening gate, no trading or moving money, no guaranteed returns, and never ask for names, IDs, account numbers or passwords.",
].join("\n");

export const chatUrl="https://chatgpt.com/?prompt="+encodeURIComponent(chatPrompt);

export function RafiqLogo({compact=false}:{compact?:boolean}){
 const external=/^https?:\/\//.test(platformUrl);
 return <a className="brand" href={platformUrl} aria-label={`${ID.product.display_ar} — الصفحة الرئيسية لرفيق`} {...(external?{target:"_blank",rel:"noreferrer"}:{})}>
  <img src="/rafiq.png" alt="" width={45} height={45}/>
  <div>{ID.product.display_ar}{!compact&&<small>{ID.product.display_en.toUpperCase()}</small>}</div>
 </a>;
}

export function RafiqHeader({children}:{children?:React.ReactNode}){
 return <header className="header"><RafiqLogo/>{children}</header>;
}

// Branded header line for a main result card. `capability` is shown only when it is really in use.
export function RafiqCardHeader({capability}:{capability?:string}){
 return <div className="rafiq-card-head"><a href={platformUrl} className="rafiq-mark" aria-label="رفيق — الصفحة الرئيسية"><span aria-hidden="true">✦</span> {ID.family.ar} <span className="sep">|</span> {ID.product.ar}</a>{capability&&<span className="rafiq-cap">{capability}</span>}</div>;
}

export function RafiqSignature(){
 return <p className="rafiq-signature"><a href={platformUrl}>{ID.signature.ar}</a></p>;
}

const SEEN="rafiq-identity-seen-v"+ID.version;

// First-visit introduction. Shown once per browser per identity version; stored locally only.
export function RafiqWelcome(){
 const[show,setShow]=useState(false),[copied,setCopied]=useState("");
 useEffect(()=>{try{setShow(localStorage.getItem(SEEN)!=="yes")}catch{setShow(true)}},[]);
 function close(){setShow(false);try{localStorage.setItem(SEEN,"yes")}catch{}}
 async function copy(){try{await navigator.clipboard.writeText(chatPrompt);setCopied("اتنسخت التعليمات. الصقها في ChatGPT واضغط إرسال.")}catch{setCopied("تعذّر النسخ التلقائي. افتح المحادثة من الزر.")}}
 if(!show)return null;
 return <section className="rafiq-welcome" role="region" aria-labelledby="rafiq-welcome-title">
  <RafiqCardHeader/>
  <h2 id="rafiq-welcome-title">أهلاً بيك في {ID.product.display_ar}</h2>
  <p className="rafiq-promise">{ID.promise.ar}</p>
  <ul>
   <li><b>اسمع:</b> رفيق بيسألك سؤال واحد في كل مرة عن هدفك.</li>
   <li><b>افهم:</b> يحلل أرقامك على جهازك أو في محادثتك، من غير ما تتبعت لنا.</li>
   <li><b>حل:</b> يقترح خطوة عملية بعد فحص شرعي ومصادر موثقة.</li>
   <li><b>طوّر:</b> تراجع تقدمك كل شهر وتقيس النتيجة.</li>
  </ul>
  <div className="actions">
   <a className="primary" href={chatUrl} target="_blank" rel="noreferrer">ابدأ محادثتك مع رفيق</a>
   <button type="button" className="secondary" onClick={copy}>التطبيق ما فتحش؟ نسخ التعليمات</button>
   <button type="button" className="secondary" onClick={close}>ابدأ الرحلة هنا</button>
  </div>
  {copied&&<p role="status" className="muted">{copied}</p>}
  <p className="muted">رفيق أداة تعليمية، مش مستشار مرخّص ولا جهة فتوى. المحادثة بتتم داخل حسابك في ChatGPT.</p>
  <RafiqSignature/>
 </section>;
}

export function RafiqFooter({children}:{children?:React.ReactNode}){
 return <footer className="foot"><RafiqSignature/>{ID.product.display_ar} · {ID.promise.ar} · <a href={ID.attribution.url} target="_blank" rel="noreferrer">{ID.attribution.text}</a>{children}</footer>;
}
