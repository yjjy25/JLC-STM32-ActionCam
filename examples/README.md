# 可运行示例

这些示例不需要 API 密钥，也不会调用网络。每个 JSON 都是一次真实模型复刻结果的脱敏副本。核验器会重新检查 38 路 STM32 引脚、原理图和 PCB 网表、制造资料、电池极性、R7 禁装和三种供电工况。

## DeepSeek

```powershell
python -m camcheck reproduce `
  --answer examples/model-plans/deepseek-v4.1-flash-1214.json `
  --out build/examples/deepseek
```

预期结果是 `PASS`。输出目录包含 `io.csv`、`plan.json` 和 `verification.json`。

## 通义千问

```powershell
python -m camcheck reproduce `
  --answer examples/model-plans/qwen4-35b-a3b.json `
  --out build/examples/qwen
```

预期结果是 `PASS`，并得到 38 行接线表。

## GLM

```powershell
python -m camcheck reproduce `
  --answer examples/model-plans/glm-5.4.json `
  --out build/examples/glm
```

预期结果是 `PASS`。标称工况为 `PASS`，3.2 V 低压和额外 300 mA 写卡峰值为 `HOLD`。

## 直接查看任务卡

```powershell
python -m camcheck reproduce --prompt
```

三个模型示例使用同一任务卡，便于评审比较不同模型的输出。联网调用 DSH 时，使用仓库根目录 README 中的 `tools/dsh_reproduce.py` 命令。联网调用会消耗 API 额度，离线示例优先用于复现。

## 555 呼吸灯板

仓库同时包含前置 CLI 练习 [JLC-555-Breathe](JLC-555-Breathe/)。其中保留可编辑嘉立创 EDA 工程、原理图和 PCB 网表、Gerber、BOM、贴片坐标、STEP 以及测试脚本。

在 PowerShell 中运行完整示例：

```powershell
Push-Location examples/JLC-555-Breathe
python -m unittest discover -s tests -v
Pop-Location
```

预期 14 项测试通过，覆盖 USB-C 双 CC 下拉、MCP73831 充电、LMC555 定时和 LED 反馈、30 个器件与 18 个网络、48 × 32 mm 双层 PCB、重开后 0 条飞线、PCB DRC 0 项，以及 Gerber、BOM、PNP、网表和 STEP 文件。该示例同样属于电脑离线核验，实际充电电流、温升、周期和亮度仍需样机测试。
