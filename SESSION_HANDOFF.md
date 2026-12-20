# TRAIL 407 项目上下文交接文档

## 2026-12-20 模型复刻与参赛评审补充

已按评审页面补充开源交付要求。README 和视频说明均完整保留统一话题 `#嘉立创EDA AI生态热身赛`，并写明中文验收表、真实连续 Git 历史、三个可运行样例和已知限制。没有伪造提交，也没有推送远端。

DSH 目前实际调用并通过的是 `deepseek-v4.1-flash-1214`、`qwen4-35b-a3b` 和 `glm-5.4`，暂不使用 MiniMax。新增 `examples/model-plans/` 保存三个去敏感离线计划，`tests/test_reproduce.py` 覆盖常见 OpenAI Responses、Chat Completions、Anthropic、Ollama 和 Gemini 回包，`tools/review_pack.py` 生成不含密钥、原始回复和思考内容的评审清单。

已执行并通过：

```text
python -m unittest discover -s tests -v  -> 30 tests OK
ruff check 新增代码                     -> All checks passed
python tools/review_pack.py ...         -> PASS, 3 model runs, 24 commits checked
```

嘉立创 EDA 三份独立副本均已实际重建并重开回读。每份保留 P2 其它 61 组导线，P1、P3 和 PCB 与原始副本一致，严格 DRC 通过，飞线 0，网表为 76 个位号、69 个网络和 286 个端点。副本位于 `build/LCEDA-Pro/projects/TRAIL407-CamCheck/verified/`，原始工程和制造资料未修改。

## 2026-12-20 更新 · v4 本地交付

**v4 已完成。暂不提交或推送 Git。** 本轮只处理相机视频和相关核验。未更改硬件设计、制造包或固件源码，未连接开发板，未打样、烧录、充电或实拍。文末 v3 阶段的待办已执行，继续时以本节为准。

| 材料 | 本地入口 |
|---|---|
| 主视频 | [TRAIL407-R1-camera-v4.mp4](media/TRAIL407-R1-camera-v4.mp4) |
| 关键帧与字幕 | [预览图](media/TRAIL407-R1-camera-v4-preview.jpg) · [38 条 SRT](media/TRAIL407-R1-camera-v4.srt) |
| 原始截图 | [嘉立创整窗、局部与六个历史版本](outputs/eda-capture-v4/) · [原理图和 PCB 检查结果](outputs/eda-capture-v4/measurements.json) |
| 制作文件 | [脚本和复现说明](media/v4/README.md) · [纯旁白](media/v4/voice-only.m4a) · [含贴图的 Blender 场景](media/v4/TRAIL407-assembly.blend) |
| 核验 | [成片检查报告](media/v4/verification.json) · [虚拟卡独立回读](media/v4/evidence/readback.json) |

成片 117.9 秒、1920 × 1080、30 fps、3,537 帧。视频有内嵌画面字幕和 10 个章节，SRT 是备用剪辑文件。MP4 共 34,145,238 字节，SHA-256 为 `a80bd9ce1a05c4aa4bacefbb2b4c6c025bacbd30e8323159828177e7735aec99`。

### 已处理的三项反馈

1. 试听确认 v3 约第 4 秒两段人声重叠，最后一句未播完。v4 使用 26 段新旁白，根据实际长度和词边界编排，新配乐在人声出现时降低音量。成片为 48 kHz 双声道 AAC，综合响度 −16.04 LUFS，真峰值 −3.05 dBTP。最短段间空隙 267 ms，尾句后余 927 ms。已试听混音并从 MP4 抽听首尾和转场。
2. 嘉立创专业版在 192 DPI 下重新采集 2556 × 1443 窗口。整页图和局部图分开剪辑。全片逐帧检查时间戳和字幕。8 个整窗镜头共 721 帧，6 个布线阶段共 355 帧，均逐帧对照原图核查四边和整体画面。DRC 使用 [PCB-DRC-window.png](outputs/eda-capture-v4/PCB-DRC-window.png)，其中有“全部 (0)”。`PCB-library-window.png` 仅为元件库备用截图。
3. 加入六个历史工程的真实布线进度，剩余飞线依次为 217、51、36、25、12、0。还有 R7 钢网处理、固件构建、显示缓冲与合成 AVI 对照、FAT16 回读、四种异常提示和托架分解装配。三维渲染中的橙色块是试装量规。

