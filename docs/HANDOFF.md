# Labcraft Studio 开发交接 · v0.32

## 下一窗口从这里开始

项目目录 `D:\project\LabcraftStudio`，Windows，指定环境 `D:\Anaconda\envs\py313`。现有项目浏览、绘图、整理和异常点修复已可使用。v0.30 拆分模块，v0.31 增加绘图边框和图层配色，v0.32 增加标题、图例说明和图内文字。尚未开发 Igor 结果导入，也没有经过确认的 Igor 原始样例。**Igor 负责拟合，Labcraft 负责整理和呈现已有结果。** 不开发优化器、拟合函数、重新拟合或由参数推算缺失曲线。

先检查工作区和最近提交，再核对用户提供的实际 Igor 输出。不要根据文件扩展名猜测内容。优先用一份真实输出跑通「解析预览 → 确认关联光谱 → 保存 → 重开查看」。其余格式等拿到对应样例再支持。沿用浅色界面、左侧文件树、浏览与分析切换及右侧功能选项卡。

## 本地开发和恢复

根目录 main.py 负责启动，应用模块均位于 labcraft/。文档与截图在 docs/，模拟光谱在 samples/。以下为原工作站示例，GitHub 克隆后使用普通 Git 命令与自己的 Python 环境。

在项目根目录运行 PowerShell。双击 run.bat 也可启动。测试使用临时项目和样本，不要用真实数据调试写回、删除或迁移。

```powershell
Set-Location -LiteralPath 'D:\project\LabcraftStudio'
$py = 'D:\Anaconda\envs\py313\python.exe'
$env:PATH = "D:\Anaconda\envs\py313\Library\bin;$env:PATH"
$env:MPLCONFIGDIR = "$PWD\.mpl"
git --git-dir=.history --work-tree=. status --short
git --git-dir=.history log -3 --oneline
& $py -X utf8 -m tests.test_app
& $py -X utf8 -m scripts.bench
& $py -X utf8 main.py
```

本机普通 .git 没有提交，直接 git status 会把源码列为未跟踪。现有版本历史在 .history，勿重新初始化。每个阶段更新文档，测试后用下列命令提交，仅暂存本轮改动。.local/Labcraft.bundle 包含所有已提交的 Git 历史，可用 git clone .local/Labcraft.bundle 新目录名 恢复到新目录。克隆后的副本使用普通 Git。不要覆盖当前项目。

```powershell
git --git-dir=.history --work-tree=. add -- README.md  # 示例，按实际文件替换
git --git-dir=.history --work-tree=. diff --cached --check
git --git-dir=.history --work-tree=. commit -m "版本及修改说明"
git --git-dir=.history bundle create .local/Labcraft.bundle --all
git --git-dir=.history bundle verify .local/Labcraft.bundle
```

本机验证环境为 Python 3.13.18、PySide6 6.12.0、PyQtGraph 0.14.0、NumPy 2.5.4、Matplotlib 3.11.2。labcraft/__init__.py 启动时把本地 .local/vendor 追加到模块路径，当前 PyQtGraph 来自这里。vendor 不在 Git 中，换机器先按 requirements.txt 安装依赖。tests/test_app.py 的 --preview 会更新截图。scripts/bench.py 是临时项目性能抽查，不代表真实实验文件的耗时。

## 代码入口

下表应用模块均相对于 labcraft/。

