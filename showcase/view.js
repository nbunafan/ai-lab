'use strict'
const $=id=>document.getElementById(id)
const {cases,sites}=JSON.parse($('casefile').textContent)
const pages=JSON.parse($('pages').textContent)
const frames=new Map(), pins=new Map()
const explain={
 trip:['WayPoint · 行程助手','我负责数据结构课程设计的旅游系统前端。这个延伸原型由AI编写并测试，使用Vue 3、TypeScript、FastAPI、SQLite、Qwen3与BGE。','切到“追加必去点”，两个必去点共106元。把预算调到106元，观察系统从提示冲突切换到可行行程。','本页内嵌三次本机推理的场景和Python求解器计算的543组预算结果。完整应用提供中文自由输入、版本对比和SSE进度。','/tree/main/studio'],
 desk:['TicketDesk · 工单复核','由AI编写和测试的全栈原型。用模拟商店的18条政策完成分流、政策检索和人工复核。','点“看这4条”，检查去掉分差限制后多出的3条错误草稿和1条正确草稿。再筛选“原策略与双阈值不同”，对比H19与O08。','本页内置60条固定对照和27条验证样例。四种策略均未同时达到预设目标。完整应用可录入咨询、复核和查看版本冲突。','/blob/main/docs/TicketDesk.md'],
 vision:['ReviewLab · 视觉评测','我负责NUS视觉计算课程的模型训练与YOLO姿态识别。AI根据汇总计数编写并测试了这套评测工具。','比较LightGBM与RF + MLP，点击“悲伤”行、“中性”列。263张图发生这类错分，其中52张原来判对。','FER-2013测试集共7,178张，其中6,853张检出关键点。页面内嵌类别汇总计数，笔记保存在当前浏览器。','/blob/main/docs/ReviewLab.md'],
 campus:['旅游系统 · 室内导航','我负责旅游系统前端，课程设计成绩95分。课程项目使用Vue、Pinia和Three.js。AI将原有模块整理为独立演示并补充测试。','从1层主大门前往4层学术报告厅，切换电梯与楼梯，观察跨层路线、耗时和步骤。点途经站切换楼层。','4层模型共有34个节点和42条双向边。三种通行模式遍历3,468组有序起终点，用Floyd–Warshall核对Dijkstra的结果。','/tree/main/projects/travel']
}
let mode=1,focused='space',active='trip'
const money=n=>n===0?'免费':n+'元'
const clock=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(t%60).padStart(2,'0')
function sourceInfo(){
  const [title,role,how,support,path]=explain[active]
  $('aboutTitle').textContent=title
  $('context').innerHTML='<h3>项目分工</h3><p>'+role+'</p><h3>现场演示</h3><p>'+how+'</p><h3>数据与范围</h3><p>'+support+'</p><a rel="noopener" target="_blank" href="https://github.com/nbunafan/ai-lab'+path+'">查看项目资料 ↗</a>'
  $('notes').showModal()
}
$('about').onclick=sourceInfo
$('close').onclick=()=>$('notes').close()
const labels=Array.from(document.querySelectorAll('nav button'))
function choose(key) {
  if(!Object.hasOwn(explain,key))key='trip'
  active=key
  labels.forEach(el=>el.setAttribute('aria-current',String(el.dataset.page===key)))
  document.title='AI Lab · '+explain[key][0]
  $('trip').hidden=key!=='trip'
  document.body.classList.toggle('onTrip',key==='trip')
  for(const [k,f] of frames)f.hidden=k!==key
  if(key!=='trip'&&!frames.has(key)){
    const f=document.createElement('iframe')
    f.title=explain[key][0]
    f.srcdoc=pages[key]
    document.querySelector('main').appendChild(f)
    frames.set(key,f)
  }
}
labels.forEach(el=>el.onclick=()=>{
  if(location.hash==='#'+el.dataset.page)choose(el.dataset.page)
  else location.hash=el.dataset.page
})
window.addEventListener('hashchange',()=>choose(location.hash.slice(1)))
function showPlace(key){
  focused=key
  pins.forEach((v,k)=>v.setAttribute('aria-pressed',String(k===key)))
  const s=sites[key], c=cases[mode], req=c.required.includes(key),gate=key==='gate'
  const status=gate?'出发与返程':req?'必去点':s.indoor?'室内景点':'室外景点'
  const extra=gate?'09:30出发 · 14:00前返回':clock(s.opens)+'–'+clock(s.closes)+'　'+money(s.price)
  $('mapinfo').innerHTML='<div class="line"><div class="toolbar"><b>'+s.name+'</b><span class="chip '+(req?'warm':'')+'">'+status+'</span></div><span class="small">'+extra+'</span></div><p class="small">'+(gate?'步行、停留和等候时间均计入行程。':s.detail)+'</p>'
}
for(const s of Object.values(sites)){
  const p=document.createElement('button')
  p.className='pin';p.style.left=(s.x+3)/184*100+'%';p.style.top=(s.y+2)/116*100+'%'
  p.setAttribute('aria-label','查看'+s.name)
  p.innerHTML='<span></span><b>'+s.name+'</b>'
  p.onclick=()=>showPlace(s.id)
  $('city').append(p)
  pins.set(s.id,p)
}
function stat(k,n,unit='元'){
  return '<div><small>'+k+'</small><b>'+n+'<em>'+unit+'</em></b></div>'
}
function draw(){
  const c=cases[mode], b=Number($('budget').value)
  const r=c.routes[c.indexes[b]], ids=r.ok?r.stops.map(s=>s.id):[]
  $('amount').textContent=b+'元'
  $('budget').setAttribute('aria-valuetext',b+'元')
  const pts=r.ok?['gate',...ids,'gate'].map(k=>sites[k].x+','+sites[k].y).join(' '):''
  $('base').setAttribute('points',pts)
  $('trace').setAttribute('points',pts)
  pins.forEach((pin,key)=>{
    const gate=key==='gate',pos=ids.indexOf(key), must=c.required.includes(key)
    pin.className='pin'+(pos>=0?' hit':'')+(must?' must':'')+(gate?' gate':'')
    pin.firstElementChild.textContent=gate?'始':pos>=0?String(pos+1):must?'★':''
  })
  showPlace(focused)
  if(!r.ok){
    $('summary').innerHTML='<div class="stats warn">'+stat('必去点合计',c.floor)+stat('当前预算',b)+stat('还差',c.floor-b)+'</div>'
    $('timeline').innerHTML='<h3 class="note">预算不足，无法同时满足条件</h3><p class="small">'+c.required.map(id=>sites[id].name+sites[id].price+'元').join('，')+'。当前'+(c.required.length>1?'两个地点都':'该地点')+'设为必去。提高预算即可查看可行路线。</p><button id="fix" class="adjust">调到'+c.floor+'元，查看行程</button>'
    $('fix').onclick=()=>{$('budget').value=String(c.floor);draw();$('budget').focus()}
    return
  }
  $('summary').innerHTML='<div class="stats">'+stat('实际花费',r.price)+stat('总时长',r.total,'分钟')+stat('回到南门',r.end,'')+'</div>'
  const items=r.stops.map((s,i)=>'<div class="step"><i class="'+(c.required.includes(s.id)?'must':'')+'">'+(i+1)+'</i><div><strong>'+s.name+'</strong><span class="small">步行'+s.walk+'分钟'+(s.wait?' · 等候'+s.wait+'分钟':'')+' · 停留'+s.minutes+'分钟</span></div><div class="right">'+s.entry+'–'+s.leave+'</div></div>').join('')
  const next=c.thresholds.find(v=>v>b)
  const extra=next?'下一次路线变化出现在预算'+next+'元时。':'在当前时间窗内，继续加预算也不会改变入选路线。'
  $('timeline').innerHTML=items+'<div class="caption">最后步行'+r.return_walk+'分钟回到南门。'+extra+'</div>'
}
function scene(i){
  mode=i
  const c=cases[i]
  focused=i===2?'pottery':'space'
  document.querySelectorAll('[data-s]').forEach(e=>e.setAttribute('aria-pressed',String(Number(e.dataset.s)===i)))
  $('query').innerHTML='<b>原请求 0'+(i+1)+'</b>'+c.query
  $('budget').value=String(c.budget)
  draw()
}
$('reset').onclick=()=>scene(mode)
$('budget').oninput=draw
document.querySelectorAll('[data-s]').forEach(e=>e.onclick=()=>scene(Number(e.dataset.s)))
scene(1)
choose(location.hash.slice(1))
