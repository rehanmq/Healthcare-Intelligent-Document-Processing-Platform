const $ = (id) => document.getElementById(id);
let selected = null;
let draft = {};
const required = {claim: ['member_id','provider_npi','service_date','billed_amount'], enrollment: ['member_id','plan_id','effective_date'], correspondence: ['member_id','subject'], unknown: []};
function message(text, error=false) { $('message').textContent=text; $('message').className=error?'error':''; }
async function api(path, options={}) {
  const response = await fetch(path, {...options, headers: {'X-API-Key':$('api-key').value, ...options.headers}});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail==='string' ? data.detail : JSON.stringify(data.detail));
  return data;
}
function badge(status) { const node=document.createElement('span'); node.className='badge '+status; node.textContent=status.replaceAll('_',' '); return node; }
async function loadQueue() {
  const status=$('filter').value;
  const records=await api('/documents'+(status?'?status='+encodeURIComponent(status):''));
  $('queue').replaceChildren();
  if (!records.length) { const p=document.createElement('p'); p.className='muted'; p.textContent='No documents in this queue. Upload a sample to begin.'; $('queue').append(p); }
  records.forEach(record=>{
    const row=document.createElement('div'); row.className='queue-item'; row.tabIndex=0; row.setAttribute('role','button');
    const title=document.createElement('strong'); title.textContent=record.effective_document_type.toUpperCase()+' · '+record.id.slice(0,8);
    const time=document.createElement('small'); time.textContent=' · '+new Date(record.created_at).toLocaleTimeString();
    row.append(title,badge(record.status),time); row.onclick=()=>show(record); row.onkeydown=e=>{if(e.key==='Enter')show(record);}; $('queue').append(row);
  });
}
function renderFields() {
  $('fields').replaceChildren();
  const names=[...new Set([...(required[$('doc-type').value]||[]),...Object.keys(selected.effective_fields)])];
  names.forEach(name=>{
    const field=selected.extraction.fields[name];
    const container=document.createElement('div'); container.className='field';
    const head=document.createElement('div'); head.className='field-head';
    const label=document.createElement('label'); label.textContent=name.replaceAll('_',' '); label.htmlFor='field-'+name;
    const confidence=document.createElement('small'); confidence.textContent=field?.confidence!=null?'Model confidence '+(field.confidence*100).toFixed(1)+'%':'Unscored';
    head.append(label,confidence);
    const input=document.createElement('input'); input.id='field-'+name; input.dataset.field=name; input.maxLength=500; input.value=draft[name]||''; input.disabled=selected.status!=='needs_review';
    const evidence=document.createElement('div'); evidence.className='evidence'; evidence.textContent='Source: '+(field?.source_text||'No matching source field found.');
    container.append(head,input,evidence); $('fields').append(container);
  });
}
function show(record) {
  selected=record; draft={...record.effective_fields}; $('empty').hidden=true; $('record').hidden=false; $('output').hidden=true;
  $('detail-title').textContent=record.effective_document_type.toUpperCase()+' · '+record.id.slice(0,8);
  $('record-status').replaceChildren(badge(record.status));
  $('metadata').textContent='Provider: '+record.extraction.provider+' · Version: '+record.version+' · Processing: '+record.processing_ms+' ms · ID: '+record.id;
  $('doc-type').value=record.effective_document_type; $('doc-type').disabled=record.status!=='needs_review';
  $('source').textContent=record.extraction.text_preview||'No source text returned. Inspect the original upload before entering or verifying values.';
  $('issues').replaceChildren();
  record.validation_issues.forEach(issue=>{const line=document.createElement('div'); line.textContent=(issue.field?issue.field+': ':'')+issue.message; $('issues').append(line);});
  $('verified').checked=false; $('accept').disabled=record.status!=='needs_review'; $('reject').disabled=record.status!=='needs_review'; $('export').disabled=record.status!=='accepted';
  renderFields();
}
async function review(decision) {
  if (!selected) return;
  if (decision==='accept'&&!$('verified').checked) throw new Error('Verify the source and check the confirmation box first.');
  const body={expected_version:selected.version,decision,reviewer:$('reviewer').value};
  if(decision==='accept') {
    body.document_type=$('doc-type').value; body.corrections={};
    document.querySelectorAll('[data-field]').forEach(input=>{if(input.value!==(selected.effective_fields[input.dataset.field]||''))body.corrections[input.dataset.field]=input.value;});
  }
  show(await api('/documents/'+selected.id+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
  await loadQueue(); message(decision==='accept'?'Verified data accepted. JSON export is available.':'Document rejected.');
}
function guarded(fn) { return async()=>{try{await fn();}catch(error){message(error.message,true);}}; }
$('connect').onclick=guarded(async()=>{await loadQueue();message('Queue refreshed.');});
$('filter').onchange=guarded(loadQueue);
$('doc-type').onchange=()=>{document.querySelectorAll('[data-field]').forEach(input=>draft[input.dataset.field]=input.value);renderFields();};
$('upload').onclick=guarded(async()=>{
  if(!$('file').files[0])throw new Error('Choose a sample document first.');
  const form=new FormData();form.append('file',$('file').files[0]);$('upload').disabled=true;message('Processing document…');
  try{const record=await api('/documents',{method:'POST',body:form});show(record);await loadQueue();message('Document processed. Inspect the extracted values and source text.');}finally{$('upload').disabled=false;}
});
$('accept').onclick=guarded(()=>review('accept')); $('reject').onclick=guarded(()=>review('reject'));
for(const action of ['export','audit'])$(action).onclick=guarded(async()=>{if(selected){$('output').textContent=JSON.stringify(await api('/documents/'+selected.id+'/'+action),null,2);$('output').hidden=false;}});
guarded(async()=>{const health=await(await fetch('/health')).json();$('mode').textContent=health.provider.replaceAll('_',' ').toUpperCase()+' MODE';await loadQueue();})();