| 文件 | 职责与扩展位置 |
| --- | --- |
| window.py | Window 组装各功能模块、菜单、项目打开及切换、目录监听、导入和刷新。各界面混入类共享 Window 实例状态。 |
| catalog.py | Catalog 管理 project.labcraft、目录扫描、实验信息、移动及方案关联。磁盘文件与数据库相对路径同步。 |
| file_tree.py、browser.py | FileTree 拖放。Browsing 处理模式、文件预览、缩略图与右键菜单。 |
| metadata.py | ExperimentInfo 负责实验字段选择、延迟保存和切换前提交。不要将多次拟合结果塞进单份实验备注。 |
| importer.py、spectra.py | 矩形数值文本转 CSV、数值读取与缩略图。解析器可能跳过说明行，不适合保存 Igor 日志。 |
| layers.py、canvas.py | Layers.workspace 创建右侧选项卡。PlotCanvas.data 汇总可见曲线，draw 负责画布与双轴。 |
| palettes.py | 色系选择与按图层顺序取色，Layers.choose_palette 应用颜色。 |
| plotting.py、legend.py、guides.py | 曲线变换、共享轴和导出，图例、辅助线与文本标注。显示倍率和偏移不属于拟合参数。 |
| recipes.py | Recipes.save/load 保存或恢复绘图方案及数据引用。方案 JSON 是显示配置，删除或改名不应改变拟合结果。 |
| processing.py、history.py、recycle.py | 备份和选区修复、撤回和首选项、项目回收站。新增结果操作需单独考虑撤回和清理。 |
| ../tests/test_app.py、../scripts/bench.py、../samples/ | 界面回归、性能抽查、模拟光谱。samples 里没有 Igor 实测拟合日志。 |

## 持久化边界

- 项目根目录的 project.labcraft 是 SQLite，当前 PRAGMA user_version 为 1。Catalog 初始化会拒绝其他版本。若升级，须同步修改版本检查，先在旧项目副本测试迁移、失败回滚和重开。v0.30 没有改变数据格式。
- project 保存项目 ID 与资料，notes 按相对路径存实验信息。cat.files 中的 id 是相对路径，文件移动后会变。Catalog.identities(keys) 会创建或查询 links 中的 UID，recipe_paths 可查当前路径。前者有写入行为，预览阶段不要调用。
- 软件内移动通过 Catalog.relocate 更新关联。外部改名、覆盖同名文件、原位修复和永久清理都可能使历史结果与现有光谱不再一致。建议结果保留导入时的路径、列名和内容摘要。失联或内容变化时提示用户，勿按同名自动重绑。
- 绘图方案保存在项目的绘图方案目录及子目录。导入结果应独立于方案。数据备份当前复制文件和实验信息，不自动继承拟合历史。回收站永久删除会移除相应 links，未来应明确独立结果的保留策略。

## Igor 阶段建议，待样例核对

1. 收集一份单曲线、一份多数据集全局拟合的原始输出，最好附对应光谱及期望表格。核对来源是历史窗口复制文本、导出表格还是其他格式。记录编码、分隔符、软件版本和模型参数含义。不要假定所有输出都具有相同字段。
2. 首先实现可独立测试的解析器。保留原文和未识别行，解析失败显示行号与原因。不要执行 Igor 命令。预览取消不写库，不更改实验文件。
3. 建议按一次拟合、关联数据集、参数及其作用范围组织。允许同一光谱多个版本、多个数据集共享参数。区分参数标识、物理名称、值、误差、单位、固定状态及共享关系。保留有效数字与科学计数法。若出现 *HELD*，保留固定标记，区分误差缺失、报告值零与固定状态。不要把 K0 等编号硬编码成某个物理量。
4. 若源文件提供，逐项保留 V_chisq、V_npnts、V_numNaNs、V_numINFs、迭代次数、收敛信息、函数名及数据集路径。不要自行将原始卡方解释为约化卡方，也不要补造未报告的参数误差。
5. 建议右侧增加“拟合结果”选项卡，先做记录切换、参数表和原文核对。全局拟合要区分共享与各数据集独有参数。只在 Igor 实际提供拟合曲线或残差时才将这些数据作为可选图层。
6. 最小验收包括固定与自由参数、负数及科学计数、局部与共享参数、缺失或未知字段、重复导入、取消无写入、项目搬迁、移动后重开及原文件内容不变。现有 test_app.py 继续全量运行。
