# 制造业企业数字化转型评价方法研究 · 代码仓库

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-83%20passed-brightgreen)](tests)

本科毕业论文《制造业企业数字化转型评价方法研究——基于改进熵权—TOPSIS 的动态评价模型》的配套代码。
论文正文不动，这里只把模型、数据和实验流程重写成可安装、可测试、可复现的 Python 包。

核心方法：**熵权法定权 → 五级门槛定阶段 → 阶段调节系数动态改权 → TOPSIS 打分 → 三方案对比与扰动敏感性分析**。

## 第一次看到这个仓库

这是「一篇本科毕业论文 + 一套可运行代码」的组合包。三种人各取所需：

- **只想看结论**：直接打开在线结果页 <https://starrob1n.github.io/digital-transformation-evaluation/>。9 家企业（6 家参考 + 3 家案例）的阶段、百分制得分、四维拆解、三方案对比、扰动分析都在里面，不用装任何东西。
- **想算自己所在的企业**：填 `企业验证数据模板.xlsx` 里「指标填写表」的 K 列（36 项指标，每项都有上下界与数据来源建议），然后 `dte verify --enterprise 你的表.xlsx`，输出这家企业的阶段、得分与维度短板。不填表想先看效果，用 `--sample` 生成一份示例数据。
- **想读方法或改算法**：`docs/算法说明.md` 讲每一步公式与实现取舍；`src/dte/model.py` 是纯 numpy、无 IO 的核心；`tests/test_golden.py` 锁着论文里的三组分数，改了算法如果数字动了，测试会立刻失败。

环境要求：Python 3.10+；依赖只有 numpy / pandas / openpyxl（`pip install -e .` 会自动装）；不需要 GUI、数据库或联网跑模型。

## 结果一览

模型在论文内置的 9 家样本（6 家参考企业 + 3 家案例企业）上的输出，与论文正文给出的结果完全一致：

| 企业 | 转型阶段 | 综合得分 | 技术基础 | 业务应用 | 组织管理 | 转型成效 | 优势维度 | 短板维度 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 企业A（汽车零部件·高阶转型） | L4 优化级 | 58.13 | 73.06 | 68.41 | 41.19 | 54.93 | 技术基础 | 组织管理 |
| 企业B（电子信息·中阶转型） | L3 整合级 | 32.97 | 44.89 | 22.00 | 41.21 | 29.60 | 技术基础 | 业务应用 |
| 企业C（传统制造·初阶转型） | L1 规划级 | 9.78 | 6.61 | 12.94 | 11.44 | 8.53 | 业务应用 | 技术基础 |

基础四维熵权：技术基础 0.2268 / 业务应用 0.2649 / 组织管理 0.1946 / 转型成效 0.3137。
这三组分数、四张结果表、以及扰动分析的区间宽度都被写进了 `tests/test_golden.py`，任何一次算法改动如果让数字动了，测试会立刻失败。

## 快速开始

需要 Python 3.10+（开发与 CI 覆盖 3.10–3.13）：

```bash
git clone https://github.com/StarRob1n/digital-transformation-evaluation.git
cd digital-transformation-evaluation

pip install -e .            # 安装 dte 命令；只想跑脚本可以不装，见「旧脚本入口」
dte reproduce --outdir 结果  # 一键生成模板、结果工作簿、JSON 与 Markdown 结果页
```

装包需要构建后端（setuptools），Python 3.12+ 的精简环境可能没有，pip 会自动从网络取；
不想联网或不想装包时，直接 `PYTHONPATH=src python -m dte reproduce --outdir 结果` 也能跑，
`scripts/` 下的脚本本来就把 `src` 加进了 `sys.path`。

第一次装不上或跑不动，先看这四条：

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `pip install -e .` 卡在构建 / 说没有 setuptools | 精简环境缺构建后端，pip 要去网上取 | 不想装包就 `PYTHONPATH=src python -m dte ...`，功能一样 |
| 控制台中文乱码或 `UnicodeEncodeError` | 旧版脚本按 GBK 打印 | 新版本已默认 UTF-8；老终端可先 `chcp 65001` |
| `verify` 报「还有 N 项指标没填」 | 空白表单 36 项必须填满 | 补齐，或先 `dte template --kind enterprise --sample` 看示例 |
| 自己的数字和论文对不上 | 改过数据或算法 | `python -m pytest tests/test_golden.py -q`，它会指出偏离了论文哪一项 |