### 本地重剪与从零复现

- 保留上表中的 v4 成片。使用原有三维帧序列重剪，补上无损重封装步骤后，MP4、12 帧预览图和更新后的核验报告均与交付文件逐字节相同。独立 Python 环境从 26 段语音重建的时间轴、SRT、纯旁白和三份 WAV 也一致。
- 从打包的 Blender 工程重新渲染全部 660 帧并重新合成。光照和降噪产生细微像素差异，重建版 MP4 的哈希与原片不同。两版都通过解码检查，3,537 帧的平均 SSIM 为 0.999740，最低为 0.996115，10 个章节和 5,528 个 AAC 包的音频数据一致。重建版仅保留在构建目录作比对。
- 新环境先看[依赖与重剪命令](media/v4/README.md)。旧版命令在本机后台模式会使用 CPU，现由 [prepare_render.py](media/v4/prepare_render.py) 明确选用 OptiX。针对右上角裁剪、缺边、调换布线阶段和中断渲染的检查在 [test_verify.py](media/v4/test_verify.py)。原脚本及交接文档备份位于 `build/v4/clean-20261220-102130/backup/`。

### 当前核验与后续边界

- 本机大陆版 `lceda-pro.exe`，4.1.128.eafc08c8，半离线。最近一次 `doctor` 为 `JLCEDAProdf4369a3`，连接成功且版本匹配。截图使用画布 API，等待文档就绪和原理图跨页一致后适配全部图元。原理图严格检查返回空列表，PCB 严格检查通过，违规 0、检查失败 0、飞线 0。六个历史版本的临时无界面会话均已关闭。
- 本次复核通过 24 项单元测试、38 路引脚分配、两份网表和制造资料。重新构建四个目标，BIN 与对应 HEX 的烧录数据相同，也与已有导出一致。编译器目录为 `<gcc>/bin`。
- 两种图卡测试独立。75 帧动态图卡逐帧比对取景缓冲。603 帧分段测试重复输入同一张图卡，在内存中生成 FAT16 镜像，再独立读取簇链和 600 + 3 个 AVI 索引并全部解码。上述测试不能证明真实采集帧率或实物画质。
- 要复查当前 MP4，在仓库根目录运行 `python media/v4/verify.py`。构建缓存与备份位于 `build/v4/`。保留旧版媒体和已有诊断文件。未经用户明确要求，不对外发布。若后续进入样机阶段，R7 仍须留空，先确认实际电芯规格、极性、保护板尺寸与引线出口。

---

## v3 阶段历史交接

以下保留当时的原始问题和工程背景，其中的工作区状态、视频任务和执行顺序仅为历史记录。

### 当时的目标

制作一台参考影石 Ace 3 的低成本运动相机，主控使用 STM32F407，摄像头使用 OV2640，输出 JPEG，使用 microSD 保存录像，配备 LCD 取景，采用单节 803040 锂电池和 USB Type-C 供电方案。

用户要求使用嘉立创 EDA 完成从原理图、PCB Layout、制造资料到固件离线验证的完整过程展示。视频只保留相机项目，节奏较快，内容需要丰富，画面必须能看出是真实嘉立创专业版工程。

用户最新反馈有三项：

1. 音频有问题
2. 截图不完整，只展示了右上角
3. 视频内容不够丰富

当前用户明确说明暂时不要推送 Git。

## 仓库和路径

本地仓库：

```text
<repo>
```

GitHub 仓库：

```text
https://github.com/yjjy25/JLC-STM32-ActionCam
```

前置 555 工程仓库：

```text
https://github.com/yjjy25/JLC-555-Breathe
```

当前分支：`main`

远端最新提交：

```text
91477c5 加入嘉立创实录快节奏相机视频
```

当前仓库状态只有一个未跟踪调试文件：

```text
media/v3_audio_debug.wav
```

这个 WAV 是排查 v3 音频问题时提取的诊断文件，尚未提交。用户要求暂时不要推送 Git，因此后续修改也只保留在本地，除非用户再次要求推送。

