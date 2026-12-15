# 为 Labcraft Studio 适配 Igor Pro 函数

[开发交接](HANDOFF.md) · [使用指南](USAGE.md) · [IPF 原件目录](../labcraft/models/)

本规则面向接手开发的 agent 和维护者。用户提交 IPF 后，由开发者阅读源码并实现受测试的 Python 模型。应用只读取内置源码供查阅。拟合优化由 Igor 完成，Labcraft 管理参数、重建曲线并导出。

## 1. 收到文件后先核对

1. 保留原文件字节、大小写、编码和函数名。确认哪些文件适合随仓库分发。不要把真实项目路径、账号或未脱敏实验日志放入测试。一个 IPF 可含多个函数，只适配本次指定的函数。
2. 查找函数声明、系数 wave、局部变量、循环起点和步长、返回表达式、辅助函数和 include。按实际执行表达式核对注释。检查复数运算、括号、频率单位、符号、相位参考、角度或弧度、HWHM 或 FWHM、归一化与基线。不要执行 IPF、Igor 命令或对粘贴文本使用 eval。
3. 记录参数表，逐项注明 K 索引、名称、单位、约束、全局或逐峰归属。判断模型能否给出复响应、单峰及背景。仅返回实强度且源码没有唯一复响应时禁用无法定义的输出。遇到缺失依赖时标明未核实的部分，不猜公式。
4. 建议收集一份普通系数表、带 LINKED 和 HELD 的全局日志，以及同组参数对应的 Igor 参考数组。缺少样例时可先完成有依据的适配与合成测试，明确尚未对照的输出。

## 2. 当前模型的基准

| Igor 函数 | 持久化 ID | 系数顺序 | 约定 |
| --- | --- | --- | --- |
| [sfg_lor](../labcraft/models/LorenzianFitting.ipf) | `sfg_lor@1` | K0、K1，随后每峰 A、ω₀、Γ | 有符号实振幅，2 + 3N |
| [sfg_lor_ChargedInterface](../labcraft/models/LorentzianFitting_ChargedInterface.ipf) | `sfg_lor_ChargedInterface@1` | K0、K1，随后每峰 A、ω₀、Γ、φ | φ 单位为度，2 + 4N |
| [sfg_voigt_int_MultiPeak](../labcraft/models/SFG_Voigt_int.ipf) | `sfg_voigt_int_MultiPeak@1` | K0、K1，随后每峰 A、ω₀、Γ、σ | 有限区间，2 + 4N |
| [sfg_voigt](../labcraft/models/SFG_Complex_Voigt.ipf) | `sfg_voigt@1` | K0、K1，随后每峰 A、ω₀、Γ、σ | Faddeeva，2 + 4N |

[Voigt 实现](../labcraft/voigt.py)使用原过程的 σ，文件头的 FWHM 转换已被注释。数值积分保留 do/while 的终点条件，强度与辅助函数的 Γ 符号差异见使用指南。Faddeeva 使用上半平面的 Weideman 有理逼近，负 σ 按原始条件回退。见[数值测试](../tests/test_voigt.py)。

两个洛伦兹模型的非共振项均为 K0 + i K1。逐峰项为 A exp(i φ π / 180) / (ω₀ − x − i Γ)，第一种模型取 φ = 0。Γ 为正半高半宽。第二份文件头部的相位说明与函数体有差异，计算遵循函数体。第一份原件文件名中的 Lorenzian 拼写按上传时保留。

总强度先将所有复数项相加再取模平方。单峰强度只取该项的模平方，通常不能直接相加得到总强度。总谱的残差为实验强度减去同一 X 点的拟合强度。显示倍率、偏移、导出重采样都不参与残差计算。

## 3. 实施顺序

