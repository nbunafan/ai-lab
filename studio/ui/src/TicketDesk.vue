<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {ArrowUpRight, Check, ChevronRight, Download, FileText, Inbox, Library, MessageSquareText, Plus, RefreshCw, Search, Send, ShieldCheck, X} from '@lucide/vue'
import type {Config, Ticket} from './types'
import {api,RequestError,percent,when,download} from './api'
const props=defineProps<{config:Config}>()
const examples=[
  {name:'配送地址',text:'我刚下单，收货地址填错了，没发货之前怎么修改？'},
  {name:'重复付款',text:'同一笔订单被扣了两次钱，能帮我核查吗？'},
  {name:'多个问题',text:'能开发票吗，还有怎么取消未发货订单？'},
  {name:'超出知识库',text:'积分兑换规则在哪看？'}
]
const queue=ref<Ticket[]>([]),activeId=ref(''),message=ref(examples[0].text)
const waiting=ref(false),problem=ref(''),tip=ref('')
const filter=ref('all'), search=ref('')
const source=ref(''), team=ref(''), note=ref(''),kbSearch=ref('')
const show=ref<HTMLDialogElement>(),entry=ref<HTMLTextAreaElement>()
const active=computed(()=>queue.value.find(t=>t.id===activeId.value))
const card=computed(()=>props.config.cards.find(c=>c.id===source.value))
const count=computed(()=>queue.value.filter(t=>t.state==='pending').length)
const shown=computed(()=>queue.value.filter(t=>(filter.value==='all'||filter.value===t.state)&&t.text.includes(search.value.trim())))
const library=computed(()=>props.config.cards.filter(c=>(c.id+c.title+c.answer+c.team).toLowerCase().includes(kbSearch.value.toLowerCase().trim())))
const states={pending:'待复核',confirmed:'已确认',escalated:'已转人工'}
const choose=(id:string)=>{
  source.value=id
  team.value=props.config.cards.find(c=>c.id===id)?.group||active.value?.group||''
}
function pick(t:Ticket){
  activeId.value=t.id;problem.value='';tip.value=''
  team.value=t.decision?.group||t.group
  source.value=t.decision?t.decision.source||'':t.suggestion?.source||''
  note.value=t.decision?.note||''
}
async function refresh(){
  try{
    const rows=await api<Ticket[]>('tickets')
    queue.value=rows
    if(rows.length)pick(rows.find(t=>t.id===activeId.value)||rows[0])
  }catch{problem.value='本地队列暂时不可用。'}
}
onMounted(async()=>{
  await refresh()
  const id=new URLSearchParams(location.search).get('sample')
  if(!id || !/^[RHO][0-9]{2}$/.test(id))return
  try{
    const example=await api<{text:string}>('review-study/question/'+id)
    if(message.value===examples[0].text){
      message.value=example.text
      tip.value='已填入实验样例 '+id+'，可修改后分析。'
    }
  }catch{problem.value='未找到该实验样例。'}
})
async function add(){
  if(waiting.value||message.value.trim().length<2)return
  waiting.value=true;problem.value=''
  try{
    const row=await api<Ticket>('tickets',{text:message.value.trim()})
    queue.value=[row,...queue.value].slice(0,150)
    pick(row);message.value='';filter.value='all';search.value=''
  }catch(e){problem.value=e instanceof Error?e.message:'工单提交失败。'}
  finally{waiting.value=false}
}
async function save(action:'confirmed'|'escalated'){
  if(!active.value||waiting.value)return
  const ticket=active.value
  const draft=note.value
  waiting.value=true;problem.value='';tip.value=''
  try{
    const row=await api<Ticket>('tickets/'+ticket.id+'/review',{
      version:ticket.version,action,group:team.value,source:source.value||null,note:note.value
    })
    queue.value=queue.value.map(t=>t.id===row.id?row:t)
    pick(row)
    tip.value='已记录第'+row.version+'版复核结果，'+states[row.state]+'。'
  }catch(e){
    if(e instanceof RequestError&&e.status===409){
      await refresh()
      problem.value='其他窗口已修改此工单，现已读入新版本。'+(draft?'你刚才的备注为「'+draft+'」。':'')
    }else problem.value=e instanceof Error?e.message:'保存失败。'
  }finally{waiting.value=false}
}
async function exportLabels(){
  try{
    const rows=await api<unknown[]>('feedback')
    if(!rows.length){problem.value='完成一次复核后才能导出记录。';return}
    download('ticketdesk-feedback',rows)
  }catch{problem.value='导出失败，请检查连接。'}
}
function next(){
  const t=queue.value.find(t=>t.state==='pending'&&t.id!==activeId.value)
  if(t)pick(t)
  else entry.value?.focus()
}
function setLibrary(id:string){choose(id);show.value?.close()}
</script>
<template>
<section class="pageHead">
  <div><span class="eyebrow">TICKETDESK　/　云岸商店</span><h1>工单复核工作台</h1>
  <p>按业务团队分流，核对来源，再记录人工判断。<a class="studyLink" href="/study/" target="_blank" rel="noopener">复核策略实验 <ArrowUpRight/></a></p></div>
  <div class="row actions"><button class="soft" @click="show?.showModal()"><Library/>知识库 <span class="count">{{config.cards.length}}</span></button>
    <button class="soft" @click="exportLabels"><Download/>导出复核</button></div>
