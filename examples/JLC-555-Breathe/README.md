# 555 呼吸灯板

用一块小板验证嘉立创 EDA 专业版 CLI 的器件检索、原理图、PCB 和制造文件导出流程。目标是单节锂离子电池供电，通过 USB Type-C 从 5 V 充电，红灯亮度连续起伏。使用硬件定时器，无需写入固件。

这是[报名前的 CLI 练习](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)，与正式参赛项目分开记录。每个功能在完成并检查后提交。当前状态见[目标验收表](docs/acceptance.md)。

## 环境自检

1. 安装 [嘉立创 EDA 专业版桌面客户端](https://lceda.cn/page/download) 和 Python 3.10 或更新版本。此次采用 Windows x64 专业版 4.1.128。
2. 若用智能助手操作，按[官方 CLI Skill](https://github.com/easyeda/easyeda-cli-skill) 的说明安装并运行自带的探测脚本。
3. 打开客户端，在项目根目录执行下面的命令。脚本仅读取帮助和连接状态。若客户端未在 PATH 中，可用参数指定可执行文件。

~~~powershell
python tools/check_cli.py
python tools/check_cli.py --exe "D:/EDA/lceda-pro.exe"
~~~

预期打印客户端版本、运行模式与连接状态。版本至少 4.1.118 且编辑器已连接、版本匹配时退出码为 0。安装后若旧终端找不到命令，可重开终端或使用探测脚本返回的实际路径。

## 电池使用边界

仅考虑带过充、过放和过流保护的单节 4.20 V 锂离子电池组。接电池前须核对正负极、充电规格和保护板。未经实物验证的工程请勿直接批量生产。

#嘉立创EDA AI生态热身赛
## USB-C 供电与充电

下载整个仓库，用专业版打开 [硬件工程](hardware/JLC-555-Breathe.eprj3)，保留同级目录。查看[原理图](outputs/schematic.svg)和[从原理图导出的 Protel2 网表](outputs/schematic.net)。原理图、PCB 布局和双层布线已完成。

~~~powershell
python -m unittest discover -s tests -p "test_power.py" -v
~~~

只需 Python 标准库。预期 4 项通过。依次核对 USB-C 正反插所需的两个独立下拉、充电与指示灯、供电切换，以及故意断开 CC2 的反例。检查直接读取网表，若编辑原理图，应先重新导出 Protel2 网表再运行。

- J1 用于 5 V 输入。R1 和 R2 分别将 CC1 和 CC2 经 5.1 kΩ 下拉，无数据及 PD 功能。F1 为输入自恢复保险丝。
- U1 选用 [MCP73831T-2ACI/OT](https://ww1.microchip.com/downloads/aemDocuments/documents/APID/ProductDocuments/DataSheets/MCP73831-Family-Data-Sheet-DS20001984H.pdf)。按手册第 5 章公式，12 kΩ 对应标称恒流 1000 / 12 ≈ 83 mA。J2 的 1 脚为 BAT 正极，2 脚为 GND。黄灯 D2 指示充电状态。
- 参考 [Microchip AN1149](https://ww1.microchip.com/downloads/en/AppNotes/01149c.pdf) 的分流供电电路。正常接入 5 V 后由 D1 供灯，Q1 截止。拔线后 R5 拉低栅极，Q1 导通。SW1 仅切换灯光。这个电路没有电芯温度检测，没有反接保护。不要使用裸电芯，也不要仅凭插头形状判断极性。

## 呼吸灯

[低压 CMOS 计时器 LMC555](https://www.ti.com/lit/ds/symlink/lmc555.pdf) 的 3 脚通过 R6 给 C4 充放电，2 脚与 6 脚检测电容电压，7 脚有意悬空，参考数据手册 §8.2.5。R7 与 R8 取样缓慢起伏的电压，[TLV9001](https://www.ti.com/lit/ds/symlink/tlv9001.pdf) 根据 R11 的压降调节 D3 电流。C8 提供高频反馈。3.7 V 下的理论周期约 3.09 s，峰值约 2.90 mA。电容直流偏压、器件公差和实际亮度有待实测。

~~~powershell
python -m unittest discover -s tests -p "test_light.py" -v
~~~

预期 3 项通过。分别核对定时与去耦、LED 极性与负反馈、整张原理图的 30 个器件和 18 个网络。单独的空脚为 SW1 的 1 脚和 U2 的 7 脚。

## PCB 布局检查

~~~powershell
python -m unittest discover -s tests -p "test_layout.py" -v
~~~

预期 3 项通过。脚本直接读取 PCB1.epcb2，比较全部器件的唯一标识和引脚网络，核对 48 × 32 mm、半径 2 mm 的圆角板框及接口朝向，再检查 J1 的 4 个屏蔽槽孔。布局检查在布线前保留 64 条待布飞线，布线阶段已完成并单独复验。

J1 使用 [TYPE-C-31-M-16，C283541](https://item.szlcsc.com/datasheet/TYPE-C-31-M-16/269352.html)。按厂家推荐焊盘图将工程内的四个金属化槽调至 0.60 × 1.40 mm，两列中心距 8.64 mm，两排中心距 3.80 mm。J1 和 SW1 伸出板外的图形放在装配层。替换器件或更新系统库封装时应复跑上述检查。J2 为 PH 2.0 mm 直插立式座，接线前核实插头端序。



## PCB 布线

使用嘉立创 EDA 专业版自动布线引擎在顶层和底层完成 64 条飞线。重新打开工程后由 CLI 回读到 227 段铜线、3 个过孔、1 个底层 GND 实心覆铜和 0 条飞线。PCB DRC 返回 `passed`，错误数为 0。底层覆铜边界向板边内缩 0.5 mm，覆铜重建后再次保存并重新打开工程。

~~~powershell
python -m unittest discover -s tests -p "test_route.py" -v
~~~

预期 3 项通过。测试直接读取保存后的 PCB 源文件和 CLI 生成的 `outputs/pcb-check.json`，检查 30 个器件、84 个焊盘、82 个联网焊盘、板框、零飞线和 DRC 结果。自动布线和静态 DRC 不能替代样板实测，生产前仍须检查封装、焊接方向、充电温升和电池保护板。

## 制造文件导出

Gerber、STEP 和网表由嘉立创 EDA 专业版 4.1.128 导出。BOM 和贴片坐标也保存在 `outputs/`，可以直接交给后续打样流程。

~~~powershell
python -m unittest discover -s tests -p "test_manufacturing.py" -v
~~~

预期 1 项通过。测试检查 Gerber 压缩包中的顶层、底层、丝印、板框和钻孔文件，并确认 BOM、贴片坐标、PCB Protel2 网表和 STEP 文件非空。

```text
outputs/JLC-555-Breathe-Gerber.zip
outputs/JLC-555-Breathe-BOM.csv
outputs/JLC-555-Breathe-PNP.csv
outputs/JLC-555-Breathe-PCB.net
outputs/JLC-555-Breathe.step
```
