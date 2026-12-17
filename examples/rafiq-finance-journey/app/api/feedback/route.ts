import { env } from "cloudflare:workers";
const allowed: Record<string, readonly string[]> = {
  lane: ["personal","business","unspecified"],
  helpful: ["1","2","3","4","5"],
  clarity: ["1","2","3","4","5"],
  evidence: ["1","2","3","4","5","unknown"],
  next: ["steps","sources","reminders","language","none"],
};
function json(data: unknown, status=200) {
  return Response.json(data,{status,headers:{"Cache-Control":"no-store"}});
}
export async function POST(req: Request) {
  // Only same-origin browser posts; no account/session data is used.
  const origin=req.headers.get("origin");
  if (origin && origin!==new URL(req.url).origin) return json({error:"origin"},403);
  if (!req.headers.get("content-type")?.includes("application/json")) return json({error:"type"},415);
  let raw: string; try {raw=await req.text()} catch {return json({error:"body"},400)}
  if(raw.length>500)return json({error:"size"},413);
  let body: Record<string,unknown>; try {body=JSON.parse(raw)} catch {return json({error:"json"},400)}
  if(!body || typeof body!=="object" || Array.isArray(body)) return json({error:"body"},400);
  if(Object.keys(body).sort().join(",")!=="clarity,consent,evidence,helpful,lane,next" || body.consent!==true)return json({error:"consent or schema"},400);
  for(const [k,values] of Object.entries(allowed))if(typeof body[k]!=="string" || !values.includes(body[k] as string))return json({error:"invalid choice"},400);
  if(!env.DB)return json({error:"unavailable"},503);
  const month=new Date().toISOString().slice(0,7);
  try{
    const statements=Object.keys(allowed).map(k=>env.DB!.prepare("INSERT INTO feedback_counts(month,metric,answer,count) VALUES(?,?,?,1) ON CONFLICT(month,metric,answer) DO UPDATE SET count=count+1").bind(month,k,body[k]));
    await env.DB.batch(statements);
    return json({ok:true,month});
  }catch{return json({error:"unavailable"},503)}
}
export async function GET(){
  if(!env.DB)return json({error:"unavailable"},503);
  try{
    const data=await env.DB.prepare("SELECT month,metric,answer,count FROM feedback_counts ORDER BY month DESC,metric,answer").all<{month:string;metric:string;answer:string;count:number}>();
    const rows=data.results||[], totals:Record<string,number>={};
    for(const row of rows)if(row.metric==="helpful")totals[row.month]=(totals[row.month]||0)+row.count;
    // Release only aggregate months with at least 10 responses. Never expose any raw records.
    return json({months:Object.entries(totals).filter(([,total])=>total>=10).map(([month,total])=>({month,total,counts:rows.filter(r=>r.month===month&&r.count>=5)}))});
  }catch{return json({error:"unavailable"},503)}
}
