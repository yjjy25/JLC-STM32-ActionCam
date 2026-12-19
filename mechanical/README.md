# 803040 电池托架

\`holder.py\` 按仓库中的 56 × 46 mm 板框和四个 M2.2 安装孔生成三件 CAD 文件。

| 文件 | 作用 |
|---|---|
| \`outputs/holder/tray.step\` / \`.stl\` | 3D 打印托盘，内腔 44 × 33.6 × 10.8 mm |
| \`outputs/holder/shield.step\` / \`.stl\` | 1.4 mm 电气绝缘隔板和安装柱 |
| \`outputs/holder/dummy-maximum.step\` / \`.stl\` | 42 × 31.5 × 9.3 mm 试装量规 |
| \`outputs/holder/holder-fit.step\` | 托盘、隔板、量规和板的装配检查 |
| \`outputs/holder/verify.json\` | 尺寸、体积、闭合网格和干涉检查结果 |

## 复现

需要 Python、\`cadquery-ocp\` 和 \`trimesh\`。本机验证使用临时依赖目录，不修改系统环境。

\`\`\`powershell
$env:PYTHONPATH = "C:\Users\yujiyu\AppData\Local\Temp\cam407-eda-20261219\caddeps"
python mechanical/holder.py
\`\`\`

脚本读取 \`outputs/Trail407-R1-3D.zip\` 中的实际 STEP，验证安装孔、焊脚和隔板没有实体干涉，然后独立读取 STEP、生成 STL 并检查闭合网格。当前验证结果是后侧最大伸出焊脚约 1.9796 mm，隔板与板之间保留约 1.6204 mm 净距。

电芯外形只按商品图标称 40 × 30 × 8 mm 建模。实际保护板、导线出口、厚度公差和软包鼓胀没有测量。装配时先用量规试装，电芯上下各放绝缘片，禁止压折或刺穿软包。R7 仍须禁装，未确认电芯规格前不能充电。
