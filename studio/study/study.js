'use strict'
const $=id=>document.getElementById(id)
const node=(tag,cls='',text='')=>{
  const e=document.createElement(tag)
  if(cls)e.className=cls
  if(text!=='')e.textContent=String(text)
  return e
}
const line=(parent,cls,...parts)=>{
  const box=node('div',cls)
  box.append(...parts)
  parent.append(box)
  return box
}
const methods={original:'原策略',no_gap:'去掉分差',single:'单阈值',dual:'双阈值'}
const kinds={routine:'常规问题',confusable:'易混淆',outside:'库外问题'}
const labels={correct:'正确草稿',wrong:'错误草稿',held:'转人工'}
const colors={correct:'c-good',wrong:'c-bad',held:'c-hold'}
const snapshot=$('snapshot')
const pct=x=>x==null?'—':(x*100).toFixed(2)+'%'
const f=x=>x.toFixed(3)
const judged=(r,k)=>r[k].length?'held':r.manual||r.top[0].id!==r.expected?'wrong':'correct'
let report, chosen='original', current='H09', generation=0
async function api(path,body){
  const options=body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{}
  const r=await fetch('/api/review-study'+path,options)
  if(!r.ok)throw new Error('评测数据暂不可用，请检查本地服务。')
  return r.json()
}
function graph(stats){
  const bar=node('span','bar')
  for(const [key,cls] of [['correct','good'],['wrong','bad'],['held','hold']]){
    const qty=stats[key]
    if(qty===0)continue
    const span=node('span',cls,qty)
    span.style.flexGrow=String(qty)
    span.title=labels[key]+' '+qty+'条'
    bar.append(span)
  }
  return bar
}
function displayMethods(){
  for(const [k,title] of Object.entries(methods)){
    const row=report.methods[k].total
    const b=node('button','method')
    b.type='button'
    b.setAttribute('aria-pressed',String(k===chosen))
    b.setAttribute('aria-label',title+'，正确'+row.correct+'，错误'+row.wrong+'，转人工'+row.held)
    b.dataset.method=k
    b.append(node('span','',title),graph(row),node('strong','',pct(row.precision)),
      node('span','mini',row.correct+'正确 · '+row.wrong+'错误 · '+row.held+'转人工'))
    b.onclick=()=>{chosen=k;compare();showRows()}
    $('methods').append(b)
  }
}
function check(parent,title,caption,value,pass){
  const left=node('span','',title)
  if(caption)left.append(node('small','',caption))
  line(parent,'check',left,node('strong',pass===null?'':pass?'c-good':'c-bad',value))
}
function compare(){
  document.querySelectorAll('.method').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.method===chosen)))
  const cfg=report.spec, base=cfg.original
  const config={
    original:'语义分 ≥ '+base.semantic+'、词频分 ≥ '+base.lexical+'、前两名分差 ≥ '+base.gap+'。',
    no_gap:'保留语义分 ≥ '+base.semantic+' 和词频分 ≥ '+base.lexical+'，取消分差要求。',
    single:'第一名的融合分 ≥ '+cfg.single.minimum+'。融合分由检索名次和分类先验计算。',
    dual:'第一名融合分 ≥ '+cfg.dual.minimum+'，前两名分差 ≥ '+cfg.dual.gap+'。'
  }
  const {total:s,goals:g}=report.methods[chosen]
  $('which').textContent=methods[chosen]
  $('formula').textContent=config[chosen]
  $('verdict').textContent=Object.values(g).every(Boolean)?'通过目标':'未达全部目标'
  const box=$('checks')
  box.replaceChildren()
  check(box,'草稿正确率','目标 ≥ 95%',pct(s.precision),g.precision)
  check(box,'库外转人工','目标 20 / 20',s.unknown_held+' / '+s.unknown,g.outside)
  check(box,'正确草稿数','目标 ≥ '+report.methods.original.total.correct+'条',s.correct+'条',g.quantity)
  $('risk').textContent='需专员核实的'+s.specialist+'条中拦下'+s.specialist_held+'条。共生成'+s.accepted+'条内部草稿，覆盖'+pct(s.coverage)+'的模拟工单。'
}
function selectedRows(){
  const kind=$('kind').value, state=$('state').value
  return report.rows.filter(r=>{
    if(kind!=='all'&&kind!==r.kind)return false
    if(state==='changed')return judged(r,'original')!==judged(r,'no_gap')
    if(state==='sameTotal')return judged(r,'original')!==judged(r,'dual')
    return state==='all'||state===judged(r,chosen)
  })
}
function showRows(move=false){
  const filtered=selectedRows()
  const list=$('cases')
  $('matches').textContent=methods[chosen]+' · '+filtered.length+' 条'
  if(!filtered.some(r=>r.id===current))current=filtered[0]?.id
  const top=move?0:list.scrollTop
  list.replaceChildren()
  for(const r of filtered){
    const b=node('button','item')
    const result=judged(r,chosen)
    b.setAttribute('aria-pressed',String(current===r.id))
    b.append(node('span',colors[result],r.id+'　'+kinds[r.kind]+'　/　'+labels[result]),node('em','',r.text))
    b.onclick=()=>{
      current=r.id
      for(const item of list.children)item.setAttribute('aria-pressed',String(item===b))
      showCase(r)
      if(innerWidth<=830)$('case').scrollIntoView({behavior:'smooth',block:'start'})
    }
    list.append(b)
  }
  list.scrollTop=top
  showCase(filtered.find(r=>r.id===current))
}
function showCase(r){
  const box=$('case')
  box.replaceChildren()
  if(!r){box.append(node('p','','当前分组没有符合条件的工单。请选择其他筛选条件。'));return}
  const key=r.expected
  const expected=key==='OUT'?'库外，转人工':key+' · '+report.titles[key]+(r.manual?'，需专员核实':'')
  const result=judged(r,chosen)
  box.append(node('span','badge',r.id+'　/　'+kinds[r.kind]+'　/　前两名分差 '+r.gap.toFixed(5)),
    node('h3','',r.text))
  const verdict=node('div','caseVerdict')
  verdict.append(node('strong',colors[result],methods[chosen]+' · '+labels[result]),node('br'),
    node('span','','预标注　'+expected))
  if(!r[chosen].length)verdict.append(node('br'),node('span','','草稿依据　'+r.top[0].id+' · '+r.top[0].title))
  box.append(verdict)
  const candidates=node('div','candidates')
  line(candidates,'candidate',...['候选知识','词频','语义','融合分'].map(x=>node('span','',x)))
  for(const card of r.top){
    const first=node('span')
    first.append(node('strong','',card.id),card.title)
    line(candidates,'candidate',first,node('span','',f(card.lexical)),node('span','',f(card.semantic)),
      node('b','',card.fusion.toFixed(5)))
  }
  box.append(candidates)
  for(const [k,title] of Object.entries(methods)){
    const flag=judged(r,k)
    line(box,'judge',node('b','',title),node('b',colors[flag],labels[flag]),
      node('span','',r[k].length?r[k].join('、'):'通过该策略的放行条件'))
  }
  const actions=line(box,'line wrap sampleActions')
  if(!snapshot){
    const send=node('a','','带到工单台')
    send.href='/?sample='+encodeURIComponent(r.id)+'#/desk'
    send.target='_blank'
    send.rel='noopener'
    actions.append(send)
  }
  const copy=node('button','','复制问题')
  copy.onclick=async()=>{
    try{await navigator.clipboard.writeText(r.text);copy.textContent='已复制'}
    catch{
      const range=document.createRange()
      range.selectNodeContents(box.querySelector('h3'))
      const selection=getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      copy.textContent='已选中，可手动复制'
    }
  }
  actions.append(copy)
}
function configure(score,gap){
  $('score').value=String(report.spec.scores.indexOf(score))
  $('gap').value=String(report.spec.gaps.indexOf(gap))
  updateTrial()
}
async function updateTrial(){
  const token=++generation
  const minimum=report.spec.scores[+$('score').value]
  const gap=report.spec.gaps[+$('gap').value]
  $('scoreVal').textContent=f(minimum)
  $('gapVal').textContent=f(gap)
  $('score').setAttribute('aria-valuetext',f(minimum))
  $('gap').setAttribute('aria-valuetext',f(gap))
  const preview=$('preview'),rows=$('valRows')
  try{
    const s=snapshot?report.grid.find(r=>r.minimum===minimum&&r.gap===gap):
      await api('/validate',{minimum,gap})
    if(token!==generation)return
    const table=document.createDocumentFragment()
    const counts={correct:0,wrong:0,held:0}
    for(const row of report.validation){
      const top=row.top[0],reasons=[...row.guards]
      if(top.fusion<minimum)reasons.push('首条分数低')
      if(row.gap<gap)reasons.push('分差小')
      const k=reasons.length?'held':row.manual||row.expected!==top.id?'wrong':'correct'
      counts[k]++
      const why=node('strong',colors[k],labels[k])
      why.append(node('small','',reasons.length?reasons.join('、'):'预标注 '+row.expected))
      line(table,'valrow',node('span','',row.text),node('span','',top.id),
        node('span','',top.fusion.toFixed(5)+' / '+row.gap.toFixed(5)),why)
    }
    if(Object.keys(counts).some(k=>s[k]!==counts[k]))throw new Error('校验结果不一致，请重新生成评测记录。')
    preview.replaceChildren()
    const group=line(preview,'scoreline')
    for(const key of Object.keys(counts)){
      const stat=node('div','valstat',labels[key])
      stat.append(node('b',colors[key],s[key]))
      group.append(stat)
    }
    check(preview,'验证得分','',s.utility+' 分',null)
    check(preview,'草稿正确率','',pct(s.precision),null)
    check(preview,'库外转人工','',s.unknown_held+' / '+s.unknown,null)
    rows.replaceChildren(table)
  }catch(err){
    if(token===generation){preview.textContent=err.message;rows.replaceChildren()}
  }
}
function tab(val){
  $('testTab').setAttribute('aria-pressed',String(!val))
  $('valTab').setAttribute('aria-pressed',String(val))
  $('fixed').hidden=val
  $('validation').hidden=!val
  if(val)updateTrial()
}
function filters(state){
  $('kind').value='all'
  $('state').value=state
  current=null
  showRows(true)
}
async function main(){
  report=snapshot?JSON.parse(snapshot.textContent):await api('')
  if(snapshot)$('back').hidden=true
  $('channel').textContent=snapshot?'离线参数表':'本机接口计算'
  $('score').max=String(report.spec.scores.length-1)
  $('gap').max=String(report.spec.gaps.length-1)
  $('score').value=String(report.spec.scores.indexOf(report.spec.dual.minimum))
  $('gap').value=String(report.spec.gaps.indexOf(report.spec.dual.gap))
  $('score').oninput=updateTrial
  $('gap').oninput=updateTrial
  $('standard').onclick=()=>configure(report.spec.dual.minimum,report.spec.dual.gap)
  $('single').onclick=()=>configure(report.spec.single.minimum,0)
  $('off').onclick=()=>configure(0,0)
  $('testTab').onclick=()=>tab(false)
  $('valTab').onclick=()=>tab(true)
  $('kind').onchange=$('state').onchange=()=>{current=null;showRows(true)}
  $('delta').onclick=()=>{
    chosen='original'
    compare()
    filters('changed')
    document.querySelector('.review').scrollIntoView({behavior:'smooth'})
  }
  $('reset').onclick=()=>filters('all')
  $('save').onclick=()=>{
    const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}))
    const link=node('a')
    link.href=url
    link.download='ticketdesk-review60.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(url),2000)
  }
  displayMethods()
  compare()
  showRows(true)
  $('loading').hidden=true
  $('ready').hidden=false
}
main().catch(e=>{$('loading').textContent=e.message})
