<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {ArrowRight, Clock3, Compass, Download, Footprints, History, Landmark, MapPin, Plus, RotateCcw, Route, Sparkles, Ticket, X, Ban, Check, ChevronRight} from '@lucide/vue'
import type {Config, Journey,Settings} from './types'
import {api,clock,download,plan,when} from './api'
import DistrictMap from './DistrictMap.vue'
const props=defineProps<{config:Config}>()
const defaults=():Settings=>({start:'09:30',minutes:270,budget:120,pace:'自动',indoor:false,required:[],excluded:[]})
const examples=[
  {name:'带娃看星星',text:'带孩子体验科学，步调轻松，必去星空剧场。'},
  {name:'雨天逛展',text:'下雨了，只去室内，想看画展，再亲手印一张明信片。'},
  {name:'免费慢游',text:'预算0元，喜欢散步、观鸟和看湖景。'}
]
const history=ref<Journey[]>([])
const current=ref<Journey>()
const input=ref(examples[0].text)
const form=ref(defaults())
const pending=ref(false), showHistory=ref(false), error=ref(''), progress=ref<string[]>([])
const focus=ref('space')
const panel=ref<HTMLElement>()
const selected=computed(()=>[...props.config.sites,props.config.gate].find(s=>s.id===focus.value)!)
const before=computed(()=>history.value.find(t=>t.id===current.value?.parent))
const changes=computed(()=>{
  const old=before.value?.plan,n=current.value?.plan
  if(!old?.ok || !n?.ok)return ''
  const diff=(a:number,unit:string)=>a===0?'不变':(a>0?'增加':'减少')+Math.abs(a)+unit
  return '与上一版相比，耗时'+diff(n.total-old.total,'分钟')+'，费用'+diff(n.price-old.price,'元')+'。'
})
function tagName(id:string){return props.config.sites.find(s=>s.id===id)?.name}
function selectTrip(j:Journey){
  current.value=j;input.value='';showHistory.value=false;progress.value=[];error.value=''
  form.value={...j.settings,required:[...j.settings.required],excluded:[...j.settings.excluded]}
  focus.value=j.plan.ok?j.plan.stops[0].id:j.settings.required[0]||'space'
}
function toggle(key:'required'|'excluded',id:string){
  const other=key==='required'?'excluded':'required'
  form.value[other]=form.value[other].filter(k=>k!==id)
  form.value[key]=form.value[key].includes(id)?form.value[key].filter(k=>k!==id):[...form.value[key],id]
}
function startOver(example=''){
  form.value=defaults();input.value=example;current.value=undefined;error.value='';progress.value=[]
  focus.value='space';showHistory.value=false
}
async function submit(){
  if(pending.value || (!current.value&&!input.value.trim()))return
  error.value='';pending.value=true;progress.value=[]
  try{
    const next=await plan(input.value.trim()||'按当前条件调整行程',form.value,current.value?.id??null,
                          line=>progress.value.push(line))
    history.value=[next,...history.value].slice(0,30)
    selectTrip(next)
    if(window.innerWidth<850)panel.value?.scrollIntoView({behavior:'smooth'})
  }catch(e){error.value=e instanceof Error?e.message:'本地规划失败，请重试。'}
  finally{pending.value=false}
}
onMounted(async()=>{
  try{history.value=await api<Journey[]>('journeys')}
  catch{error.value='历史行程读取失败。'}
})
</script>
<template>
<section class="pageHead">
 <div><span class="eyebrow">WAYPOINT　/　澄湾漫游</span><h1>安排一场城市慢游</h1>
 <p>从南门出发，逛完回到原点。点选地图上的地点，可设为必去或跳过。</p></div>
 <div class="row actions"><button :disabled="pending" class="soft" @click="showHistory=!showHistory"><History/>历史行程 <span class="count">{{history.length}}</span></button>
 <button :disabled="pending" class="soft" @click="startOver()"><Plus/>新行程</button></div>