## 嘉立创 EDA 环境

检测到大陆版嘉立创 EDA 专业版：

```text
产品：JLCEDA Pro
命令：lceda-pro
安装目录：D:/Resourse/lceda-pro
可执行文件：D:/Resourse/lceda-pro/lceda-pro.exe
版本：4.1.128.eafc08c8
Build ID：v41.2.1-jlc-sa-win-x64.6
运行模式：HALF_OFFLINE
```

最近一次 doctor 结果：

```json
{
  "ok": true,
  "value": {
    "endpoint": "JLCEDAProdf4369a3",
    "connected": true,
    "bridgeVersion": "4.1.128.eafc08c8",
    "versionMatch": true,
    "resultChannel": true
  }
}
```

嘉立创工程路径：

```text
hardware/JLC-STM32-ActionCam.eprj3
```

工程包含三页原理图：

```text
P1 供电
P2 STM32 主控
P3 影像与存储
```

## 已完成的硬件工程

- STM32F407 主控
- OV2640 DCMI 摄像头接口
- JPEG 图像采集
- microSD 存储
- SPI1 LCD 接口
- SPI2 和 FatFs
- 160×80 ST7735S LCD 取景
- USB Type-C 输入
- BQ24074 充电管理
- TPS63001 3.3 V 升降压
- TH1 温度检测
- 803040 电池接口和托架
- 拍照按键
- 录像按键
- SWD 调试接口
- 低压、卡满、拔卡和摄像头超时处理

### 原理图结果

- 三页原理图已经核对
- 原理图 DRC 为空
- 76 个位号
- 69 条网络
- 286 个已连接端点
- Protel2 网表已经导出

### PCB 结果

- 56 × 46 mm 板框
- 四层板
- Top、GND、3V3、Bottom
- 飞线为 0
- PCB DRC 为 0
- Gerber 已导出
- BOM 已导出
- 贴片坐标已导出
- 钢网和钻孔资料已导出
- STEP 已导出
- 803040 电池托架 STEP/STL 已生成

## 已验证的固件和离线测试

```text
python -m unittest discover -s tests -q
```

结果：24 项测试通过。

其他已验证结果：

- 603 帧录像分为 600 + 3
- 75 帧 AVI 合成回放通过
- 虚拟 SD 卡 FAT 回读通过
- JPEG 写入和索引检查通过
- LCD QVGA/VGA 取景测试通过
- 低压状态测试通过
- 拔卡状态测试通过
- 卡满状态测试通过
- 摄像头超时测试通过
- HEX 和 BIN 逐字节核对通过
- 固件交叉编译通过

## 实体样机状态

以下内容仍未完成：

- PCB 打样
- 实体上电
- 固件烧录
- Type-C 充电
- 实体拍照和录像
- 实体 LCD 点亮
- 温升测试
- 续航测试
- 防水测试
- 运动画面质量测试
- 803040 保护板尺寸确认
- 电池厚度和导线出口测量

视频和文档不能把电脑合成画面、虚拟 SD 卡、3D 预览或软件显示缓冲写成实体实测结果。

## 视频版本

### v2

```text
media/TRAIL407-R1-process-v2.mp4
media/TRAIL407-R1-process-v2.srt
```

约 2 分 54 秒，展示三页原理图和 PCB 阶段变化，但信息卡较多，内容范围较宽。

### v3

```text
media/TRAIL407-R1-camera-v3.mp4
media/TRAIL407-R1-camera-v3.srt
```

当前规格：

- 60 秒
- 1920×1080
- 24 fps
- MP4 有音频轨
- 只展示相机项目
- 使用嘉立创专业版真实窗口截图
- 包含工程树、P1、P2、P3、PCB Layout 和 3D 预览
- 使用旁白和原创轻快配乐

本地视频路径：

```text
<repo>\media\TRAIL407-R1-camera-v3.mp4
```

## v3 当前问题

### 音频

用户反馈音频有问题。

已经确认：

