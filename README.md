# Labcraft Studio · Analysis Workspace V2

![Labcraft Studio logo](labcraft/branding/logo.svg)

**Windows x64 用户：** 在 [GitHub Releases](https://github.com/Zhanglililil0000/LabcraftStudio/releases) 下载正式安装包或便携 ZIP。便携版需完整解压后启动 LabcraftStudio.exe，无需安装 Python。源码开发方式见下文。

分析模式支持多张独立光谱图、结构图和 Markdown 笔记混排。点击「工作区布局」调整行列，拖动面板分隔线，按 Ctrl+Shift+E 导出组合图。已有 Storage V2 项目直接打开，原单图方案仍可使用。

[工作区操作](docs/USAGE.md#多面板分析工作区) · [阶段验证与限制](docs/development/Analysis_Workspace_V2_Verification.md)

![同一光谱的完整波段与局部放大，配合 SVG 和 Markdown 笔记](docs/images/workspace.png)

[迁移指南](docs/development/MIGRATION.md) · [存储映射](docs/development/P0.md) · [验证记录](docs/development/P7.md)

旧项目确认升级后会自动清理被替代的旧管理文件，不保留旧版备份。未确认时不会开始迁移。

面向 SFG、SHG、Raman、IR-AS 和时间序列实验的 Windows 桌面工具。用项目目录管理原始数据和实验信息，在同一张图上比较光谱与 Igor Pro 拟合结果，也可以直接从光谱计算信噪比。

[安装](#安装与启动) · [示例练习](#从一份光谱开始) · [完整操作指南](docs/USAGE.md) · [更新记录](CHANGELOG.md)

![示例光谱与洛伦兹模型叠加，主图上方显示残差，右侧为参数表和图层](docs/images/fit.png)

## 安装与启动

在 Windows 安装 Python 3.13，下载并解压项目源码。在包含 `main.py` 的目录打开 PowerShell，首次运行以下命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

以后双击 `run.bat` 即可启动。脚本按顺序检查 `LABCRAFT_PYTHON` 指定的解释器、项目中的 `.venv` 和 `venv`、已激活的环境、系统 Python 和自动发现的 Conda 环境。启动脚本要求 Python 3.12 或更高版本，并检查能否导入全部四项依赖。推荐使用 Python 3.13。自动发现 Conda 环境时，优先检查名称包含 `labcraft` 或 `py313` 的环境。

在 PowerShell 中可用 `$env:LABCRAFT_PYTHON = (Get-Command python.exe).Source` 指定当前解释器。设置 `$env:LABCRAFT_DRY_RUN = '1'` 后运行 `.\run.bat` 可只查看选中的路径。用 `Remove-Item Env:LABCRAFT_DRY_RUN` 恢复正常启动。自动化运行时可设置 `LABCRAFT_NO_PAUSE=1` 跳过出错后的按键等待。

下面的练习只用仓库自带的模拟光谱，无需安装 Igor Pro。

## 从一份光谱开始

### 1. 创建项目并导入数据

1. 按 **Ctrl+N**，在源码目录外选一个空文件夹，填写项目名称并保存。
2. 在左侧选中目标目录，按 **Ctrl+I** 导入 [SFG_0.csv](samples/SFG_0.csv)。勾选 **写入列名**，保留 `Wavenumber`、`SSP` 和 `PPP`。默认导入只写数值，若已按默认值导入，下面用第 1 列作 X、第 2 列作 Y。
3. 在浏览模式单击文件夹查看缩略图，单击文件查看曲线和数据表。在「实验信息」中记录样品、偏振和实验条件。

已有数据目录也可以直接用 **Ctrl+N** 建立索引。批量导入外部目录用 **Ctrl+Shift+I**，支持 CSV、TXT、DAT、ASC 和 TSV。

### 2. 绘制并比较光谱

切换到左上角的「分析」模式，双击光谱文件或按 **Ctrl+D** 添加图层。在右下角「图层」中展开「数据与变换」，确认 X 为 `Wavenumber`、Y 为 `SSP`。主峰应出现在 **2920 cm⁻¹** 附近。

- **比较偏振**　再次添加同一文件，把新图层的 Y 改为 `PPP`。可分别设置颜色、线型、倍率、偏移和左右 Y 轴。
- **调整范围**　按 **Ctrl+R** 输入范围，按 **Home** 恢复自动范围。在「绘图 → 绘图区字号」调整标题、刻度和图例字号。
- **定位源数据**　双击图层跳转到对应光谱的实验信息。在图层列表按 **Delete** 仅移除图层，源文件保留。

### 3. 用基线法测量信噪比

在左侧选中 `SFG_0.csv`，打开右侧「信噪比」，核对 Y 为 `SSP`，点击 **基线法 · 选择区间**。拖动色块或输入下表的边界。

| 设置 | 示例值 | 选择依据 |
| --- | --- | --- |
| 基线与峰方向 | 常数基线、正峰 | 用噪声区均值作为基线 |
| 信号区（蓝色） | 2890–2950 cm⁻¹ | 包含目标峰顶 |
| 噪声区 1（橙色） | 3050–3100 cm⁻¹ | 选无明显峰的区间 |
| 噪声区 2 | 关闭 | 需要时可再选一段无峰区 |

![基线法示例，蓝色区域包含峰顶，橙色区域选取右侧基线，下方为噪声分布](docs/images/snr.png)

**预期 SNR ≈ 143.393**。扣除基线后的峰高约为 0.996025，除以 51 个噪声点的样本标准差约 0.006946，得到线性比值。点击「保存当前列结果」将结果关联到这份光谱的 X/Y 列。

换用实验数据时请重新选区。初始区间不会自动避开峰。若基线有斜率，可在峰两侧分别选无峰区并使用线性基线。计算无需拟合。

### 4. 叠加模型曲线并检查残差

保留 SSP 图层，隐藏 PPP 图层。选中同一份光谱，在「拟合结果 → 粘贴 Igor」选择 **Lorentzian（`sfg_lor`）**，粘贴以下五行。它们是生成示例谱的模型参数，方便检查绘图效果。

```text
K0 = 0
K1 = 0
K2 = 10
K3 = 2920
K4 = 10
```

1. 将记录命名为 `Lorentzian`，核对 X/Y 列与 SSP 图层一致并保存。K0、K1 为非共振实部和虚部，K2–K4 依次为振幅、峰中心和半高半宽。
2. 选择「拟合强度」和「总谱」，点击 **添加到图层**。选中新增的拟合图层，勾选 **显示残差**。主图上方显示原始数据减去模型值，颜色与拟合曲线一致。
3. 同一光谱可以保存多套参数。逐套添加总谱强度后，可叠加残差或按相同纵轴尺度分行比较。若要查看单峰，切换到指定峰，再选择强度、实部或虚部。

只有总谱强度支持残差。单峰强度不含峰间及背景干涉项，各峰强度之和通常不等于总强度。

### 5. 保存或导出

| 想保留的内容 | 操作 | 下次如何使用 |
| --- | --- | --- |
| 可继续编辑的绘图 | **Ctrl+S** 保存，**Ctrl+Shift+S** 另存为 | 双击左侧绘图方案，或按 **Ctrl+L** 加载 |
| 报告用图片 | **Ctrl+E** 导出 PNG 或 SVG | 只输出可见图层，导出后仍需单独保存方案 |
| 拟合曲线的数值 | 「拟合结果 → 导出」勾选强度、实部、虚部 | 沿用原始采样点，或指定范围与点数或步长，保存为 CSV |

下次启动按 **Ctrl+O** 选择根目录中的 `打开项目.labcraft`，或按 **Ctrl+Shift+O** 选择项目文件夹。缺失的入口文件会在打开项目后自动补建。**移动单条光谱时同步移动同名的 .labmeta.json**。可在资源管理器中移动整个数据目录，再按 F5。完整复制项目时请保留 .labcraft、PlotPlans 和 .trash。异常点修复会修改数据，建议先创建实验备份。

## Raman 光谱与 CSV 表头

1. 选中文件，在「实验信息」将数据类型改为 **Raman**。选择 HV、VH、HH 或 VV，填写激发波长（如 532，单位 nm）和激光重复频率（如 1 kHz）。
2. 在分析模式添加图层，展开「数据与变换」，选好 X 列。若 X 是散射波长，点击「横坐标变换」，选择「波长 (nm) → 拉曼位移 (cm⁻¹)」并核对激发波长。若 X 已经是拉曼位移，保留「原始列」。
3. 右键项目里的 CSV，选择「编辑 CSV 表头」，双击右栏修改列名并保存。确认后会写回项目内的文件，可按 **Ctrl+Z** 撤回。

[详细说明与换算示例](docs/USAGE.md#数据类型与横坐标变换)

## 使用自己的 Igor Pro 结果

拟合优化在 Igor Pro 中完成。Labcraft Studio 管理参数和误差，并按已适配的模型重建曲线。可在「编辑 → 拟合函数库」查看公式与源码。

| 来源 | 如何录入 |
| --- | --- |
| 手动录入 | 点击「新建」，选择函数、数据列和峰数，填写参数，误差可留空 |
| 普通拟合 | 从 `Coefficient values` 开始复制系数和标准误差，粘贴后核对函数 |
| 全局拟合 | 从 `Global fit results` 开始复制完整日志，逐一映射数据集到文件和 X/Y 列，检查 `HELD` 固定参数与 `LINKED` 共享来源 |

| Voigt 模型 | Igor 函数名 | 算法 |
| --- | --- | --- |
| Voigt | `sfg_voigt_int_MultiPeak` | 有限区间数值卷积 |
| Faddeeva | `sfg_voigt` | 复误差函数 |

两个 Voigt 模型均从 K2 起按每峰 **振幅、中心、洛伦兹半高半宽 Γ、高斯标准差 σ** 排列。第一个峰的 K5 是 σ。粘贴普通结果时请按 Igor 函数名选择，两个模型的系数个数相同。

普通模型 `sfg_lor` 每峰 3 个参数。`sfg_lor_ChargedInterface` 每峰多一个相位（度）。两者的系数总数可能相同，请按 Igor 函数名选择。全局日志目前要求各数据集使用同一函数。

点击记录旁的「⋯」重命名或删除。**全局拟合按整组删除，无法撤回**。已保存的绘图方案保留参数快照。

## 更多文档

- [完整操作指南](docs/USAGE.md)涵盖批量编辑、筛选、回收站、异常点修复、图例与标注。
- [开发交接](docs/HANDOFF.md)介绍 [应用模块](labcraft/)、[回归测试](tests/) 和 [示例生成与性能测试](scripts/)。
- [IPF 适配规则](docs/IPF_ADAPTER.md)说明如何从函数源码核对公式、接入模型并验证兼容性。程序不会直接执行任意 IPF。
- [拟合结果设计](docs/FIT_RESULTS_PLAN.md) · [开发路线](docs/ROADMAP.md) · [开发日志](docs/DEVLOG.md) · [许可证](LICENSE)
