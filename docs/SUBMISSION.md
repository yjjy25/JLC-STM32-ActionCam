# GitHub 与活动页面提交草稿

以下文字可作为 GitHub 仓库简介、Release 说明或项目演示视频简介的基础。发布时保留统一话题，不要删去开头的 `#`。

## 标题

`#嘉立创EDA AI生态热身赛｜TRAIL 407 STM32 运动相机与跨模型工程核验`

## 简介

`#嘉立创EDA AI生态热身赛`

本项目使用 STM32F407、OV2640、LCD、microSD 和单节锂电池，配套嘉立创 EDA 工程核验工具。模型只生成结构化接线计划，代码在本地复核 38 路引脚、两份 Protel2 网表、制造资料和供电约束，并可在嘉立创 EDA 专业版副本中重建 P2 主控页导线。

仓库包含中文 README、目标验收表、连续开发记录、固件和离线测试。DeepSeek、千问和 GLM 三个模型使用同一任务卡实际调用并通过，结果可用三个无 API 的样例重放。原始回复、模型思考和 API 密钥不会写入仓库。

## 评审复现入口

```sh
python -m unittest discover -s tests -v
python -m camcheck power --cell-v 3.2
python -m camcheck reproduce --answer examples/model-plans/deepseek-v4.1-flash-1214.json --out build/reproduce-deepseek
python tools/review_pack.py --models-dir build/model-check/verified --out build/review/review-manifest.json
```

预期结果分别是测试通过、低压场景 `HOLD`、模型计划 `PASS` 和评审清单 `PASS`。这里的电脑离线验证不等同于实体板上电、充电、拍摄或续航测试。

## GitHub 交付检查

- README 和视频发布信息完整保留 `#嘉立创EDA AI生态热身赛`
- 工程、源代码、测试和开发记录均在公开仓库中
- `git log --date=iso-strict` 能看到从项目早期开始的真实连续提交
- README 写明安装步骤、可运行命令、预期结果和当前限制
- 至少三个样例可以在不配置 API 的情况下重放
- 提交前运行 `python tools/review_pack.py`，把生成的清单作为本地核对依据

本文件是提交草稿，不会自动创建 Git commit，也不会自动推送远端。