| 位置 | 需要完成的工作 |
| --- | --- |
| [models/](../labcraft/models/) | 添加可分发的源码原件，使用唯一文件名。发布清单中必须包含引用的 IPF。 |
| [fit_models.py](../labcraft/fit_models.py) | 设置稳定的函数名@版本 ID，在 SOURCES、DESCRIPTIONS 注册。逐项检查 stride、parameters、peak_count、validate、response、derived、check。保留默认旧模型。 |
| [igor.py](../labcraft/igor.py) | ordinary_fit 按用户选定的模型校验 K0 起的连续系数。零误差、未报告误差、固定参数分别保存。保留原文与报告精度。 |
| [global_fit.py](../labcraft/global_fit.py) | 检查 global_model、parse_global、projection。核对每段 Function 与系数行函数名，按显式 LINKED 解析共享来源。保留统计量。 |
| [fit_panel.py](../labcraft/fit_panel.py) | 检查函数库、model_picker、ParameterDialog 的手动输入、模型切换、粘贴预览、数据集映射、FitPanel 的参数表、峰位提示与输出选择。 |
| [catalog.py](../labcraft/catalog.py) | 确认普通记录及全局各数据集保存正确的 model、X/Y 列、数据摘要和稳定 UID。组内共享参数只存一份。 |
| [canvas.py](../labcraft/canvas.py)、[layers.py](../labcraft/layers.py)、[plotting.py](../labcraft/plotting.py) | 通过已有图层路径重建数据，保留颜色、排序、可见性、残差比较和图片导出。 |
| [fit_export.py](../labcraft/fit_export.py)、[recipes.py](../labcraft/recipes.py) | CSV 与画布共用 response。检查原始点、升序和降序网格、单峰选择、旧方案读取、参数快照和项目重开。 |

### 容易遗漏的边界

- 现有 stride 对基础洛伦兹模型返回 3，对其余已注册模型返回 4，response 默认使用洛伦兹分母。只注册名称会使新函数误用旧模型。逐个检查模型分支，未知版本应给出明确错误。
- 目前四种模型均有两个非共振系数，峰中心位于每组第二项。新模型如有额外全局项、不等长峰组或不同中心位置，应先在模型层定义索引及输出能力，再让界面读取。不要把新的偏移量散落在 UI 中。手动切换函数时只迁移含义和单位一致的字段。
- component 为 None 时取总谱，0 取背景，1 起取对应峰。保持已保存方案中的编号含义。仅总强度允许显示残差。
- 普通表没有函数名，仅凭系数数量无法判断模型。例如 14 个系数可对应三峰或四峰。全局日志目前仅支持各数据集使用同一函数，混用时明确提示。局部行首编号、K 标签和 LINKED 目标要分别解析，不能用同名或相等数值推断共享。
- 公式、单位、符号或系数含义变化时保留旧实现并新增版本。当前函数选择和全局识别按 @ 前名称匹配，同名多版本须显式指定新建默认版本及历史版本读取策略，不能依赖字典顺序。
- 预览取消不写库。不要改动原始 CSV。新增数学依赖时同步 requirements.txt，验证干净环境可导入。新模型通常不需要改数据库版本。

## 4. 最低验收

- [ ] 手动新建单峰和多峰，切换函数后参数值及误差未错位。普通拟合缺项、重复编号、非法宽度或非有限数值被拦截。
- [ ] 用不同数值的两个峰检查步长与相位。验证固定参数、负振幅、科学计数法、零误差与缺失误差。
- [ ] 全局拟合覆盖同 CSV 不同列和不同 CSV、局部参数、共享参数、共享且固定、悬空引用、错误函数名。取消或失败不留下部分记录。
- [ ] 对每个输出用独立表达式或参考数组验证。不要用被测 response 生成自己的期望值。检验单峰、背景、总谱、残差及 CSV。比较 Igor 数组时记录有效数字、绝对和相对容差及最大差异。
- [ ] 保存后重开项目，加载含旧模型和新模型的绘图方案。删除记录后，已有图层快照仍可绘制。
- [ ] 运行 [回归命令](HANDOFF.md)，同步函数表、使用指南、更新记录。交付时说明验证依据和未覆盖情况。

### 可直接复算的符号测试

取 K0 = K1 = 0，A = 4，ω₀ = x = 3000，Γ = 2。普通模型的复响应应为 +2i。带相位模型在 φ = +90° 时应为 −2，φ = −90° 时应为 +2，三者强度均为 4。再令 K0 = 1，后两者强度应分别为 1 和 9。这组检查能发现只比总强度时容易遗漏的相位符号错误。

## 5. 交给下一位 agent 的请求模板

> 请按 AGENTS.md 和 docs/IPF_ADAPTER.md 适配附件中的函数。核对源码中的参数索引、单位、复数符号和返回值，接入现有普通与全局拟合、图层、导出及方案保存。保留旧函数与已有项目兼容性。补充测试并说明哪些结果经过 Igor 参考数据核对。
