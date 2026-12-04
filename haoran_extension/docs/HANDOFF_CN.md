# Haoran 的 Extension 提交说明

**整理日期：2026 年 12 月 4 日。** 本包是你负责的 FF5＋2 Extension，包含代码、
输入快照、结果和最新两页 PPT。个人贡献反思单独提交。

## 文件怎么用

| 需求 | 文件位置 |
|---|---|
| 合并你的 PPT | `slides/Haoran_Extension_Submission.pptx` |
| 快速看两页 | `slides/Haoran_Extension_Submission.pdf` |
| 这版英文讲稿 | PPT 备注或 `slides/Speaker_Notes.md` |
| 正式结果 | `results/calendar_corrected/summary.csv` |
| 置信区间 | `results/calendar_corrected/paired_comparisons.csv` |
| 运行入口和方法 | 根目录 `README.md`、`run_data_robustness.py` |
| 详细技术背景（备查） | `docs/Extension_Report.pdf` |

课程要求的个人文字材料是 **不超过 250 词的 contribution reflection**。
报告是之前已完成的技术记录，保留用于核查；不需要另交一篇长研究论文。

## PPT 插入位置

按已完成的 17 页合稿（包含封面），你的正文在 **第 10 页**，Results 后、
Recommendation 前；附录在 **第 16 页**，Risk by Year 后、References 前。
原稿第 9 页旧 Extension 提案已移除。

你现在是 **1 页正文＋1 页附录**，讲稿也与此对应。正文讲两个新增因子、
配对净增量和置信区间；附录供追问时解释对照、压力测试和日历修正。

## 研究口径

你的实验使用 11.12 样例对应的 **K＝10 absolute-z rank-buffer** 规则，
当前小组主结果使用 **signed 5＋5** 规则。因此，这是独立的因子扩展对照实验：
FF5 与 FF5＋2 都在同一套 K＝10 规则下比较。不能拿这边的 FF5 数字直接
替换组员 5＋5 主回测的收益。

正式数字来自 `results/calendar_corrected/`，2019-01-02 至 2026-09-30：

- FF5 年化净 P&L／固定资本为 **3.0610%**，FF5＋2 为 **8.0953%**。
- 差值约 **＋5.03 个百分点／年**，95% 配对 bootstrap 区间为 **[−5.96, ＋15.97]**。
- 结论是点估计改善，区间跨零，尚不能证明 FF5＋2 更优。

年化为算术 P&L，不是复合年化收益；已扣交易和借券成本，融资另列情景。
修复前原始差值是 −5.58 个百分点，修复后是＋5.03，方向发生反转，
所以原始汇总结果、主对照逐日结果和修复记录也保留在包内。

## 运行方法

按根目录 README 建立 Python 3.12 环境并安装 requirements 后，在包根目录运行：

```bash
python -m pytest tests -q
python verify_results.py --compact
```

重跑修正后的实验：

```bash
python run_data_robustness.py --stage run --output results_reproduced
```

请用新的输出目录，以免覆盖已交付结果。数据已随包提供，数值计算不需要
登录 GitHub、连接行情 API 或找回组员原仓库；安装依赖时可能需要联网。

`src/factor_model.py` 负责因子和残差，`src/backtest.py` 负责选对、执行和账本，
`src/evaluation.py` 负责统计评价。本次精简包保持研究数值不变，删除可重建的大型残差、持仓和交易明细。保留全部正式逐日收益及复现所需的输入与代码。当前验证记录见 validation/github_package_checks.json；未重新估计所有模型或重新进行 bootstrap 抽样。

## 给 Ribo 的交接文字

Ribo，我把我这边的 FF5+2 extension 单独整理成一个包了，代码、数据、结果和
按最新总稿调整的两页 PPT 都在里面；个人贡献反思单独提交。正式结果看
results/calendar_corrected，运行方法在 README。正文放 Results 后、
Recommendation 前，附录放 References 前。这部分按 11.12 的 K=10 做因子对照，
和现在的 5+5 主结果区分开了。
