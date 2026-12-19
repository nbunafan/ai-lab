# AI Lab · 单文件演示

[下载压缩包](https://github.com/nbunafan/ai-lab/releases/download/showcase-v1.0.0/AI-Lab-Showcase.zip)，解压后打开 `AI-Lab.html`。页面可在本地使用。顶栏的“项目说明”列出每项工作的分工、演示步骤和数据范围。

| 页面 | 动手试一次 | 可核对的结果 |
| --- | --- | --- |
| 行程助手 | 选择“追加必去点”，从30元调到106元 | 两处必去点相差76元的预算缺口消失，显示逐段时刻和返程 |
| 工单复核 | 把处理结果切换到“原策略与双阈值不同” | H19的发票下载和O08的保修问题得到不同处理 |
| 视觉评测 | 比较LightGBM和RF + MLP，选中悲伤行与中性列 | 263张错分样本里有52张原来判对 |
| 室内导航 | 从1层主大门到4层学术报告厅，把“不限”改成“只走楼梯” | 模拟通行时间从58秒变为88秒 |

## 构建

在仓库根目录执行以下命令。使用Python 3.12标准库和Node.js 24。前两条搭建室内导航，后两条重建复核实验和整合页面。

```sh
npm --prefix projects/travel ci
npm --prefix projects/travel run build
python tools/build_review_page.py
python tools/build_showcase.py
```

产物位于 `dist/AI-Lab.html` 和 `dist/AI-Lab-Showcase.zip`。压缩包仅含单页。Vue与Three.js的许可随室内导航模块嵌入。

## 离线数据

- [三次行程请求](scenarios.json)保存虚构片区的查询、约束、模型和规则给出的分数，以及默认预算下的完整求解结果。构建时调用[原求解器](../studio/waypoint/solver.py)，每次只改变门票预算，从0元到180元逐元复算。三组共543种情况。每个默认预算的输出均须与记录一致。切换预算时直接读取该档结果。
- [TicketDesk](../ticketdesk.html)比较四套策略，验证参数与60条固定问题分开。[ReviewLab](../demo.html)按类别汇总模型差异，笔记存在当前浏览器。[室内导航](../projects/travel)包含交互路线与三维模型，支持平面图。
- 浏览器演示保留固定输入的结果。自由输入、Qwen3与BGE推理、版本持久化和多请求冲突处理使用[本机应用](../studio/README.md)。
