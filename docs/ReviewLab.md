# ReviewLab · 从准确率到错分组

在[离线版](../demo.html)中选择LightGBM和RF + MLP。点击候选模型混淆矩阵中“悲伤”这一行与“中性”这一列相交的单元格，检查改变模型前后的差异。

- 7,178张测试图片中，6,853张成功提取关键点，覆盖率95.47%。其中1,147张的真实标签是悲伤。
- RF + MLP把263张悲伤图片预测为中性，约占本行22.93%。其中52张原来被LightGBM正确分类。
- 整体上，软投票纠正780张、新增错误641张，净增139张，准确率提高约2.03个百分点。按类别看，恐惧净增125张，中性减少20张。若希望改善中性类，单看总准确率无法完成判断。

## 计数与可复核性

导入脚本核对类别顺序、每条概率的取值与行和，并比较重建的混淆矩阵和原始CSV。输入数组必须来自同一顺序的测试缓存，混淆矩阵一致仍可能掩盖同一类别内的错位。后续实验可对本地样本清单做顺序校验。

七种方案有21个无序模型对。每对只保存真实类别、模型A预测、模型B预测的 `7 × 7 × 7` 个联合计数。交换模型时对调后两维，即可计算42种有方向的比较。[计算模块](../reviewlab/metrics.py)检查同一模型在各个配对中的边缘计数保持一致，同时验证纠正数减新增错误数等于正确样本净变化。页面记录针对错分组。

## 本地服务与工具

```sh
python app.py
python -m unittest discover -s tests
python build_demo.py
```

Python 3.11及以上，网页在 `http://127.0.0.1:8765/`。离线文件将笔记写入当前浏览器本地存储，服务版将笔记写入SQLite。服务版的写请求带版本号，陈旧版本返回HTTP 409。导出报告包括当前对比和已保存的候选模型笔记。

可选的MCP服务仅通过标准输入输出读取配对计数。它提供 `list_models`、`compare_models` 和 `top_errors`，与网页共用计算逻辑。工具进程不访问笔记库。可在独立虚拟环境下验证真实握手与异常参数。

```sh
python -m pip install -r requirements-mcp.txt
python tools/check_mcp.py
python mcp_server.py
```

## 追加PyTorch对照

先在[视觉项目](../projects/vision)生成特征和六个方案的结果，再在含PyTorch和NumPy的环境中从仓库根目录运行下列命令。`--failed 325` 对应本次测试集，使用新数据时改为对应的实际失败数。

```sh
python tools/train_mesh.py --train projects/vision/cache/train_mesh478_all_42.npz --test projects/vision/cache/test_mesh478_all_42.npz --out .local/torch
python tools/aggregate.py --labels projects/vision/cache/test_mesh478_all_42.npz --results projects/vision/six_classifier_suite/results --torch-result .local/torch/torch_mean.npy --failed 325 --out data/benchmark.json
python build_demo.py
```

在原始有效训练集内按类别留出4,105条验证样本，用其余23,272条拟合标准化参数。MLP层宽为1434、256、128、7，使用批归一化、Dropout和加权交叉熵。以验证集宏平均F1选取各次训练的检查点，最后平均三个种子的预测概率。[训练记录](../data/torch_report.json)保留验证与测试结果。对照的增强和训练配置与原课程模型不同，结果适合比较方案，不能单独归因于某个框架。