`结果/` 目录里会出现：

```
评价数据模板.xlsx      论文侧六张表（指标体系 / 参考企业 / 案例企业 / 阶段阈值 / 调节系数 / 数据来源追踪）
企业验证数据模板.xlsx  企业侧五张表（企业只填「指标填写表」的 K 列）
模型结果.xlsx          四张表（评价结果汇总 / 维度权重 / 三方案对比 / 敏感性分析）
results.json           结构化结果，给网页和自动化消费
results.md             可直接贴进 README 或 Pages 的结果页
```

## 命令行

```
dte template  --kind paper|enterprise [--sample] [-o 文件]   生成数据模板
dte validate  [--data 模板] [--enterprise 表单] [--strict]
dte evaluate  [--data 模板] [-o 文件] [--json 文件] [--samples 500] [--seed 42] [--no-sensitivity]
dte verify    --enterprise 表单 [--name 名称] [--industry 行业] [-o 文件]
dte reproduce [--outdir 目录] [--samples 500] [--seed 42] [--no-sensitivity]
```

- `validate` 检查 C1–C9 九条业务约束（例如“没有设备联网就谈不上自动采集”“MES 不会比 ERP 铺得更开”），`--strict` 时存在违规返回退出码 1，可直接用在 CI 里。
- `template --kind enterprise` 生成的是**空白**填报表单；加 `--sample` 会用论文里那份示例数据预填「填写值」，方便演示与自测。
- `verify` 把企业填报的 36 项指标注入模型，与参考企业一起重新跑一遍全流程，输出含新企业的四张表。
- 所有命令默认 UTF-8 输出，不再依赖 Windows 控制台代码页。

## 旧脚本入口

论文附录里的六个脚本保留同名入口（答辩时按附录对照即可），内部只做一件事：转调 `dte` 命令。
把参数追加在后面即可覆盖默认输出路径。

| 论文附录脚本 | 现在的命令 | 输出 |
| --- | --- | --- |
| `01_生成评价数据模板.py` | `python scripts/01_生成评价数据模板.py` | `评价数据模板.xlsx` |
| `02_数据逻辑校验.py` | `python scripts/02_数据逻辑校验.py` | 终端报告 |
| `03_评价模型.py` | `python scripts/03_评价模型.py` | `模型结果.xlsx` |
| `enterprise/01_生成空白填报表单.py` | `python scripts/enterprise/01_生成空白填报表单.py` | `企业验证数据模板.xlsx` |
| `enterprise/02_数据逻辑校验.py` | `python scripts/enterprise/02_数据逻辑校验.py` | 终端报告 |
| `enterprise/03_运行企业验证.py` | `python scripts/enterprise/03_运行企业验证.py --name 某某制造` | `验证结果.xlsx` |

## 代码结构

```
src/dte/
  indicators.py   36 项指标、四个维度、五级阶段名称、阶段阈值、调节系数（由论文附录抽取）
  dataset.py      6 家参考企业 + 3 家案例企业的原始数据，以及「数据来源追踪」的依据文本
  model.py        标准化、熵权、阶段判定、动态权重、TOPSIS、单企业诊断（纯 numpy，无 IO）
  comparison.py   三方案对比：动态权重 / 传统熵权 / 等权重
  sensitivity.py  Top5 指标单点 ±10% 扰动 + 蒙特卡洛组合扰动
  validation.py   C1–C9 业务约束
  tables.py       九张工作表的行构造（只产出 list[dict]，不碰 Excel）
  excel.py        Excel 读写与样式（唯一依赖 openpyxl 的模块）
  report.py       终端报告渲染
  cli.py          argparse 子命令
scripts/          论文附录脚本的同名入口
tools/            一次性工具：抽取旧数据、golden 对拍、生成静态页
tests/            83 项测试：算法、数据契约、读写、CLI、校验、golden
```

分层原则：**模型层不打印、不读写文件**；表格层只管「行」，Excel 层只管「单元格」；因此模型可以在测试里直接调用，也可以被网页脚本复用。

## 方法要点

