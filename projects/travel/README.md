# 校园旅游系统 · 室内路线演示

数据结构课程设计中负责前端开发。这里保留路线规划、检索与室内导航相关实现，方便在没有团队服务和地图密钥时进行演示。

## 本地运行

进入本目录，使用Node.js 24。

```sh
npm ci
npm run dev
npm test
npm run build
```

默认从1层主大门到4层学术报告厅。切换只走楼梯、只坐电梯、交换起点终点。选中途经点可查看所在楼层。支持WebGL 2时可旋转、缩放与切换三维视图，其他环境自动使用SVG平面图。演示模型用于说明寻路原理。

| 内容 | 来源与用途 |
| --- | --- |
| [室内建模](src/data/indoorModels.ts)、[类型](src/types/route-planner.ts)、[三维组件](src/components/route/IndoorNavigator3D.vue) | 课程前端，公开版使用通用楼名并调整渲染资源释放 |
| [路线请求](excerpts/src/services/routePlanner.ts)、[Pinia状态](excerpts/src/stores/routePlanner.ts)、[路线页](excerpts/src/components/route/RoutePlanner.vue)、[地图](excerpts/src/components/route/MapView.vue) | 原系统前端选段，省略外部依赖、团队后端与密钥。用于阅读，未接入演示页面 |
| [独立页面](src/Demo.vue)、[Dijkstra](src/routing.mjs)、[路径测试](tests/routing.test.mjs)、[检索测试](tests/search.test.mjs) | 作品整理时用AI辅助补充，支持离线算路和模拟异常 |

## 两处关键设计

**部分接口失效。** 校园坐标匹配可能直接返回目的地。常规检索中，后端目的地、高德地点、高德输入提示通过两层 `Promise.allSettled` 汇合。独立的后端POI请求函数当前返回空数组。去重使用来源、目的地编号、名称与经纬度，所以跨来源同名结果可能同时保留。测试通过Node模块钩子把两个网络适配器替换为内存样例，直接调用课程代码的 `searchPOI`，覆盖单路、双路、全部失败及空关键词等情况。

**如何检查路径。** 用同一份4层、34节点、42条双向边的图，按模拟通行时间做Dijkstra。对三种模式的全部有序起终点组合进行Floyd–Warshall交叉验证，共 `3 × 34 × 34 = 3,468` 组，包含起终点相同的情形。检查总耗时、连接关系和换层限制。删除全部跨层边后，跨层请求应返回不可达。