</section>
<div class="deskGrid">
 <aside class="rail">
   <form @submit.prevent="add" class="card request">
     <h2><Plus/>录入工单</h2>
     <textarea aria-label="工单正文" ref="entry" v-model="message" rows="3" placeholder="输入一段模拟用户咨询…" maxlength="600" minlength="2" required/>
     <div class="pills">
       <button type="button" v-for="ex in examples" :key="ex.name" :class="{active:message===ex.text}" @click="message=ex.text">{{ex.name}}</button>
     </div>
     <button class="primary full" :disabled="waiting||message.trim().length<2"><Send/>{{waiting?'处理中…':'分析并加入队列'}}</button>
   </form>
   <div class="card list">
     <div class="row"><h2><Inbox/>收件箱</h2><span class="count">{{count}} 待复核</span><span class="grow"/><button class="icon" aria-label="刷新队列" :disabled="waiting" @click="refresh"><RefreshCw/></button></div>
     <div class="filters row"><div class="search"><Search/><input v-model="search" aria-label="搜索工单" placeholder="查找工单"></div>
       <select v-model="filter" aria-label="按状态筛选"><option value="all">全部</option><option v-for="(v,k) in states" :key="k" :value="k">{{v}}</option></select>
     </div>
     <div class="inbox">
        <button v-for="t in shown" :key="t.id" :disabled="waiting" :class="{current:t.id===activeId}" @click="pick(t)">
          <strong>{{t.text}}</strong>
          <span><small>{{config.teams[t.decision?.group||t.group]}}</small><i class="grow"/><small :class="'state '+t.state">{{states[t.state]}}</small></span>
        </button>
        <p v-if="!shown.length" class="emptySmall">{{queue.length?'没有匹配的工单。':'尚未录入工单。'}}</p>
     </div>
   </div>
 </aside>
 <section class="rail">
  <div class="error" v-if="problem" role="alert">{{problem}}</div>
  <div class="card empty" v-if="!active">
    <div class="emptyIcon"><MessageSquareText/></div>
    <h2>从一条咨询开始</h2>
    <p>使用左侧示例或自己输入一条咨询。系统将检索18条知识，展示首选团队、候选依据和需要人工判断的地方。</p>
    <div class="flow"><span>意图分类</span><ChevronRight/><span>{{config.dense?'语义与关键词检索':'关键词检索'}}</span><ChevronRight/><span>人工复核</span></div>
    <button class="soft" :disabled="waiting" @click="message=examples[0].text;add()">试一条配送咨询 <ArrowUpRight/></button>
  </div>
  <template v-else>
    <article class="card case">
      <div class="row"><span class="eyebrow">#{{active.id.slice(0,7).toUpperCase()}}</span><small>{{when(active.created)}}</small><span class="grow"></span><span :class="'state '+active.state">{{states[active.state]}}</span></div>
      <h2>{{active.text}}</h2>
      <div class="detailsRow">
        <div><small>建议团队</small><b>{{active.team}}</b></div>
        <div><small>分类器分数</small><b>{{percent(active.classifier)}}</b></div>
        <div><small>检索方式</small><b>{{active.method}}</b></div>
      </div>
      <div v-if="active.suggestion" class="answer">
         <div class="row"><b><ShieldCheck/>引用草稿</b><button class="sourceId" @click="choose(active.suggestion.source)">{{active.suggestion.source}}</button></div>
         <p>{{active.suggestion.text}}</p>
      </div>
      <div v-else class="warning"><b>暂不提供自动草稿</b><p>{{active.reasons.join('、')}}。请核实知识条目或转交人工处理。</p></div>
      <div class="row sourceHeader"><h3>候选知识</h3><small>点击选择复核依据</small></div>
      <button class="sourceRow" v-for="row in active.top" :key="row.id" :disabled="waiting" :class="{picked:source===row.id}" @click="choose(row.id)">
        <span class="sourceId">{{row.id}}</span><b>{{row.title}}</b>
        <span class="grow"/><span>词频 {{row.lexical.toFixed(2)}}</span><span v-if="row.semantic!==null">语义 {{row.semantic.toFixed(2)}}</span><Check v-if="source===row.id"/><ChevronRight v-else/>
      </button>
      <details>
        <summary>查看检索和转人工规则</summary>
        <p>分类分数来自逻辑回归。融合排序综合两类相似度的名次及分类结果。首条与次条融合分差为{{active.gap.toFixed(3)}}。分数只用于排序与分流。</p>
        <p>本机阈值为词频{{config.thresholds.lexical}}<template v-if="config.dense">、语义{{config.thresholds.semantic}}</template>、分差{{config.thresholds.gap}}。多项诉求、团队不一致、需核实事项同样转人工。</p>
      </details>
    </article>
    <article class="card review">
      <div class="row"><h2><FileText/>人工复核</h2><span class="grow"/><small>版本 {{active.version}}</small></div>
      <fieldset :disabled="waiting"><div class="fieldGrid">
        <label>负责团队<select v-model="team" @change="source=''"><option v-for="(v,k) in config.teams" :key="k" :value="k">{{v}}</option></select></label>
        <label>知识条目<select v-model="source"><option value="">尚无适用条目</option><option v-for="c in config.cards.filter(c=>c.group===team)" :key="c.id" :value="c.id">{{c.title}}</option></select></label>
      </div>
      <p v-if="card" class="reviewQuote"><strong>{{card.id}} · {{card.title}}</strong>　{{card.answer}}</p>
      <p v-if="card?.manual||active.sensitive" class="fine">此条需专员核实，请使用转人工。</p>
      <textarea rows="2" v-model="note" maxlength="360" aria-label="复核备注" placeholder="记录纠错原因或待核实事项（选填）"/>
      <div class="row actions">
        <button class="primary" :disabled="!card||card.manual||active.sensitive" @click="save('confirmed')"><Check/>确认依据</button>
        <button class="soft" @click="save('escalated')">转人工</button><span class="grow"/><button class="ghost" @click="next">下一条<ChevronRight/></button>
      </div></fieldset>
      <p class="success" v-if="tip" role="status">{{tip}}</p>
      <p class="fine">仅保存内部判断。导出记录只含复核标签、时间与版本。</p>
    </article>
  </template>
 </section>
</div>
<dialog class="dialog" ref="show">
 <div class="row"><h2>知识库 · {{config.version}}</h2><span class="grow"/><button class="icon" aria-label="关闭知识库" @click="show?.close()"><X/></button></div>
 <div class="search"><Search/><input v-model="kbSearch" aria-label="搜索知识库" placeholder="按编号、问题或团队查找"></div>
 <p v-if="!library.length">没有找到匹配条目。</p>
 <div class="kb" v-for="k in library" :key="k.id">
    <strong>{{k.id}} · {{k.title}}</strong><small>{{k.team}}{{k.manual?' · 需专员核实':''}}</small><p>{{k.answer}}</p>
    <button v-if="active" class="ghost" @click="setLibrary(k.id)">选择这条依据 <ChevronRight/></button>
 </div>
</dialog>
</template>
