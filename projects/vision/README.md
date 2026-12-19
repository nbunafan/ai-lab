# 视觉计算课程 · 检测与表情分类

## 第一阶段　检测器比较

[detection](detection)在相同摄像头帧上比较Haar、MediaPipe和Dlib HOG，后续共用OpenCV LBF估计68个关键点。记录检测率、关键点成功率与耗时。使用摄像头前先取得被拍摄者同意。此阶段的外部模型文件需要单独准备。

- 将OpenCV的 `haarcascade_frontalface_default.xml` 与兼容的 `lbfmodel.yaml` 放入 `detection`。
- 在下方环境基础上为Dlib分支安装兼容的 `dlib`，进入 `detection` 执行 `python face_detector_comparison.py`。
- 按1、2、3分别切换无遮挡、口罩、单眼遮挡，按S写出CSV，按Q退出。

## 第二阶段　478点分类与实时反馈

| 代码 | 工作内容 |
| --- | --- |
| [提取与归一化](high_density_face_mesh.py) | 以鼻尖为原点，用眼距统一尺度、双眼连线消除平面内旋转 |
| [基准训练](train_expression_classifier.py) | 对FER-2013图像提取478×3个坐标，在训练集增加偏航和俯仰扰动 |
| [六种方案](train_six_478_classifiers.py) | 比较4个单模型和2种等权软投票，导出概率矩阵与混淆矩阵 |
| [实时分类](expression_effects_webcam.py) | 复用特征提取器与随机森林、MLP，按时间窗口平滑预测 |

推荐Python 3.11，在单独的虚拟环境中安装 `requirements.txt`。仅复核结果可直接打开仓库根目录的[离线页面](../../demo.html)。重新训练时，在 `projects/facial_expression_dataset/facial_expression_dataset` 下准备有使用权限的 `train` 和 `test`。两者均按 `angry, disgust, fear, happy, neutral, sad, surprise` 分目录提供JPG图像。

```sh
python -m pip install -r requirements.txt
python train_expression_classifier.py --train-per-class 0 --test-per-class 0 --pose-copies 1
python train_six_478_classifiers.py
python expression_effects_webcam.py
```

原实验中有27,377条有效训练样本，姿态增强后共54,754条。测试集7,178张中，6,853张成功提取关键点。下表分母均为有效样本，原始图片、特征、模型和逐图预测保留在本地。

| 方案 | 准确率 | 宏平均F1 |
| --- | ---: | ---: |
| RF + MLP | 57.97% | 54.11% |
| LightGBM + RF | 57.00% | 53.44% |
| LightGBM | 55.95% | 52.33% |
| Extra Trees | 55.82% | 52.48% |
| MLP | 55.61% | 51.47% |
| RF | 55.55% | 51.90% |
| 后续实验 · PyTorch MLP三次训练的概率均值 | 55.45% | 48.43% |

## 第三阶段　姿态匹配

原项目已有独立的[实时程序](https://github.com/nbunafan/NUS-2026-VC-bonuslevel/blob/main/danceapp.py)与[姿态处理代码](https://github.com/nbunafan/NUS-2026-VC-bonuslevel/blob/main/pose_utils.py)。使用预训练姿态模型提取人体关键点，通过骨架归一化、动作峰值和时间窗进行匹配。
