'use strict';
const $=s=>document.querySelector(s);
const el=(tag,cls='',text='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e};
const paths={search:'M20 20l-5-5M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0',pin:'M12 22S4 14 4 9a8 8 0 1 1 16 0c0 5-8 13-8 13ZM15 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0',save:'M6 3H18Q19 3 19 4V21L12 16L5 21V4Q5 3 6 3Z',info:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6M12 7v.5',refresh:'M20 9a8 8 0 1 0 0 6M20 4v5h-5',filter:'M3 7h18M3 17h18M8 4v6M16 14v6'};
function icon(key){
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');
 const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',paths[key]);svg.append(path);
 const i=el('i');i.append(svg);return i;
}
document.querySelectorAll('[data-icon]').forEach(i=>i.replaceWith(icon(i.dataset.icon)));
const groups={mode:['Work arrangement','Remote','Hybrid','On-site'],kinds:['Job type','Internship','Working student','Full-time','Part-time','Trainee','Contract','Freelance'],level:['Experience','Early career','Senior'],field:['Specialism','Security','Embedded','Support','Infrastructure','Testing']};
let data={jobs:[]},only=false,limit=12,selected=new Set(),saved=new Set(),storage='',query='',city='';
const includes=(j,k,v)=>k==='kinds'?j.kinds.includes(v):j[k]===v;
const age=j=>j.date?new Date(j.date+'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}):'';
function updateSaved(){
 $('#total').textContent=data.jobs.filter(j=>saved.has(j.id)).length;
 $('#saved').classList.toggle('active',only);$('#explore').classList.toggle('active',!only);
}
function saveBtn(j){
 const b=el('button','save');b.append(icon('save'));
 const sync=()=>{b.setAttribute('aria-pressed',String(saved.has(j.id)));b.setAttribute('aria-label',(saved.has(j.id)?'Unsave ':'Save ')+j.title)};
 sync();b.onclick=()=>{
  if(saved.has(j.id))saved.delete(j.id);else saved.add(j.id);
  try{localStorage.setItem(storage,JSON.stringify([...saved]))}catch{$('#status').textContent='Bookmarks available for this session only'}
  sync();render();
 };return b;
}
function tags(j){
 const box=el('div','tags');
 for(const v of [j.field,...j.kinds,...(j.mode==='Unspecified'?[]:[j.mode]),...(j.level==='Unspecified'?[]:[j.level])]){
  box.append(el('span',v===j.field?'track':['Remote','Early career'].includes(v)?'accent':'',v));
 }return box;
}
function logo(j){
 const chunks=j.company.replace(/([a-z])([A-Z])/g,'$1 $2').trim().split(/\s+/);
 const initials=(chunks[0][0]+(chunks[1]?.[0]||chunks[0][1]||'')).toUpperCase();
 const logo=el('div','logo l'+(j.company.charCodeAt(0)%5),initials);logo.setAttribute('aria-hidden','true');return logo;
}
const dialog=$('dialog'),article=$('article');
function detail(j){
 const row=el('div','row');row.append(logo(j),el('strong','',j.company),saveBtn(j));
 const title=el('h2','',j.title);title.id='modalHeading';
 article.replaceChildren(row,title,el('div','meta',j.city),tags(j));
 if(data.demo)article.append(el('p','','Fictional example. Switch to live mode for source listings.'));
 else{
  article.append(el('p','',age(j)?'Arbeitnow record created on '+age(j)+'. The original posting date may differ.':'Original publication date unknown.'),
  el('p','','Check the employer’s current requirements, location, language, hours and application deadline. Missing details are unconfirmed.'));
  if(/^https:\/\/www\.arbeitnow\.com\/jobs\/[a-zA-Z0-9_./-]+$/.test(j.url)&&!j.url.includes('..')){
   const a=el('a','primary','View on Arbeitnow ↗');a.href=j.url;a.target='_blank';a.rel='noopener noreferrer';article.append(a);
  }
 }
 dialog.showModal();
}
function card(j){
 const item=el('div','card'),body=el('div','content'),button=el('button','job',j.title);
 button.onclick=()=>detail(j);
 const location=el('div','meta');location.append(icon('pin'),j.city);
 body.append(el('div','company',j.company),button,location,tags(j));
 item.append(logo(j),body,saveBtn(j),el('span','elapsed',age(j)));return item;
}
function facets(){
 $('#facets').replaceChildren();
 for(const [k,[name,...opts]] of Object.entries(groups)){
  const group=el('div','group');group.append(el('h3','',name));
  for(const opt of opts){
   const label=el('label'),input=el('input');input.type='checkbox';input.checked=selected.has(opt);
   input.onchange=()=>{if(input.checked)selected.add(opt);else selected.delete(opt);limit=12;render()};
   label.append(input,opt,el('span','',String(data.jobs.filter(j=>includes(j,k,opt)).length)));group.append(label);
  }$('#facets').append(group);
 }
}
function render(){
 updateSaved();
 const words=query.toLowerCase().trim().split(/\s+/);
 const rows=data.jobs.filter(j=>(!only||saved.has(j.id))&&(!city||j.city===city)&&
  words.every(w=>[j.title,j.company,j.field,j.city,...j.kinds,j.mode].join(' ').toLowerCase().includes(w))&&
  Object.entries(groups).every(([k,[,...opts]])=>{const a=opts.filter(o=>selected.has(o));return !a.length||a.some(o=>includes(j,k,o))}));
 const sort=$('#sort').value;
 rows.sort((a,b)=>sort==='alpha'?a.company.localeCompare(b.company):
  (sort==='early'?Number(b.level==='Early career')-Number(a.level==='Early career'):0)||(b.date||'').localeCompare(a.date||''));
 $('#count').textContent=rows.length+(only?' saved':'')+(rows.length===1?' job':' jobs');
 $('#cards').replaceChildren(...rows.slice(0,limit).map(card));$('#more').hidden=limit>=rows.length;
 $('#active').replaceChildren();
 for(const opt of selected){
  const btn=el('button','',opt+' ×');btn.onclick=()=>{selected.delete(opt);facets();render()};$('#active').append(btn);
 }
 if(!rows.length){
  const empty=el('div','empty'),back=el('button','link',only?'Explore jobs':'Clear search and filters');
  back.onclick=()=>{only=false;reset()};
  empty.append(el('h3','',only?'No matching saved jobs':'No matches yet'),el('p','','Try fewer filters or another keyword.'),back);$('#cards').append(empty);
 }
}
function reset(){
 selected.clear();query=city=$('#city').value=$('#query').value='';limit=12;facets();render();
}
async function load(background=false){
 try{
  const res=await fetch('board.json',{cache:'no-store'});if(!res.ok)throw Error();
  const next=await res.json();
  if(!Array.isArray(next.jobs)||!next.jobs.length)throw Error();
  if(background===true && next.demo===data.demo && next.updated===data.updated)return;
  if(dialog.open)dialog.close();
  data=next;storage='atlas-v1-'+(data.demo?'demo':'live');
  try{saved=new Set(JSON.parse(localStorage.getItem(storage)||'[]'))}catch{saved=new Set()}
  $('#city').replaceChildren(new Option('All locations',''),...[...new Set(data.jobs.map(j=>j.city))].sort().map(v=>new Option(v,v)));
  $('#city').value=city;if($('#city').selectedIndex<0)city=$('#city').value='';
  $('#status').textContent=data.demo?'Demo · Fictional listings · Offline':
    (Date.now()/1000-data.updated>21600?'Older snapshot · ':'')+'Arbeitnow · Updated '+new Date(data.updated*1000).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Berlin'})+' Berlin';
  facets();render();
 }catch{$('#status').textContent='Could not read the local feed. Start atlas.py and reload.'}
}
$('#search').onsubmit=e=>{e.preventDefault();query=$('#query').value;city=$('#city').value;limit=12;render()};
$('#query').onsearch=()=>{if(!$('#query').value){query='';render()}};
$('#clear').onclick=reset;
$('#more').onclick=()=>{limit+=12;render()};
$('#explore').onclick=()=>{only=false;reset()};
$('#saved').onclick=()=>{only=true;reset()};
$('#filter').onclick=()=>{$('aside').classList.toggle('open');if($('aside').classList.contains('open'))$('aside').scrollIntoView()};
$('#reload').onclick=load;
$('#close').onclick=()=>dialog.close();
dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
$('#info').setAttribute('aria-label','About RoleAtlas');
$('#info').onclick=()=>{
 const title=el('h2','','About RoleAtlas DE');title.id='modalHeading';
 article.replaceChildren(title,el('p','','Browse security, embedded, infrastructure, testing and support roles from Germany’s Arbeitnow feed. Demo listings are fictional.'),
 el('p','','In live mode the local server checks up to five recent pages every six hours while running. Reload reads the local snapshot. A role can leave the feed before it closes.'),
 el('p','','Filters use job titles and source labels. Remote is a source signal, not a guarantee of work from anywhere. Confirm the location and eligibility with the employer.'),
 el('p','','Saved listing IDs stay in this browser. Only jobs in the current snapshot appear here. No sign-in, tracking, document uploads or submissions.'));
 dialog.showModal();
};
load();
setInterval(()=>{if(!document.hidden&&!dialog.open)load(true)},60000);
