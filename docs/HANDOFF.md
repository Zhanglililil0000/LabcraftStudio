# Labcraft Studio 开发交接

[首页](../README.md) · [使用指南](USAGE.md) · [IPF 适配规则](IPF_ADAPTER.md) · [后续计划](FIT_RESULTS_PLAN.md)

## 启动和验证

使用 Windows 和 Python 3.13。在源码根目录按 [README](../README.md#安装与启动) 安装依赖。以下命令使用项目虚拟环境，每个测试模块在独立进程中运行，避免 Qt 应用和首选项相互干扰。写入、迁移、删除和恢复操作只用临时项目验证。

```powershell
git status --short --branch
$python = '.\.venv\Scripts\python.exe'
$env:PYTHONUTF8 = '1'
& $python --version
foreach ($test in Get-ChildItem -Path tests/test_*.py -File) {
    if ($test.BaseName -eq 'test_transition') { continue }
    $module = "tests.$($test.BaseName)"
    Write-Host $module
    & $python -B -m $module
    if ($LASTEXITCODE -ne 0) { throw "$module 失败" }
}
git diff --check
```

循环会自动包含新增的 `test_*.py`，V1 迁移单独执行，见[存储与兼容](#存储与兼容)。单独复现某个模块时可运行 `& $python -B -m tests.test_plot_export`。同时检查 Qt 回调输出中的异常堆栈。无显示器时可在当前 PowerShell 会话设置 `$env:QT_QPA_PLATFORM = 'offscreen'`，字体、拖动与高分屏显示仍需在实际桌面核对。

性能测试依次单独运行，避免其他回归进程影响耗时。`bench_workspace` 使用 Windows 和临时项目，可追加截图输出路径。

```powershell
& $python -m scripts.bench
& $python -m scripts.bench_theme
& $python -m scripts.bench_workspace
```

## 分析工作区

[技术设计](development/Analysis_Workspace_V2_Technical_Design.md) · [开发计划](development/Analysis_Workspace_V2_Development_Plan.md) · [验证记录](development/Analysis_Workspace_V2_Verification.md)

- workspace.py 只处理树和矩形。panels.py 管理活动面板、文档及控件生命周期。plot_panel.py 持有独立的 pyqtgraph 场景，主窗口的编辑器只绑定活动绘图。
- assets.py 分类和限制路径。image_panel.py、markdown_panel.py 负责视图。asset_moves.py 与 pairs.py 共用文件事务。遇到恢复冲突不要删除 pair.json。
- workspace_recipe.py 管理 workspace_version 1 和 2。只有包含参数表或参数图层的方案使用版本 2。不要混同项目版本 2。workspace_export.py 使用物理尺寸排版，沿用 plotting.py 的数值和绘图逻辑。

### 绘图设置与导出

| 修改位置 | 维护要点 | 重点回归模块（前缀 `tests.`） |
| --- | --- | --- |
| plot_template.py、recipes.py | `GROUPS` 定义可选项。模板以 JSON 存在本机 QSettings 的 `plot/templates`。应用前验证候选配置。仅覆盖 `_keys` 中的字段，选中但缺值时恢复默认，旧模板缺少 `_keys` 时应用全部组。 | test_plot_tools、test_ui_language |
| layer_tree.py、layers.py | 重命名只改当前图层的 `name`。自选图例需包含 `layer` 字段。图层分组和隐藏不影响源文件或拟合快照。 | test_layer_tools、test_plot_tools |
| canvas.py、history.py | 双轴叠加只改范围时复用 ViewBox，按各自的原始数组重新筛选。撤回前核对当前面板、图层和配置。修改轴归属、图例或字号后检查右轴和残差联动。 | test_dual_ranges、test_dual_edits、test_fit_sampling |
| guides.py、plotting.py | 坐标值保留精度，显示用 `guide_text()`。手动位置保存为 0–1 的 `label_position`。自动位置由 `guide_layout()` 按各子图尺寸计算，不写回方案。 | test_guide_controls、test_app |
| layers.py、canvas.py、plotting.py | `cfg.spacing` 以 pt 保存，缺项表示自动，0 表示零间距。画布按逻辑 DPI 换算，轴标签测量后再通过定时器调整布局。 | test_plot_spacing、test_plot_panels |
| plotting.py、workspace_export.py | 两种导出共用 `export()`。单图取活动面板尺寸，组合图另传版面宽高比。首次绘制前需更新自动轴范围，避免读到初始的 0–1。 | test_plot_export、test_workspace_export、test_workspace_flow |

`visible_points()` 按闭区间保留采样点，范围外的位置用 NaN 断线。左右 Y 轴独立筛选，残差仅按 X 筛选。不要把显示筛选结果写回源数组、拟合记录或参数表。检查 PNG 与 SVG 时同时核对边界点、断线、误差棒和辅助线标签。

## 模块索引

| 模块 | 主要职责 |
| --- | --- |
| window.py、history.py | 主窗口、菜单、首选项、项目切换、撤回、退出 |
| catalog.py、recycle.py | 光谱身份、移动和项目回收站、方案文件及拟合记录 |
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
- 常规回归包含 `test_storage` 和 `test_robustness`。迁移测试会执行指定目录的 `labcraft/catalog.py`，只使用可信的 V1 源码。可在包含完整历史的仓库中按下列命令提取旧模块，测试只向临时项目写数据。

```powershell
$v1 = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
git archive --format=zip --output="$v1/catalog.zip" e4103c0c42b7c723a95e5897344d4c72b6b73072 labcraft/catalog.py
if ($LASTEXITCODE -ne 0) { throw '未能提取 V1 模块' }
Expand-Archive -LiteralPath "$v1/catalog.zip" -DestinationPath $v1.FullName
& $python -B -m tests.test_transition $v1.FullName
```

- 方案中的 links 存储 UUID，layers.fit 保留 ID 和参数快照。全局拟合在各成员中保存共享定义。缺失成员需人工核对，禁止按路径猜测。
- 原始采样分析使用 data()，画布和图形导出共用 plot_data()。拟合曲线按全局偏好在新 X 上求值，残差使用原始点及独立的 residual_x。残差不参与主图的辅助线及文字面板编号。
- 未来若变更数据库版本，同步更新版本检查，并测试现有项目备份、迁移、回滚和重开。

## GitHub 上传前

测试结束后执行 `git status --short --untracked-files=all` 和 `git diff --check`。按文件暂存改动，再用 `git diff --cached --stat` 和 `git diff --cached --check` 复核。新增模块、测试与文档应一同提交。本地环境、构建输出、原始日志、私有依赖及实验项目留在仓库之外。模拟光谱见 `samples/`。

## 主题与发布

- theme.py 管理统一主题和独立工具栏文字通知；窗口、浏览器、工作区与画布原位更新已存在的 Qt 项目。主题操作不能触发数据读取、拟合计算、项目写入或历史记录，也不得重建当前绘图方案。
- 标志统一使用 labcraft/branding/logo.svg。Windows 打包说明见 [packaging/README.md](../packaging/README.md)。向 main 推送包含 `VERSION` 的变更会触发 [Windows 发布工作流](../.github/workflows/windows-release.yml)。日常开发记录放在 CHANGELOG 的未发布部分。
