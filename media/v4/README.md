# TRAIL 407 v4 剪辑记录

[观看成片](../TRAIL407-R1-camera-v4.mp4) · [12 张关键帧](../TRAIL407-R1-camera-v4-preview.jpg) · [章节表](../README.md) · [核验报告](verification.json)

## 画面从哪里来

- [工程截图](../../outputs/eda-capture-v4/)来自大陆版嘉立创 EDA 专业版 4.1.128。整窗素材按客户端实际像素 2556 × 1443 采集，系统缩放为 200%。图页打开后等待文档就绪，原理图还等待跨页一致，再适配全部图元。整窗按比例放入 1920 × 1080 画面，字幕区独立。局部图来自编辑器区域视图。彩色框是剪辑标注。
- [六个布线阶段](../../outputs/eda-capture-v4/stages/)使用各次 Git 历史的独立工程副本。阶段位号和丝印可能与最终导出略有差别。[飞线和 DRC 数据](../../outputs/eda-capture-v4/measurements.json)来自客户端回读。[DRC 窗口](../../outputs/eda-capture-v4/PCB-DRC-window.png)可见“全部 (0)”。
- [四层制造资料](../../outputs/manufacturing/)对应画面中的铜层、装配数量和贴片中心。层间距离为了展示而放大。R7 画面用过滤前、后的顶面钢网叠加铜、阻焊和丝印绘制。两处锡膏开口移除，铜焊盘不变。
- [装配工程](TRAIL407-assembly.blend)读取 R1 的 245 个 STEP 实体和三件[托架模型](../../outputs/holder/)，贴图取自本项目 Gerber，已打包到场景中。基础装配渲染隐藏部分选装件，嘉立创库预览可能仍显示排针。蓝色阻焊和材质是展示选择。橙色量规尺寸为 42 × 31.5 × 9.3 mm。相机模组、屏幕和实际电池均未实装。

| 工程记录 | 进度 | 剩余飞线 |
|---|---|---:|
| `efba96f` | 布局和安装孔 | 217 |
| `706d545` | 供电、去耦和内层平面 | 51 |
| `320e6bf` | OV2640 时钟、DCMI、控制和复位 | 36 |
| `c989278` | microSD 与卡检 | 25 |
| `d76d220` | 供电监测、按键和复位 | 12 |
| `1e3232d` | LCD、调试口和预留接口 | 0 |

## 两次录像测试

1. [75 帧动态图卡](evidence/SYNTH.AVI)由项目的 C 写入器录制。取出 AVI 中每个 JPEG 交给固件的 `view_image`，检查 104 × 78 区域每个像素恰好写入一次。视频加速并排显示电脑回放和同一帧的 160 × 80 软件显示缓冲。
2. 分段测试向内存中的 8 MiB FAT16 镜像重复写入同一张 QVGA 合成图卡 603 次。独立解析两份 FAT、根目录、簇链、AVI 索引和每帧 JPEG，再解码两段视频。第一段 6,045,832 字节、600 帧，第二段 30,460 字节、3 帧。拍照文件为 34,253 字节。[回读结果](evidence/readback.json)和[异常测试记录](evidence/controller.txt)可单独复核。

以上结果只反映离线逻辑。实物画质、帧率、写卡速度、充电安全、温升和续航均待样机验证。

## 音频和字幕

[旁白脚本](narration.json)每行依次给出场景名、字幕和可选的朗读用文本。已保存 26 段 Xiaoxiao 中文合成语音与词边界，语速为 +2%。[混音脚本](soundtrack.py)按解码后的实际时间安排每句，段间最短空隙 267 ms，最后一句之后保留约 927 ms。配乐由脚本合成，固定随机种子，讲话时降低伴奏。纯旁白为 [voice-only.m4a](voice-only.m4a)。

成片有 3,537 帧、10 个章节和 38 条中文字幕。综合响度 −16.04 LUFS，真峰值 −3.05 dBTP。检查脚本逐帧验证时间戳、字幕像素和画面对比度，并将 26 段旁白与成片和独立 M4A 逐段比对。MP4 中每段旁白的相关峰都落在预定采样点。

8 个整窗镜头共 721 帧，6 个布线阶段共 355 帧。每一帧都对照原图检查全图和四边。布线还会单独比对走线有变化的像素，确认阶段顺序。报告中 `captures` 下的 `max_mae_all_top_bottom_left_right` 依次记录全图、上、下、左、右的最大帧平均绝对亮度误差，数值包含高亮标注与有损编码差异。

## 本地复现

在仓库根目录运行。当前版本使用 Windows 11 字体目录中的微软雅黑、Bahnschrift、Segoe UI 和 Consolas，以及 64 位 Python 3.14。当前电脑可直接运行 `python media/v4/verify.py`。新环境可在 PowerShell 中按下面的步骤安装[固定版本的依赖](requirements.txt)。首次安装可能需要联网，核验过程本身不需要 EDA、语音服务或硬件。

```powershell
python -m venv build/v4/venv
$py = ".\build\v4\venv\Scripts\python.exe"
& $py -m pip install --only-binary=:all: -r media/v4/requirements.txt
& $py media/v4/verify.py
```

默认将核验结果和预览输出到 `build/v4/verification.json`、`build/v4/preview.jpg`。缺少本地 WAV 时，检查脚本会根据缓存的旁白片段重新合成。发布版 MP4、SRT 和报告保持原样。

要检验脚本是否能识别截图错误，可运行 `& $py media/v4/test_verify.py -v`。四项测试覆盖 14 张原图、14 种只保留右上角的裁剪、56 种缺边、30 种布线阶段调换，以及新渲染中途停止时的缺帧处理。所有出错样例都在内存或临时目录中构造。

重剪时沿用上面的 `$py`。已有完整帧序列时可跳过 Blender 两行。重新渲染时请按本机实际位置修改 Blender 5.2 路径。[渲染准备脚本](prepare_render.py)检查 245 个 STEP 实体和两张内嵌贴图，优先使用 NVIDIA OptiX，无法使用时选择 CPU。它只影响本次后台进程。

```powershell
$frames = New-Item -ItemType Directory -Force -Path build/v4/frames
& 'E:/Blender/blender.exe' -b media/v4/TRAIL407-assembly.blend --python-exit-code 1 -P media/v4/prepare_render.py -o (Join-Path $frames.FullName 'trail-') -s 1 -e 660 -a
& $py media/v4/soundtrack.py --stems-only
& $py media/v4/film.py
& $py media/v4/verify.py build/v4/candidate.mp4
```

`--stems-only` 只生成 WAV 并检查已有时间轴。省略该参数会更新 [timeline.json](timeline.json)、SRT 和纯旁白。修改台词后也要替换同名音频与词边界，并复核 [film.py](film.py) 中的镜头时点。成片保留 H.264、BT.709、48 kHz AAC 和 MP4 章节。

本机用原始渲染帧重剪时，MP4、预览图和报告与交付版逐字节一致。重新计算光照及降噪可能引入细小的像素差异，重新渲染后的 MP4 应以解码核验结果为准。`build/v4/frames/` 内只要存在新序列，就必须备齐 1 至 660 帧。缺帧时脚本会停止，避免混入旧版镜头。

要重新采集主机侧画面，先按[固件说明](../../firmware/README.md)准备 GCC 和 OpenCV，再执行以下命令。`collect.py` 只给 `build/v4/host-film/` 下的测试副本加观察点，更新本目录的 `evidence/`，不改动固件源码。

```powershell
& $py firmware/tests/card.py
& $py firmware/tests/controller.py
& $py media/v4/collect.py
```