</section>
<section class="card old" v-if="showHistory">
  <div class="row"><h3>最近的行程</h3><span class="grow"/><button class="icon" aria-label="关闭历史行程" @click="showHistory=false"><X/></button></div>
  <p v-if="!history.length">生成首条行程后，可在这里查看之前的版本。</p>
  <button v-for="j in history" class="historyItem" :key="j.id" @click="selectTrip(j)" :disabled="pending">
    <span>{{when(j.created)}}</span><b>{{j.query}}</b><span class="grow"/><small>{{j.plan.ok?j.plan.stops.length+'站 · ¥'+j.plan.price:'条件冲突'}}</small><ChevronRight/>
  </button>
</section>
<div class="travelGrid">
  <div class="rail">
    <form class="card request" @submit.prevent="submit">
      <h2><Compass/>{{current?'调整这条路线':'想怎么逛？'}}</h2>
      <fieldset :disabled="pending">
        <textarea aria-label="行程需求" v-model="input" :required="!current" maxlength="280" rows="3" :placeholder="current?'例如下雨了，预算改成80元，保留湖畔书屋':'描述你的兴趣、预算或必去的地点'" />
        <div class="pills" v-if="!current"><button type="button" v-for="e in examples" :key="e.name" @click="input=e.text" :class="{active:input===e.text}">{{e.name}}</button></div>
        <div v-else class="pills">
          <button type="button" @click="input='下雨了，只去室内'">改为雨天</button>
          <button type="button" @click="input='预算改成50元'">预算50元</button>
          <button type="button" @click="input='改为3小时'">缩至3小时</button>
        </div>
        <div class="fieldGrid">
          <label>出发时间<input type="time" required v-model="form.start" min="06:00" max="21:30"></label>
          <label>总时长（分钟）<input type="number" min="30" max="600" required v-model.number="form.minutes"></label>
          <label>预算（元 / 人）<input type="number" min="0" max="5000" required v-model.number="form.budget"></label>
          <label>游览节奏<select v-model="form.pace"><option v-for="p in ['自动','轻松','常规','紧凑']" :key="p">{{p}}</option></select></label>
        </div>
        <label class="inlineCheck"><input type="checkbox" v-model="form.indoor">只选室内景点<span class="grow"/><small>步行仍在室外</small></label>
        <div v-if="form.required.length||form.excluded.length" class="pills chosen">
          <button type="button" v-for="id in form.required" :key="id" @click="toggle('required',id)">必去 {{tagName(id)}} <X/></button>
          <button type="button" v-for="id in form.excluded" :key="id" @click="toggle('excluded',id)">跳过 {{tagName(id)}} <X/></button>
        </div>
        <button class="primary full" type="submit" :disabled="pending||(!current&&!input.trim())"><Sparkles/>{{pending?'规划中…':current?'生成新版本':'规划行程'}}<span class="grow"/><ArrowRight/></button>
        <p class="fine">文字中的明确时间与预算优先。{{current?'留空可按表单重新计算。':'示例片区与票价均为模拟数据。'}}</p>
      </fieldset>
      <div v-if="error" class="error" role="alert">{{error}}</div>
      <div aria-live="polite" class="trace" v-if="pending"><div v-for="line in progress" :key="line"><Check/>{{line}}</div></div>
    </form>
    <div class="card method">
      <h3>本次如何规划</h3>
      <ol>
        <li><b>理解需求</b><span>{{current?.engine||(config.llm?'Qwen3 · 本地模型':'规则解析')}}</span></li>
        <li><b>匹配地点</b><span>{{current?.retrieval||(config.dense?'BGE语义检索':'标签检索')}}</span></li>
        <li><b>求解路线</b><span>{{current?current.plan.states+'个状态':'时间窗动态规划'}}</span></li>
      </ol>
      <details v-if="current">
        <summary>查看决策依据</summary>
        <p v-if="current.intent.llm">模型偏好为{{current.intent.llm.theme}}、{{current.intent.llm.pace}}。结合明确要求后采用{{current.intent.theme}}、{{current.settings.pace}}。</p>
        <p v-if="current.intent.changes.length">{{current.intent.changes.join('，')}}</p>
        <p>每个地点的分值由主题匹配、语义排序及点名加权得到。总分相同时优先早返回、少花钱。</p>
        <table class="metricTable"><thead><tr><th>地点</th><th>相似度</th><th>分值</th></tr></thead>
        <tbody><tr v-for="c in current.candidates" :key="c.id"><td>{{c.name}}</td><td>{{c.similarity?.toFixed(2)??'—'}}</td><td>{{c.weight}}</td></tr></tbody></table>
      </details>
    </div>
  </div>
  <div class="rail" ref="panel">
    <div v-if="current" class="card itinerary">
      <div class="row">
        <h2><Route/>{{current.plan.ok?current.intent.theme+' · '+current.plan.stops.length+'站路线':'需要调整行程'}}</h2>
        <span class="grow"/>
        <button class="ghost" v-if="current.plan.ok" @click="download('waypoint',current)"><Download/>导出</button>
      </div>
      <p class="fine">{{current.query}}</p>
      <template v-if="current.plan.ok">
        <div class="tripStats">
          <span><Clock3/>{{current.settings.start}} – {{current.plan.end}}</span>
          <span><Footprints/>{{(current.plan.meters/1000).toFixed(1)}} km</span>
          <span><Ticket/>¥{{current.plan.price}} / {{current.settings.budget}}</span>
        </div>
        <div class="tripStrip"><button v-for="(s,i) in current.plan.stops" :key="s.id" :class="{picked:focus===s.id}" @click="focus=s.id">
          <span>{{i+1}}</span><b>{{s.name}}</b><small>{{s.entry}}–{{s.leave}}</small>
        </button></div>
        <p v-if="changes" class="fine">{{changes}}</p>
        <details><summary>展开步行和停留时间</summary>
          <p>步行{{current.plan.walk}}分钟，等待{{current.plan.wait}}分钟，共用{{current.plan.total}}分钟。</p>
          <div class="stepLine" v-for="s in current.plan.stops" :key="s.id"><b>{{s.arrival}}　{{s.name}}</b><span>步行{{s.walk}}分钟 · 等待{{s.wait}}分钟 · 游览{{s.minutes}}分钟</span></div>
          <div class="stepLine"><b>{{current.plan.end}}　返回南门</b><span>步行{{current.plan.return_walk}}分钟</span></div>
        </details>
      </template>
      <div class="warning" v-else>{{current.plan.reason}}</div>
      <button class="ghost" v-if="before" @click="selectTrip(before)" :disabled="pending"><RotateCcw/>回到上一版</button>
    </div>
    <div class="card mapCard">
      <div class="row mapTitle"><h2><MapPin/>澄湾片区</h2><span class="grow"/><small>模拟地图 · 10个地点</small></div>
      <DistrictMap :sites="config.sites" :gate="config.gate" :trip="current" :focus="focus" :settings="form" @focus="id=>focus=id"/>
      <div class="spot">
        <div><h3><Landmark/>{{selected.name}} <small v-if="selected.id!=='gate'">{{selected.indoor?'室内':'室外'}} · {{selected.price?'¥'+selected.price:'免费'}}</small></h3>
        <p>{{selected.detail}}</p><small v-if="selected.id!=='gate'">{{clock(selected.opens)}} – {{clock(selected.closes)}}　常规游览{{selected.visit}}分钟</small></div>
        <div v-if="selected.id!=='gate'" class="row actions">
          <button class="soft" :class="{chosenBtn:form.required.includes(focus)}" :disabled="pending" @click="toggle('required',focus)"><MapPin/>{{form.required.includes(focus)?'取消必去':'设为必去'}}</button>
          <button class="soft" :disabled="pending" @click="toggle('excluded',focus)"><Ban/>{{form.excluded.includes(focus)?'恢复':'跳过'}}</button>
        </div>
      </div>
    </div>
  </div>
</div>
</template>