1. **标准化**：用指标的上下界做极差标准化，`x' = clip((x - lo) / (hi - lo), 0, 1)`，超出上下界截断；上下界退化时取 0.5。没有负向指标，方向全部为正向。
2. **熵权**：`p_ij = x_ij / Σx`，`e_j = -k Σ p ln p`（`k = 1/ln n`），冗余度 `d_j = 1 - e_j`，归一化得权重。
3. **阶段判定**：L2–L5 各有一组 5 项门槛（设备联网率、ERP 覆盖率、MES 部署率、数据分析应用率、数字化人才占比），**从高到低逐级要求全部达标**，都不过则为 L1。
4. **动态权重**：按阶段给四维权重加调节系数（每阶段四个系数之和为 0），压到 0.05 下限后重新归一化；指标级最终权重按「维度调整后权重 / 基础权重」等比放大。
5. **TOPSIS**：加权矩阵的正 / 负理想解取列最大 / 最小，贴近度 `C = d⁻ / (d⁺ + d⁻)`，乘 100 得百分制得分；分维度在同一维度子矩阵内重算理想解。
6. **敏感性**：Top5 指标各做 ±10% 单点扰动，再做 500 次随机组合扰动（默认 `seed=42`），报告均值、总体标准差与 95% 分位区间。

更细的推导与实现取舍见 [docs/算法说明.md](docs/算法说明.md)。

## 数据契约

`评价数据模板.xlsx` 六张表：指标体系（36×11）、参考企业数据（6×40）、案例企业数据（3×41，多一列短板维度）、阶段判定阈值（4×7）、权重调节系数（5×7）、数据来源追踪（324×7）。
`企业验证数据模板.xlsx` 五张表：指标填写表（36×12）、填写说明（9×2）、参考数据（6×40）、权重参数_阈值（4×7）、权重参数_调节（5×6）。

列名与列序和论文附录一致，`tests/test_data.py` 与 `tests/test_io.py` 守着这份契约。

## 复现与验证

```bash
pytest                                  # 83 项测试，含 golden 数值
dte evaluate -o /tmp/模型结果.xlsx       # 与论文交付的 模型结果.xlsx 逐格一致

# 企业侧：先生成带示例数据的表单，再把它当成企业填报结果跑一遍
dte template --kind enterprise --sample -o /tmp/示例填报.xlsx
dte verify --enterprise /tmp/示例填报.xlsx -o /tmp/验证结果.xlsx
```

`tools/compare_golden.py` 可以把任意两份结果工作簿按数值容差 1e-6 逐格比对，用于换环境后的回归。

## 与旧版脚本的差异（都是修 bug，不是改方法）

1. **数据来源追踪表错位**：旧版把案例企业的「短板维度」文本塞进了指标值那一行，导致 A/B/C 三家的 36 行整体错位一格。现在指标值与案例企业数据一一对应，依据文本也不再拼接「；取值 X」。
2. **不再崩溃于 GBK 控制台**：旧版打印 `▶` 会抛 `UnicodeEncodeError`，导致模型跑不完。现在统一 UTF-8，写不出的字符降级替换。
3. **去掉 tkinter 依赖**：旧版用弹窗提示成功、用弹窗询问企业名称，服务器和 CI 上无法运行；现在全部走命令行参数，默认输出与旧版一致。
4. **算法只留一份**：旧版在「评价模型」和「企业验证」里各复制了一套算法，改一处漏一处；现在共用 `dte.model`。
5. **补齐校验**：裸 `assert` 换成带信息的 `DataError`/`TemplateError`，入口捕获后返回退出码 2，并校验维度、长度、NaN 与调节系数之和。
6. **修两处文档笔误**：填写说明第 5 条「见 F/G 列」改为「见 G/H 列」（下界在 G、上界在 H），第 8 条的脚本名改成了真实存在的命令。
7. **企业侧模板改为空白表单**：旧交付文件里带了一家示例企业填好的 36 个值，容易被当成必填内容；现在默认空白，示例数据用 `--sample` 显式生成。

## 开发

```bash
pip install -e ".[dev]"
pytest -q
ruff check src tests
```

CI 覆盖 Python 3.10–3.13，跑测试 + `dte reproduce` 冒烟；Pages 工作流会把结果渲染成静态页。

## 引用与许可

论文与数据的主体内容属于作者本人；代码以 MIT 许可发布，见 [LICENSE](LICENSE)。
如果这份实现对你的研究有帮助，欢迎引用论文或直接给仓库点个 star。