- 音频轨存在
- 音频时长为 60 秒
- 音频最大归一化幅值约 0.829
- 音频整体 RMS 约 0.099
- 旁白插入时间是 0、4、12、20、28、42、54 秒
- 配乐从 0 秒持续到结尾
- 旁白使用 Edge TTS `zh-CN-XiaoxiaoNeural`
- 旁白语速设置为 `+12%`

仍然无法确认用户听到的具体问题属于音量、混音比例、段落错位、停顿、TTS 音色、编码兼容性或爆音。模型当前无法直接试听音频，需要用本机播放器或可实际试听的音频工具检查。

下一步建议：

1. 重新导出旁白
2. 放慢语速
3. 降低配乐音量
4. 提高旁白音量
5. 使用 loudnorm 或峰值限制
6. 检查旁白段落实际时长和插入点
7. 重新提取音轨并试听

### 截图不完整

用户反馈截图只展示了右上角。

现有截图：

```text
outputs/eda-capture-v3/desktop-eda2.png
outputs/eda-capture-v3/P1-power.png
outputs/eda-capture-v3/P2-stm32.png
outputs/eda-capture-v3/P3-camera-storage.png
outputs/eda-capture-v3/PCB-layout.png
outputs/eda-capture-v3/3d-canvas.png
```

其中嘉立创窗口截图大多为 1280×800，3D 画布截图为 2160×1780。

使用过的嘉立创 API：

```javascript
eda.dmt_EditorControl.openDocument(...)
eda.dmt_EditorControl.waitForDocumentReady(...)
eda.dmt_EditorControl.activateDocument(...)
eda.dmt_EditorControl.zoomToAllPrimitives(...)
eda.dmt_EditorControl.openPcb3DPreview(...)
eda.dmt_EditorControl.getCurrentRenderedAreaImage(...)
```

下一轮必须重新确认完整视口，避免继续使用局部裁剪结果。建议分别捕获：

- P1 完整图页和电源局部
- P2 完整图页和 STM32 局部
- P3 完整图页和摄像头、LCD、microSD 局部
- PCB 全板、正面和背面
- 3D 顶视图、斜视图和接口局部
- DRC、网表和制造资料输出结果

每次原理图或 PCB 截图前都应等待文档就绪并执行 `zoomToAllPrimitives`。视频合成时应使用完整 PNG，避免对桌面截图再次裁剪。

### 内容不够丰富

用户要求仍然只展示相机，但需要增加工程过程细节。

建议 v4 结构为 90 到 120 秒：

1. 影石 Ace 3 带来的自制相机灵感
2. 嘉立创工程树和工程名称
3. P1 完整供电原理图
4. Type-C、BQ24074、TPS63001 局部
5. P2 STM32F407 完整原理图
6. DCMI、SPI、按键和 SWD 局部
7. P3 OV2640、LCD 和 microSD
8. PCB 器件布局
9. PCB 电源布线
10. 摄像头和 microSD 信号布线
11. PCB 正面和背面
12. DRC、网表和制造资料
13. 固件构建结果
14. 603 帧录像分段和虚拟 SD 测试
15. 3D 顶视图和斜视图
16. 最终限制和下一步

## 重要链接

GitHub 仓库：

```text
https://github.com/yjjy25/JLC-STM32-ActionCam
```

当前 v3 视频远端链接：

```text
https://github.com/yjjy25/JLC-STM32-ActionCam/blob/main/media/TRAIL407-R1-camera-v3.mp4
```

嘉立创截图目录：

```text
https://github.com/yjjy25/JLC-STM32-ActionCam/tree/main/outputs/eda-capture-v3
```

## 原定的 v4 执行顺序（已完成）

1. 保留当前工作树，不执行 Git push
2. 重新打开嘉立创工程
3. 重新捕获完整原理图、PCB 和 3D 画面
4. 检查每张截图是否包含完整工程区域
5. 重新整理 90 到 120 秒脚本
6. 重新生成旁白和配乐
7. 调整音量并实际试听
8. 生成 `TRAIL407-R1-camera-v4.mp4`
9. 生成 `TRAIL407-R1-camera-v4.srt`
10. 检查视频时长、尺寸、帧率、音频轨和关键时间点
11. 更新 README
12. 暂时只保留本地改动，等待用户明确要求后再提交或推送

\n