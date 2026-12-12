import {useEffect,useState} from "react";
import {api,ApiError} from "../lib/api";
import {Badge,Button,Card,Input,Spinner} from "../components/ui";
import type {Job,SkillDefinition,SkillRun,UserSkill} from "../lib/types";
const msg=(e:unknown)=>e instanceof ApiError?e.code+": "+e.message:String(e);

function parseDraft(raw:string):SkillDefinition|null{
  try{
    const value=JSON.parse(raw) as Partial<SkillDefinition>;
    if(value.schema_version!==1||typeof value.name!=="string"||typeof value.description!=="string"||!Array.isArray(value.steps))return null;
    return value as SkillDefinition;
  }catch{return null;}
}

const stepLabels:Record<SkillDefinition["steps"][number]["action"],string>={
  statistics:"Calculate raster statistics",
  time_series:"Extract a time series",
  calculate_index:"Calculate a spectral index",
  set_style:"Update a layer style",
};

async function wait(id:string):Promise<Job>{for(let i=0;i<180;i++){const j=await api.getJob(id);if(["succeeded","failed","cancelled"].includes(j.status))return j;await new Promise(r=>window.setTimeout(r,750));}throw Error("Skill run timed out");}
export function SkillsView(){const [skills,setSkills]=useState<UserSkill[]>([]),[id,setId]=useState(""),[runs,setRuns]=useState<SkillRun[]>([]),[name,setName]=useState(""),[description,setDescription]=useState(""),[draft,setDraft]=useState(""),[model,setModel]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState<string|null>(null),[notice,setNotice]=useState("");
async function refresh(){const s=await api.listSkills();setSkills(s);if(!id&&s[0])setId(s[0].id);}
useEffect(()=>{void refresh().catch(e=>setError(msg(e)));},[]);useEffect(()=>{if(id)void api.skillRuns(id).then(setRuns).catch(e=>setError(msg(e)));else setRuns([]);},[id]);
async function generate(){setBusy(true);setError(null);try{const r=await api.draftSkill(description.trim(),name.trim()||undefined);setDraft(JSON.stringify(r.definition,null,2));setModel(r.model);setNotice("Review the generated definition before saving.");}catch(e){setError(msg(e));}finally{setBusy(false);}}
async function save(){setBusy(true);setError(null);try{const s=await api.saveSkill(JSON.parse(draft) as SkillDefinition);setSkills(await api.listSkills());setId(s.id);setNotice("Saved "+s.name+" · v"+s.version);}catch(e){setError(e instanceof SyntaxError?"Invalid JSON":msg(e));}finally{setBusy(false);}}
async function execute(){setBusy(true);setError(null);try{const q=await api.runSkill(id),j=await wait(q.job_id);if(j.status!=="succeeded")throw Error(j.error_code??j.status);setNotice("Run completed: "+q.run_id);setRuns(await api.skillRuns(id));}catch(e){setError(msg(e));}finally{setBusy(false);}}
const active=skills.find(s=>s.id===id),preview=draft?parseDraft(draft):null;return <div className="space-y-3 p-3"><Card><div className="mb-2 flex justify-between text-sm font-medium"><span>Saved skills</span><Badge>{skills.length}</Badge></div>{skills.map(s=><button key={s.id} onClick={()=>setId(s.id)} className={`mb-1 flex w-full items-center gap-2 rounded p-2 text-left text-xs ${id===s.id?"bg-emerald-900/40":"hover:bg-neutral-800"}`}><span className="min-w-0 flex-1 truncate">{s.name}</span><Badge>v{s.version}</Badge></button>)}{active&&<><p className="mt-2 text-xs text-neutral-400">{active.description}</p><Button className="mt-2" disabled={busy||active.status!=="active"} onClick={()=>void execute()}>{busy?<Spinner/>:"Run skill"}</Button></>}</Card>
<Card><div className="mb-2 text-sm font-medium">Natural-language skill builder</div><Input value={name} onChange={setName} placeholder="Optional name"/><textarea value={description} onChange={e=>setDescription(e.target.value)} rows={4} className="mt-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm" placeholder="Describe the geospatial workflow…"/><Button className="mt-2" disabled={busy||!description.trim()} onClick={()=>void generate()}>{busy?<Spinner/>:"Generate draft"}</Button>{model&&<p className="mt-1 text-[10px] text-neutral-500">Model: {model}</p>}</Card>
{draft&&<Card><div className="mb-2 text-sm font-medium">Review workflow</div>{preview?<><div className="mb-3 rounded border border-neutral-800 bg-neutral-950/60 p-2"><div className="text-sm font-medium">{preview.name}</div><p className="mt-1 text-xs text-neutral-400">{preview.description}</p></div><ol className="space-y-2">{preview.steps.map((step,index)=><li key={index} className="rounded border border-neutral-800 p-2"><div className="flex items-center gap-2"><Badge>{index+1}</Badge><span className="text-xs font-medium">{stepLabels[step.action]??step.action}</span></div><pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words text-[10px] text-neutral-400">{JSON.stringify(step.params,null,2)}</pre></li>)}</ol></>:<p role="alert" className="text-xs text-amber-300">The draft is not valid schema-version 1 JSON yet. Review the advanced definition before saving.</p>}<details className="mt-3"><summary className="cursor-pointer text-xs text-neutral-400">Advanced definition editor (JSON)</summary><textarea value={draft} onChange={e=>setDraft(e.target.value)} rows={12} spellCheck={false} className="mt-2 w-full rounded border border-neutral-700 bg-neutral-950 p-2 font-mono text-[11px]"/></details><p className="mt-2 text-[10px] text-neutral-500">Saving sends the full definition to the backend for schema and workspace-reference validation. No generated code is executed.</p><Button className="mt-2" disabled={busy||!preview} onClick={()=>void save()}>{busy?<Spinner/>:"Validate and save version"}</Button></Card>}
<Card><div className="mb-2 text-sm font-medium">Run history</div>{runs.map(r=><div key={r.id} className="mb-2 rounded border border-neutral-800 p-2 text-xs"><div className="flex justify-between"><span>{r.id.slice(0,8)} · v{r.skill_version}</span><Badge tone={r.status==="succeeded"?"ok":r.status==="failed"?"bad":"info"}>{r.status}</Badge></div>{r.error_code&&<p className="text-red-400">{r.error_code}</p>}</div>)}</Card>
{notice&&<p role="status" className="text-xs text-emerald-300">{notice}</p>}{error&&<p role="alert" className="text-xs text-red-400">{error}</p>}</div>;}