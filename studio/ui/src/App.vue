<script setup lang="ts">
import {ref, onMounted, onBeforeUnmount, watch} from 'vue'
import {Route, Inbox, ChartNoAxesColumn, X, TriangleAlert} from '@lucide/vue'
import {api,percent} from './api'
import type {Config,Metrics} from './types'
import Waypoint from './Waypoint.vue'
import TicketDesk from './TicketDesk.vue'
import mark from './mark.svg'

const app=ref(location.hash==='#/desk'?'desk':'travel')
const config=ref<Config>()
const report=ref<Metrics>()
const modal=ref<HTMLDialogElement>()
const failure=ref('')
function route(){app.value=location.hash==='#/desk'?'desk':'travel'}
watch(app, v=>document.title=v==='desk'?'TicketDesk · 工单复核':'WayPoint · 行程助手',{immediate:true})
onMounted(async()=>{
  window.addEventListener('hashchange',route)
  try{config.value=await api<Config>('config');report.value=await api<Metrics>('benchmark')}
  catch(e){failure.value='本地服务未就绪，请先启动工作台再刷新页面。'}
})
onBeforeUnmount(()=>window.removeEventListener('hashchange',route))
</script>

<template>
<div class="studio" :class="'theme-'+app">
  <header class="nav"><div class="frame navrow">
    <strong class="brand"><img :src="mark" alt="" width="33" height="33"> AI Studio</strong>
    <nav>
      <a href="#/travel" :class="{active:app==='travel'}"><Route/>行程助手</a>
      <a href="#/desk" :class="{active:app==='desk'}"><Inbox/>工单复核</a>
    </nav>
    <span class="grow"></span>
    <span class="online" v-if="config"><i/>本地运行</span>
    <button class="ghost" @click="modal?.showModal()"><ChartNoAxesColumn/>查看评测</button>
  </div></header>
  <div class="frame" v-if="failure"><div class="error"><TriangleAlert/>{{failure}}</div></div>
  <main class="frame" v-if="config">
    <KeepAlive><Waypoint v-if="app==='travel'" :config="config"/><TicketDesk v-else :config="config"/></KeepAlive>
    <footer><span>本地演示 · 数据保存在本机 SQLite</span><span>使用模拟场景，请勿输入真实个人资料</span></footer>
  </main>
  <p v-else-if="!failure" class="frame">正在加载本地模型和示例数据…</p>
  <dialog ref="modal" class="dialog">
    <div class="row"><h2>离线评测记录</h2><span class="grow"/><button aria-label="关闭评测" class="icon" @click="modal?.close()"><X/></button></div>
    <template v-if="report?.hybrid">
      <h3>行程助手 · 主题识别</h3>
      <p>在{{report.travel.n}}句预先标注的中文请求上，规则命中{{report.travel.rules}}句，Qwen3单独命中{{report.travel.qwen}}句，组合方法命中{{report.travel.joint}}句。这里只测试主题选择，路线可行性另做算法校验。</p>
      <h3>工单复核 · 检索和分流</h3>
      <p>{{report.train}}条训练、{{report.validation}}条调参、{{report.test}}条独立测试。均为自建模拟工单。{{report.hybrid.known}}条可在知识库找到答案，{{report.hybrid.unknown}}条超出范围。</p>
      <table class="metricTable">
        <thead><tr><th>指标</th><th>词频方案</th><th>混合方案</th></tr></thead>
        <tbody>
          <tr><td>首条命中</td><td>{{report.lexical.top1}} / {{report.lexical.known}}</td><td>{{report.hybrid.top1}} / {{report.hybrid.known}}</td></tr>
          <tr><td>前三条命中</td><td>{{report.lexical.top3}} / {{report.lexical.known}}</td><td>{{report.hybrid.top3}} / {{report.hybrid.known}}</td></tr>
          <tr><td>给出草稿</td><td>{{report.lexical.drafts}} / {{report.test}}</td><td>{{report.hybrid.drafts}} / {{report.test}}</td></tr>
          <tr><td>草稿引文正确</td><td>{{report.lexical.drafts_correct}} / {{report.lexical.drafts}}</td><td>{{report.hybrid.drafts_correct}} / {{report.hybrid.drafts}}</td></tr>
          <tr><td>范围外转人工</td><td>{{report.lexical.unknown_held}} / {{report.lexical.unknown}}</td><td>{{report.hybrid.unknown_held}} / {{report.hybrid.unknown}}</td></tr>
        </tbody>
      </table>
      <p>团队分类宏平均F1为{{percent(report.hybrid.team_macro_f1)}}。两套方案各用验证集确定草稿展示阈值。混合方案给出更多正确草稿，首条检索命中少1条。小样本的结果只用于比较这两套配置。</p>
      <p>另一组60条模拟问题包含更易混淆的表述和相邻业务。原策略给出29条草稿，其中7条需要纠正。</p>
      <a class="studyLink" href="/study/" target="_blank" rel="noopener">查看四种策略，逐条复盘错误 →</a>
    </template>
    <p v-else>尚未生成评测记录。</p>
  </dialog>
</div>
</template>
