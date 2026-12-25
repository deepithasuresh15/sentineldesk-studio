const $=s=>document.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels={overview:'Security operations',incidents:'Incident queue',events:'Event explorer',runbooks:'Runbook library'};
const sevColors={critical:'#f48c99',high:'#f2b96a',medium:'#a7cbea',low:'#81c9af',info:'#91a6b9'};
const familyNames={identity:'Identity',endpoint:'Endpoint',data:'Data access',cloud:'Cloud',email:'Email',benign:'Routine',general:'General'};
const statuses=['open','investigating','contained','resolved'];
const state={view:'overview',dashboard:null,config:null,scenarios:[],runbooks:[],selected:null,detail:null,detailSeq:0,incidentFilters:{q:'',severity:'',status:''},eventFilters:{q:'',family:'',source:''},runbookFilter:{q:'',family:''}};
const fmt=(v)=>v?new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'}).format(new Date(v))+' UTC':'—';
const nice=v=>String(v||'').replace(/[_-]/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
function badge(v){return '<span class="badge '+esc(v)+'">'+esc(nice(v))+'</span>'}
function notify(message,error=false){const el=$(error?'#error':'#notice');el.textContent=message;el.hidden=false;clearTimeout(el._timer);el._timer=setTimeout(()=>el.hidden=true,7000)}
function loading(){return '<div class="panel loading">Loading synthetic workspace…</div>'}
async function api(url,method='GET',body){const r=await fetch('/api'+url,{method,headers:{'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});const data=await r.json().catch(()=>({detail:'Unexpected server response'}));if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'Invalid request. Check the fields and try again.');return data}
function panelHead(kicker,title,desc=''){return '<div class="panel-head"><div><span class="eyebrow">'+esc(kicker)+'</span><h2>'+esc(title)+'</h2>'+(desc?'<p>'+esc(desc)+'</p>':'')+'</div></div>'}
function selectOptions(items,value,allLabel='All'){return '<option value="">'+esc(allLabel)+'</option>'+items.map(x=>{const [v,t]=Array.isArray(x)?x:[x,nice(x)];return '<option value="'+esc(v)+'"'+(value===v?' selected':'')+'>'+esc(t)+'</option>'}).join('')}
function metric(icon,label,value,caption,tone=''){return '<article class="metric '+tone+'"><div class="metric-top"><span class="metric-icon" aria-hidden="true">'+icon+'</span><small>'+esc(label)+'</small></div><strong>'+esc(value)+'</strong><span class="metric-caption">'+esc(caption)+'</span></article>'}
function donut(data){const n=data.reduce((s,x)=>s+x.count,0),c=2*Math.PI*47;let past=0;
 const rings=data.map(x=>{const v=n?x.count/n*c:0;const p='<circle cx="60" cy="60" r="47" fill="none" stroke="'+sevColors[x.label]+'" stroke-width="13" stroke-dasharray="'+v+' '+(c-v)+'" stroke-dashoffset="'+(-past)+'" transform="rotate(-90 60 60)"/>';past+=v;return v>0?p:''}).join('');
 return '<div class="donut-wrap"><div class="donut"><svg viewBox="0 0 120 120" role="img" aria-label="Incident counts by severity"><circle cx="60" cy="60" r="47" stroke="#263950" stroke-width="13" fill="none"/>'+rings+'</svg><div class="donut-center"><strong>'+n+'</strong><small>incidents</small></div></div><div class="legend">'+data.map(x=>'<div>'+badge(x.label)+'<b>'+x.count+'</b></div>').join('')+'</div></div>'}
function trend(data){const max=Math.max(1,...data.map(x=>x.count));const bars=data.map((x,i)=>{const height=x.count/max*95,xx=29+i*47;return '<g><rect x="'+xx+'" y="'+(119-height)+'" width="26" height="'+height+'" rx="5" fill="#a8cdeb"/><text x="'+(xx+13)+'" y="'+(112-height)+'" text-anchor="middle" class="chart-value">'+x.count+'</text><text x="'+(xx+13)+'" y="140" text-anchor="middle" class="chart-label">'+esc(new Date(x.day+'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}))+'</text></g>'}).join('');
 return '<svg class="trend-svg" viewBox="0 0 365 155" role="img" aria-label="'+esc(data.map(x=>x.day+': '+x.count+' events').join(', '))+'"><path d="M15 119H354M15 72H354M15 25H354" stroke="#2d4058" stroke-dasharray="4 5" fill="none"/>'+bars+'</svg>'}
function row(i){return '<tr class="'+(state.selected===i.id?'selected':'')+'"><td><button class="incident-link" data-incident="'+esc(i.id)+'" aria-label="Open incident '+esc(i.id)+'">'+esc(i.title)+'</button><small>'+esc(i.id)+' · '+esc(i.asset)+'</small></td><td>'+badge(i.severity)+'</td><td><b>'+i.score+'</b><small>/100</small></td><td>'+badge(i.status)+'</td><td><small>'+esc(fmt(i.last_seen))+'</small></td></tr>'}
function queueTable(items){return items.length?'<div class="table-wrap"><table><thead><tr><th>Incident / asset</th><th>Severity</th><th>Score</th><th>Status</th><th>Last signal</th></tr></thead><tbody>'+items.map(row).join('')+'</tbody></table></div>':'<div class="empty">No incidents match these filters.</div>'}
function hero(){
 return '<section class="hero"><div class="hero-copy"><span class="hero-kicker"><i class="status-dot"></i> INCIDENT RESPONSE WORKSPACE</span><h2>Investigate signals.<br><em>Make informed decisions.</em></h2><p>Explore synthetic security alerts, explainable risk scores and human-reviewed incident response guidance in one defensive portfolio lab.</p><div class="hero-actions"><button type="button" data-view="incidents">Open incident queue →</button><button type="button" class="secondary" data-view="runbooks">Review runbooks</button></div></div><div class="hero-visual" aria-hidden="true"><svg viewBox="0 0 320 225" fill="none"><defs><radialGradient id="a"><stop stop-color="#a8cdeb" stop-opacity=".2"/><stop offset="1" stop-color="#a8cdeb" stop-opacity="0"/></radialGradient></defs><circle cx="160" cy="112" r="110" fill="url(#a)"/><g stroke="#9bbbdc" stroke-opacity=".3"><circle cx="160" cy="112" r="96"/><circle cx="160" cy="112" r="77" stroke-dasharray="3 6"/><circle cx="160" cy="112" r="57"/><path d="M25 112h270M160 5v214M54 46l212 132M54 178 266 46"/></g><path d="m160 45 46 18v48c0 34-22 59-46 70-24-11-46-36-46-70V63z" fill="#192f47" stroke="#b6d8ef" stroke-width="2.5"/><path d="m135 111 16 16 32-39" stroke="#b8d8ee" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="235" cy="47" r="5" fill="#f2b96a"/><circle cx="83" cy="174" r="4" fill="#a8cdeb"/><circle cx="245" cy="144" r="3" fill="#f2b96a"/></svg><div class="signal-tag">◉ EXPLAINABLE TRIAGE</div></div></section>'
}
function overview(){
 const d=state.dashboard;if(!d)return loading();
 return hero()+'<div class="section-line"><div><h2>Security snapshot</h2><p>Calculated from local demo records</p></div><span class="eyebrow">ACTUAL SYNTHETIC RECORDS</span></div>'+
 '<div class="metrics">'+metric('◎','Active incidents',d.active_incidents,'Open, investigating or contained')+metric('⚠','Critical active',d.critical_incidents,'Highest rule-based priority','amber')+metric('≋','Synthetic events',d.total_events,'Stored in local SQLite')+metric('✓','Resolved cases',d.resolved,'Demo lifecycle only','green')+'</div>'+
 '<div class="analytics-grid"><section class="panel">'+panelHead('SIGNAL INTELLIGENCE','Incident severity')+donut(d.severity)+'</section><section class="panel">'+panelHead('OBSERVED ACTIVITY','Events · last 7 days','UTC dates; real synthetic event records')+trend(d.trend)+'</section><section class="panel sources-panel">'+panelHead('EVENT SOURCES','Source breakdown')+'<div class="source-list">'+d.sources.map(s=>'<div><span>'+esc(s.source)+'</span><b>'+s.count+'</b></div>').join('')+'</div></section></div>'+
 '<section class="panel">'+panelHead('TRIAGE PRIORITY','Incident queue','Select a simulated case to review timeline, evidence and response suggestions.')+queueTable(d.incidents.slice(0,5))+'<div class="panel-foot"><button data-view="incidents" class="secondary" type="button">View all incidents →</button><small>Latest event: '+esc(fmt(d.latest_event))+'</small></div></section>'
}
function filters(){
 const f=state.incidentFilters;return '<form class="filters" id="incident-filters"><label>Search<input name="q" value="'+esc(f.q)+'" placeholder="Incident, asset or family"></label><label>Severity<select name="severity">'+selectOptions(['critical','high','medium','low'],f.severity,'All severities')+'</select></label><label>Status<select name="status">'+selectOptions(statuses,f.status,'All statuses')+'</select></label><button type="submit" class="secondary">Apply filters</button></form>'
}
async function renderIncidents(){
 const q=new URLSearchParams(Object.entries(state.incidentFilters).filter(([,v])=>v!==''));const result=await api('/incidents?'+q);
 if(state.view!=='incidents')return;
 let items=result.items;if(!items.some(i=>i.id===state.selected))state.selected=items[0]?.id||null;
 $('#content').innerHTML='<section class="panel">'+panelHead('DEMO CASE MANAGEMENT','Incident queue','Search or filter cases, then select an incident to investigate.')+filters()+'<p class="tiny">'+result.count+' matching cases</p>'+queueTable(items)+'</section><div id="incident-detail">'+(state.selected?loading():'<div class="panel empty">Select an incident to see its evidence.</div>')+'</div>';
 if(state.selected)await loadDetail(state.selected);
}
function incidentDetail(d){
 const opts=[d.status,...d.allowed_statuses].map(s=>'<option value="'+s+'">'+nice(s)+(s===d.status?' (current)':'')+'</option>').join('');
 return '<section class="panel incident-heading"><div class="incident-heading-main"><span class="eyebrow">'+esc(d.id)+' / '+esc(familyNames[d.family]||d.family)+'</span><h2>'+esc(d.title)+'</h2><p><b>'+esc(d.asset)+'</b> · First observed '+esc(fmt(d.first_seen))+' · '+d.event_count+' linked events</p><div class="chips">'+badge(d.severity)+badge(d.status)+'<span class="subtle-chip">SYNTHETIC</span></div></div><div class="score-card"><small>Rule-based severity</small><strong>'+d.score+'<span>/100</span></strong><progress class="severity-progress '+esc(d.severity)+'" max="100" value="'+d.score+'" aria-label="Rule-based score"></progress></div></section>'+
 '<div class="detail-grid"><section class="panel">'+panelHead('01 / CORRELATION','Why this was grouped',d.correlation)+'<div class="reasons">'+d.reasons.map(r=>'<div><b class="'+(r.points<0?'neutral':'')+'">'+(r.points>=0?'+':'')+r.points+'</b><span>'+esc(r.reason)+'</span></div>').join('')+'</div><p class="callout">Severity is a deterministic prioritization score, not a probability or confirmed attack.</p></section>'+
 '<section class="panel">'+panelHead('02 / HUMAN REVIEW','Demo incident workflow','Status changes are local labels only; no external isolation or remediation occurs.')+'<form id="status-form" class="stack"><label>Status<select name="status">'+opts+'</select></label><label>Demo analyst note<textarea name="note" maxlength="400" placeholder="Optional synthetic case note (never enter real security data)."></textarea></label><button type="submit">Update demo state</button></form><div class="history">'+d.history.slice(0,4).map(h=>'<div><small>'+esc(fmt(h.timestamp))+' · '+esc(nice(h.action))+'</small><p>'+esc(h.note)+'</p></div>').join('')+'</div></section></div>'+
 '<section class="panel">'+panelHead('03 / EVIDENCE','Incident timeline','Linked synthetic alerts ordered by event time.')+'<div class="timeline">'+d.events.map(e=>'<article><span class="timeline-dot '+esc(e.severity)+'"></span><div><small>'+esc(fmt(e.timestamp))+' · '+esc(e.source)+'</small><div class="timeline-title"><h3>'+esc(e.signal)+'</h3>'+badge(e.severity)+'</div><p>'+esc(e.message)+'</p></div></article>').join('')+'</div></section>'+
 '<section class="panel copilot-panel">'+panelHead('04 / EVIDENCE COPILOT','Summarize & review recommendations','Cited runbook retrieval and evidence. Recommendations are suggestions for authorized analysts, never executed.')+
 '<form id="brief-form" class="stack"><label>Question or focus (optional)<input name="question" maxlength="300" placeholder="e.g. What evidence supports this alert?"></label>'+
 (state.config?.model_available?'<label class="check"><input type="checkbox" name="use_model"> Use configured '+esc(state.config.model_mode)+' summary'+(state.config.remote?' (hosted provider)':'')+'</label>':'<p class="tiny">Evidence-only mode is fully available without a key. Optional model configuration is documented in the README.</p>')+
 '<button type="submit">Generate cited brief</button></form><div id="brief-output" aria-live="polite">'+loading()+'</div></section>'
}
async function loadDetail(id){
 const seq=++state.detailSeq;state.selected=id;$('#incident-detail').innerHTML=loading();
 try{const d=await api('/incidents/'+encodeURIComponent(id));if(state.view!=='incidents'||seq!==state.detailSeq)return;state.detail=d;$('#incident-detail').innerHTML=incidentDetail(d);await loadBrief('',false,seq)}catch(e){notify(e.message,true)}
}
function briefHTML(b){
 return '<div class="brief-meta"><span class="mode-pill">'+(b.mode==='model-summary'?'MODEL SUMMARY · OPT-IN':'EVIDENCE ONLY · OFFLINE')+'</span><span class="tiny">Read-only suggestions</span></div><p class="callout">'+esc(b.warning)+'</p><div class="summary-block"><h3>Incident summary</h3><p>'+esc(b.summary)+'</p></div><h3>Recommended human-review actions</h3><ol class="recommendations">'+b.actions.map(a=>'<li>'+esc(a.text)+' <a href="#source-'+esc(a.reference)+'" class="ref">'+esc(a.reference)+'</a></li>').join('')+'</ol><h3>Sources & citations</h3><div class="citations">'+b.sources.map(s=>'<details id="source-'+esc(s.id)+'"><summary><span class="ref">['+esc(s.id)+']</span> '+esc(s.title)+' <small>'+esc(s.kind)+'</small></summary><p>'+esc(s.text)+'</p>'+(s.timestamp?'<small>'+esc(fmt(s.timestamp))+'</small>':'')+'</details>').join('')+'</div>'
}
async function loadBrief(question,useModel,seq=state.detailSeq){
 const id=state.selected;try{const b=await api('/incidents/'+encodeURIComponent(id)+'/brief','POST',{question,use_model:useModel});if(state.view==='incidents'&&seq===state.detailSeq&&state.selected===id&&$('#brief-output'))$('#brief-output').innerHTML=briefHTML(b)}catch(e){notify(e.message,true);if($('#brief-output'))$('#brief-output').innerHTML='<div class="empty">Could not generate the brief. Please retry.</div>'}
}
function eventFilters(){
 const f=state.eventFilters;return '<form id="event-filters" class="filters"><label>Search events<input name="q" placeholder="Asset, source or alert text" value="'+esc(f.q)+'"></label><label>Family<select name="family">'+selectOptions(Object.entries(familyNames).filter(x=>x[0]!=='general'),f.family,'All families')+'</select></label><label>Source<select name="source">'+selectOptions(state.dashboard?.sources?.map(x=>[x.source,x.source])||[],f.source,'All sources')+'</select></label><button type="submit" class="secondary">Apply filters</button></form>'
}
async function renderEvents(){
 const result=await api('/events?'+new URLSearchParams(state.eventFilters));if(state.view!=='events')return;
 $('#content').innerHTML='<section class="panel">'+panelHead('LOCAL EVENT RECORDS','Event explorer','All events are controlled synthetic examples, not live network or device monitoring.')+eventFilters()+'<p class="tiny">'+result.count+' matching synthetic records (up to 200)</p>'+(result.items.length?'<div class="table-wrap"><table><thead><tr><th>Time (UTC)</th><th>Signal</th><th>Asset</th><th>Source</th><th>Weight</th><th>Observation</th></tr></thead><tbody>'+result.items.map(e=>'<tr><td><small>'+esc(fmt(e.timestamp))+'</small></td><td><b>'+esc(e.signal)+'</b><small>'+esc(familyNames[e.family])+'</small></td><td>'+esc(e.asset)+'</td><td>'+esc(e.source)+'</td><td>'+e.weight+' '+badge(e.severity)+'</td><td>'+esc(e.message)+'</td></tr>').join('')+'</tbody></table></div>':'<div class="empty">No events match these filters.</div>')+'</section>'
}
function renderRunbooks(){
 const f=state.runbookFilter,q=f.q.toLowerCase().trim();const items=state.runbooks.filter(r=>(!f.family||r.family===f.family)&&(!q||(r.title+' '+r.keywords+' '+r.excerpt).toLowerCase().includes(q)));
 $('#content').innerHTML='<section class="panel">'+panelHead('CURATED DEFENSIVE REFERENCES','Runbook library','Human-reviewed triage guidance. The assistant retrieves relevant excerpts and never executes actions.')+'<form id="runbook-filters" class="filters"><label>Search runbooks<input name="q" value="'+esc(f.q)+'" placeholder="e.g. identity evidence"></label><label>Family<select name="family">'+selectOptions(Object.entries(familyNames).filter(x=>x[0]!=='benign'),f.family,'All families')+'</select></label><button type="submit" class="secondary">Filter runbooks</button></form><div class="runbook-grid">'+(items.length?items.map(r=>'<article class="runbook"><div><span class="ref">'+esc(r.id)+'</span><span class="subtle-chip">'+esc(familyNames[r.family])+'</span></div><h3>'+esc(r.title)+'</h3><p>'+esc(r.excerpt)+'</p><small>Suggested review: '+esc(r.action)+'</small></article>').join(''):'<div class="empty">No matching runbooks.</div>')+'</div></section>'
}
function mobileOpen(open){$('#sidebar').classList.toggle('open',open);$('#mobile-overlay').hidden=!open;$('#nav-toggle').setAttribute('aria-expanded',String(open))}
async function navigate(view,selected=null){
 if(!labels[view])return;state.view=view;if(selected)state.selected=selected;
 $('#page-title').textContent=labels[view];document.querySelectorAll('.nav[data-view]').forEach(b=>{b.classList.toggle('active',b.dataset.view===view);if(b.dataset.view===view)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 mobileOpen(false);$('#content').innerHTML=loading();
 try{if(view==='overview')$('#content').innerHTML=overview();else if(view==='incidents')await renderIncidents();else if(view==='events')await renderEvents();else renderRunbooks()}catch(e){notify(e.message,true);$('#content').innerHTML='<section class="panel empty">Unable to load this view.</section>'}
}
async function refresh(){try{const [d,c,s,r]=await Promise.all([api('/dashboard'),api('/config'),api('/scenarios'),api('/runbooks')]);state.dashboard=d;state.config=c;state.scenarios=s.items;state.runbooks=r.items;await navigate(state.view)}catch(e){notify(e.message,true)}}
document.addEventListener('click',e=>{
 const view=e.target.closest('[data-view]');if(view){navigate(view.dataset.view);return}
 const i=e.target.closest('[data-incident]');if(i){navigate('incidents',i.dataset.incident);return}
 if(e.target.closest('#nav-toggle')){mobileOpen(!$('#sidebar').classList.contains('open'));return}
 if(e.target.closest('#mobile-overlay')){mobileOpen(false);return}
 if(e.target.closest('#refresh')){refresh();return}
 if(e.target.closest('#scenario-open')){$('#scenario-select').innerHTML=state.scenarios.map(s=>'<option value="'+esc(s.id)+'">'+esc(s.label)+' ('+s.events+' events)</option>').join('');$('#scenario-dialog').showModal();return}
 if(e.target.closest('[data-close-dialog]')){$('#scenario-dialog').close();return}
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')mobileOpen(false)});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!f.id)return;e.preventDefault();const data=Object.fromEntries(new FormData(f));const button=f.querySelector('[type=submit]');if(button)button.disabled=true;
 try{
 if(f.id==='incident-filters'){state.incidentFilters=data;await renderIncidents()}
 else if(f.id==='event-filters'){state.eventFilters=data;await renderEvents()}
 else if(f.id==='runbook-filters'){state.runbookFilter=data;renderRunbooks()}
 else if(f.id==='status-form'){await api('/incidents/'+encodeURIComponent(state.selected)+'/status','POST',data);state.dashboard=await api('/dashboard');notify('Demo incident state saved. No external action was executed.');await renderIncidents()}
 else if(f.id==='brief-form'){$('#brief-output').innerHTML=loading();await loadBrief(data.question||'',data.use_model==='on')}
 else if(f.id==='scenario-form'){const id=$('#scenario-select').value;const result=await api('/scenarios/'+encodeURIComponent(id),'POST',{});$('#scenario-dialog').close();state.dashboard=await api('/dashboard');notify(result.added+' synthetic events added to the local demo.');state.incidentFilters={q:result.asset,severity:'',status:''};await navigate('incidents')}
 }catch(err){notify(err.message,true)}finally{if(button)button.disabled=false}
});
refresh();
