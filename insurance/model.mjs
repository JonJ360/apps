export const OWNER='b605d98f-498e-4a94-94cf-e055ed2b5fcc';
// Insurance-only presentation scope; Corporate records and dossier history remain intact.
export const insuranceExcluded=(db,id)=>(db?.company_reviews||[]).some(r=>!r.archived&&(r.entity_id||r.data?.entity_id)===id&&r.data?.insurance_excluded===true);
export const KINDS=['policies','policy_entities','documents','document_links','terms','requests','associations','company_reviews','entity_maps'];
export function groupLegacy(rows){
 const result=[],keys=new Map();
 const keyFor=d=>{const hash=d.source?.match(/(?:original |source )?SHA256\s+([a-f0-9]{64})/i)?.[1];return hash?JSON.stringify([d.carrier,d.policy_number,d.starts_on,d.ends_on,hash,d.policy_type]):null};
 const approved=new Set(rows.filter(r=>/same shared policy|explicit co-insured linkage|additional named insured endorsement|certificate insured box expressly lists both/i.test(r.data.notes||'')).map(r=>keyFor(r.data)).filter(Boolean));
 for(const r of rows){const candidate=keyFor(r.data),key=candidate&&approved.has(candidate)?candidate:r.id;
 if(!keys.has(key)){keys.set(key,result.length);result.push([])}result[keys.get(key)].push(r);
 }return result;
}
export const validVin=v=>typeof v==='string'&&/^[A-HJ-NPR-Z0-9]{17}$/.test(v);
export function packetEligible(d,date){return d.status==='ready'&&d.privacy_reviewed===true&&!d.superseded&&(!d.ends_on||d.ends_on>date)&&['declarations','endorsement','certificate','card','binder'].includes(d.classification)}
export function termStatus(d,date){if(!d.starts_on||!d.ends_on)return 'Term not established';return d.starts_on<=date&&date<d.ends_on?'Printed term includes selected date':d.ends_on<=date?'Printed term ended — continuation not established':'Future printed term'}
export function evidenceClass(s){s=String(s).toLowerCase();if(/certificate|acord/.test(s))return 'certificate';if(/quote|proposal/.test(s))return 'quote';if(/invoice|bill|payment/.test(s))return 'billing';if(/endorsement|amend/.test(s))return 'endorsement';if(/card/.test(s))return 'card';if(/binder/.test(s))return 'binder';if(/declaration|issued/.test(s))return 'declarations';return 'unknown'}
export const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export async function sha256(bytes){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('')}
export const safeName=s=>String(s).replace(/[^a-zA-Z0-9._ -]/g,'_').slice(-110)||'evidence.pdf';
