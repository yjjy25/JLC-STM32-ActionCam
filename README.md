# 随行相机 | STM32 运动相机与嘉立创 EDA 工程核验工具

#嘉立创EDA AI生态热身赛

想用一块单片机、一颗摄像头和一节小锂电，做一台骑行时能装进口袋、回家能取出存储卡看记录的相机。这里把做板过程中最容易出错的供电、引脚和网表校验做成可重复运行的工具，供改板和打样前复核。

**立项状态**　新工程开发中。尚未打样、上电或拍摄。拟用于工具生态赛道，命令行工具独立运行，无需模型密钥。前置练习为 [555 呼吸灯](https://github.com/yjjy25/JLC-555-Breathe)。

## 设计边界

- 单目、STM32 主控，传感器输出 JPEG，microSD 本地记录。先验证能稳定记录和回读，再评估画质和帧率。
- 按 803040 单节带保护板软包电池设计。商品标称 3.7 V、1000 mAh、3.7 Wh，两根裸线。终止电压、倍率、引线极性、保护板动作点和外形须由实物与规格书确认。
- USB Type-C 充电。重点检查低电压供电裕量、充电温升和写卡峰值。尺寸、重量、续航均以样机实测为准。
- 新建嘉立创 EDA 专业版工程，不复用未验证的早期布线。使用 [官方 CLI Skill](https://github.com/easyeda/easyeda-cli-skill) 保留设计过程。

## 目标验收表

| 目标 | 验收依据 | 状态 |
|---|---|---|
| 供电预算 | 标称、低电、过载案例可复现，区分估算与实测 | 6 项离线测试通过 |
| 引脚与工程核验 | 发现冲突、漏接、网表差异，异常退出码非零 | 38 路和两份网表通过 |
| 相机原理图 | 可编辑工程、器件编号、接口依据和逐脚复查 | 三页已核对，原理图 DRC 0 项 |
| PCB | 工程重开后导出网络、飞线、DRC 和制造资料 | 重开后飞线 0、DRC 0，[打样资料](outputs/manufacturing/)已导出 |
| 固件 | 交叉编译及离线记录回放检查 | HEX/BIN 构建与 603 帧离线回放通过 |
| 视频 | 项目介绍、真实操作、异常案例、核验结果和复现步骤 | v2 已完成，2 分 54 秒 |
| 样机 | 实测安全充电、启动、拍摄、录像、回读、温升与续航 | 待实物 |

[活动页](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [过程分享活动](https://oshwhub.com/activities/ai-hardware-tool-ecosystem/share)

![TRAIL 407 R1 顶层制造数据预览](outputs/pcb-front.png)

[背面](outputs/pcb-back.png) · [嘉立创画布](outputs/pcb-editor.png) · [PCB DRC](outputs/pcb-drc.json) · [核验摘要](outputs/pcb-check.json) · [STEP 装配参考](outputs/Trail407-R1-3D.zip)

## 用电脑复现

安装 Python 3.10 或更高版本和 Git，使用终端进入仓库根目录。核验工具仅用标准库。退出码 0 表示满足当前建模条件，1 表示发现问题，2 表示输入或参数错误。

```sh
git clone https://github.com/yjjy25/JLC-STM32-ActionCam.git
cd JLC-STM32-ActionCam
python -m unittest discover -s tests -v
```

| 案例 | 命令 | 预期 |
|---|---|---|
| 标称负载 | `python -m camcheck power` | PASS，平均 210 mA，峰值 530 mA |
| 低电量 | `python -m camcheck power --cell-v 3.2` | HOLD，LOW_VOLTAGE，退出 1 |
| 额外写入浪涌 | `python -m camcheck power --extra-peak-ma 300` | HOLD，RAIL_OVERLOAD 与 CELL_BUDGET，退出 1 |
| 单位错误 | `python -m camcheck power --cell-v 3700` | 无效输入，退出 2 |

可复制并修改 [预算配置](design/power.json)，通过 `--profile 文件名` 指定。每项负载按平均、峰值两个 mA 数填写。各负载、可用容量比例、效率、0.8 A 放电和 0.3 A 充电门槛均为设计假设。电池允许值须查供应商规格。3.7 Wh × 80% × 90% ÷ 0.693 W 得到满电使用约 3.84 小时的情景估算。改变电压仅计算瞬时电流和低电告警，runtime_h 始终指满电预算。充电损耗仅按线性恒流压差估算，未计并发系统供电、热调节或预充。

[TI BQ24074](https://www.ti.com/lit/ds/symlink/bq24074.pdf) 的 3.57 kΩ ISET 对应典型 249 mA，按 975 AΩ 和 −1% 电阻计算的上沿约 276 mA。[TPS63001](https://www.ti.com/lit/ds/symlink/tps63001.pdf) 提供固定 3.3 V 升降压。核验通过只表示符合配置内的筛选条件。


### STM32 引脚检查

执行 `python -m camcheck pins`，预期得到 `PASS` 和 `assigned = 38`。修改 [引脚表](design/io.csv) 的副本，把 LCD_SCK 改为 PA6、31，运行 `python -m camcheck pins --csv 副本.csv`，预期提示 PA6 冲突。对照 [ST 开放引脚数据](https://github.com/STMicroelectronics/STM32_open_pin_data/blob/master/mcu/STM32F407V(E-G)Tx.xml) 时，加上 `--xml STM32F407VE.xml` 并将下载的原始 XML 保存为这个文件名。工具逐项比对管脚、物理编号和信号名。本项目的外设复用白名单只覆盖选定路线，使用其他合法路线时要同步修改配置和固件。

DCMI 的 D0 到 D7 接 OV2640 模组的 Y2 到 Y9。PA6 专用于采集时钟，SPI1 仅发送。PA15 的可选 I²S 接口需使用 SWD 调试。针对微雪的原版模组，仅以开漏控制复位，PWDN 在模组上已接地。


## 原理图与装配边界

用嘉立创 EDA 专业版 4.1.128 打开 [工程入口](hardware/JLC-STM32-ActionCam.eprj3)，保留整个 hardware 目录。分为 [P1 电源](outputs/P1.svg)、[P2 主控](outputs/P2.svg)、[P3 影像与存储](outputs/P3.svg)。三页共 76 个位号。关闭重开后严格原理图检查返回空列表，导出 [Protel2 网表](outputs/schematic.net) 得到 69 条网络和 286 个已连接端点。

**禁止直接接未知电芯试充。** J2 是两根裸线的焊孔，先用表确认正负，1 正 2 负。TH1 使用 103AT-2，经绝缘贴在软包电芯表面。核实电池允许 4.20 V 体系及公差、充电电流和温度范围前，R7 必须空置。J3、J5、J6 可直接焊短线。原理图灰色器件代表不随基础版贴装的排针或跳线。


### 网表复核

执行 `python -m camcheck nets`，默认将 [设计清单](design/board.json) 与原理图 Protel2 导出文件、主控引脚表作交叉检查。当前样例预期 PASS，76 个位号、69 个网络、286 个端点。传入 `--pcb 文件.net` 可同时检查 PCB 网表。可用 `--board`、`--sch` 和 `--io` 指定副本。该解析器只针对嘉立创 4.1.128 导出的 Protel 2.0 文本，保留空字段，拒绝重复位号、重复端点和截断记录。UID、料号、封装、阻容值、是否列入 BOM 和每个网络分别比较。原理图中有意不接的引脚不能出现在导出的连接中。

`python -m unittest discover -s tests -p test_netlist.py -v` 包含反接电池、丢失 U1 供电脚、误装充电跳线、丢失 J6 封装的内存副本，原始文件保持不变。

### PCB 布局

板框 56 × 46 mm，圆角半径 3 mm，四角各有直径 2.2 mm 的非金属化安装孔。按 [JLC7628 四层 1.2 mm 参考叠层](https://cart.jlcpcb.com/client/template/placeOrder/impedance.html) 建模，实际板厂叠层须另行核实。四层依次为顶层、GND、3V3、底层，见 [客户端回读](outputs/stackup.json)，此文件中的厚度单位为 mil。J1 四个固定脚槽孔已按 TYPE-C-31-M-16 图纸调整到 0.60 × 1.40 mm，中心距 8.64 × 3.80 mm。

`python -m camcheck nets --pcb outputs/pcb.net` 同时核验原理图和板上管脚网络。PCB 网络匹配只说明管脚已分配正确的网络，走线的物理连通性必须再看飞线和 DRC。

供电阶段先布 Type-C、充电电源路径和升降压回路，再布 MCU 电容和外设去耦。在内层建立 GND 与 3V3 两块整面覆铜，顶底层走线。初次检查发现五个过孔小于工程的 0.30 mm 下限，扩大后再检查，剩余问题均为待连接信号。


### 制造包和装配核查

在仓库根目录执行 `python -m camcheck fab`。预期 PASS，331 个独立焊盘，71 个装配位号，69 条机器坐标，133 个过孔，178 个金属化孔和 8 个非金属化孔。过孔已包括在金属化孔内。程序复核飞针文件中的网络与未连接端、通孔重复记录、J1 槽孔、安装孔、BOM 料号、贴片中心与参考点、两面装配方向、R7 禁装和 U3 钢网窗口。该检查针对本版文件结构，不代替 Gerber 全图连通性分析。

重新导出时，在嘉立创专业版 PCB 页面分别导出毫米制 Gerber（绝对 4.5 格式）、BOM 和含全部位号的毫米制贴片坐标，后两项都选 CSV。保留原始文件，然后执行以下命令。输出目录须为新目录。

```sh
python -m camcheck prepare Original.zip Original-BOM.csv Original-PNP.csv build/R1
python -m camcheck fab --dir build/R1
python -m unittest discover -s tests -p test_fab.py -v
```

前两条都应返回 PASS。第三条有 6 组测试，包含误装 R7、误用母座原点、飞针电池极性错误、重叠钢网和缺层案例。prepare 只处理本版 R7 的两个钢网开口，检查失败不交付新包。重复过滤会被拒绝。更改版图时须复核几何条件与禁装策略。


## 固件、托架和视频

- [固件构建与操作说明](firmware/README.md)
- [默认构建 HEX、ELF 与独立自检目标](outputs/firmware/)
- [803040 电池托架与复现说明](mechanical/README.md)
- [嘉立创实录快节奏版 v3](media/TRAIL407-R1-camera-v3.mp4) · [字幕](media/TRAIL407-R1-camera-v3.srt)
- [从 0 到 1 的过程视频 v2](media/TRAIL407-R1-process-v2.mp4) · [字幕](media/TRAIL407-R1-process-v2.srt)

视频中的屏幕、录像和 SD 卡均为电脑上的合成或虚拟测试。尚未进行实体板上电、充电、拍摄、温升、续航和防水测试。
