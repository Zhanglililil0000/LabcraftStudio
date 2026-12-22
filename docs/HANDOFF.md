# Labcraft Studio 开发交接

[首页](../README.md) · [使用指南](USAGE.md) · [IPF 适配规则](IPF_ADAPTER.md) · [后续计划](FIT_RESULTS_PLAN.md)

## 启动和验证

使用 Windows 和 Python 3.13。在源码根目录按 README 安装 requirements.txt，激活虚拟环境后执行下列命令。每个测试模块创建自己的 Qt 应用，按独立进程执行。测试使用临时项目，避免用实际实验目录进行删除、清理或数据写回测试。

```powershell
git status --short
python -m tests.test_voigt
python -m tests.test_fit
python -m tests.test_fit_sampling
python -m tests.test_global_fit
python -m tests.test_custom_fit
python -m tests.test_layer_tools
python -m tests.test_parameter_data
python -m tests.test_parameters
python -m tests.test_modalities
python -m tests.test_snr
python -m tests.test_workflow
python -m tests.test_app
python -m scripts.bench
python -m tests.test_theme
python -m scripts.bench_theme
git diff --check
```

无显示器时可在当前 PowerShell 会话设置 $env:QT_QPA_PLATFORM = 'offscreen'。图形外观和字体仍需在正常桌面检查。测试覆盖普通拟合、全局关联、多模型绘制与导出、缩略图、方案恢复和主程序操作。性能测试单独运行。

## 分析工作区

[技术设计](development/Analysis_Workspace_V2_Technical_Design.md) · [开发计划](development/Analysis_Workspace_V2_Development_Plan.md) · [验证记录](development/Analysis_Workspace_V2_Verification.md)

除原回归外，在独立进程运行下列模块。最后一项使用 Windows Qt 后端和临时项目，可选一个截图输出路径。测试时不要启动真实项目。

```powershell
python -m tests.test_assets
python -m tests.test_workspace_layout
python -m tests.test_plot_panels
python -m tests.test_images
python -m tests.test_markdown
python -m tests.test_workspace_recipe
python -m tests.test_asset_moves
python -m tests.test_workspace_export
python -m tests.test_workspace_flow
python -m scripts.bench_workspace
```

- workspace.py 只处理树和矩形。panels.py 管理活动面板、文档及控件生命周期。plot_panel.py 持有独立的 pyqtgraph 场景，主窗口的编辑器只绑定活动绘图。
- assets.py 分类和限制路径。image_panel.py、markdown_panel.py 负责视图。asset_moves.py 与 pairs.py 共用文件事务。遇到恢复冲突不要删除 pair.json。
- workspace_recipe.py 管理 workspace_version 1 和 2。只有包含参数表或参数图层的方案使用版本 2。不要混同项目版本 2。workspace_export.py 使用物理尺寸排版，沿用 plotting.py 的数值和绘图逻辑。

## 模块索引

| 模块 | 主要职责 |
| --- | --- |
| window.py、history.py | 主窗口、菜单、首选项、项目切换、撤回、退出 |
| catalog.py、recycle.py | SQLite、谱文件 UID、移动和项目回收站、方案文件及拟合记录 |
| browser.py、file_tree.py、metadata.py | 缩略图与预览、文件树、实验信息 |
| importer.py、spectra.py、processing.py | 数值读取、导入、异常点修复 |
| layer_tree.py、magnifier.py | 面板内图层分组与显隐、图表和图片的局部放大镜 |
| layers.py、canvas.py、plotting.py | 图层管理、交互画布与图片导出，残差区域与主图共享 X 轴 |
| legend.py、guides.py、palettes.py、recipes.py | 图例、辅助线、图内文字、颜色、绘图方案和退出确认 |
| snr.py | 基线法、信号区与噪声区、直方图和按列保存测量结果 |
| fit_models.py、models/ | 受版本控制的计算模型、参数定义和 IPF 原件 |
| parameter_data.py、parameter_table.py、parameter_actions.py | [拟合参数对比](development/Parameter_Comparison_Plan.md)。快照按整体替换，勿原地修改共享行。参数图层 ID 不参与光谱路径映射 |
| igor.py、global_fit.py | 普通系数表解析、全局数据集关联和共享参数 |
| custom_fit.py、formula_dialog.py | [自定义公式、参数归档和试算预览](CUSTOM_FITS.md) |
| fit_panel.py、fit_export.py | 新建、粘贴预览、记录管理、图层和 CSV 导出 |

## 存储与兼容

- 现行版本见[存储映射](development/P0.md)和[迁移指南](development/MIGRATION.md)。store_view.py 从 JSON 重建查询视图，storage.py 处理格式、指纹与替换，pairs.py 管理文件对，migration.py 仅处理 V1 升级。禁止把内存 SQL 视图或 index.sqlite 当作源数据修改。
- 单独执行 python -m tests.test_storage 和 python -m tests.test_robustness。有可信的旧源码目录时运行 python -B -m tests.test_transition <V1源码目录>。此测试会导入指定版本的 catalog.py，仅向临时项目写数据。
- 方案中的 links 存储 UUID，layers.fit 保留 ID 和参数快照。全局拟合在各成员中保存共享定义。缺失成员需人工核对，禁止按路径猜测。
- 原始采样分析使用 data()，画布和图形导出共用 plot_data()。拟合曲线按全局偏好在新 X 上求值，残差使用原始点及独立的 residual_x。残差不参与主图的辅助线及文字面板编号。
- 未来若变更数据库版本，同步更新版本检查，并测试现有项目备份、迁移、回滚和重开。

## GitHub 上传前

检查 git status --short --untracked-files=all 和 git diff --check。注意新增模块、两个 IPF、测试与文档均应纳入版本管理。本地环境、构建输出、项目数据库及实验数据留在仓库之外。模拟数据保存在 samples/。首次接手可从这四份样例建临时项目验证。不要依赖本机隐藏的备份目录。

## 主题与发布

- theme.py 管理统一主题和独立工具栏文字通知；窗口、浏览器、工作区与画布原位更新已存在的 Qt 项目。主题操作不能触发数据读取、拟合计算、项目写入或历史记录，也不得重建当前绘图方案。
- 标志统一使用 labcraft/branding/logo.svg；Windows 打包说明见 [packaging/README.md](../packaging/README.md)。版本号在 VERSION。
