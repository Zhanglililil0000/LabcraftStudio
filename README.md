# Labcraft Studio

**Manage · View · Plot**　|　Windows · Python 3.13 · v0.32

Labcraft Studio 是面向 SFG 光谱实验的桌面数据管理与绘图工具。每个项目保留磁盘上的目录结构和文件名，实验信息与绘图方案随项目一起保存。

![Labcraft Studio 双轴光谱对比、图例和图内标注](docs/images/preview.png)

## 主要功能

- **管理**　按文件夹组织数据，记录偏振、样品、实验日期和条件，支持搜索、批量编辑、备份与项目回收站。
- **浏览**　预览 TXT、CSV、DAT、ASC 和 TSV 数值数据。支持缩略图、曲线、数据表及外部数据转 CSV。
- **绘图**　叠加光谱或共享坐标轴并排对比，支持双 Y 轴、图层色系、辅助线、图例和文字。绘图方案可以分组保存，支持 PNG、SVG 导出。
- **异常点修复**　按选区检测高低异常值，支持手动点选和前后对比。确认写回会修改项目中的数据文件，建议先创建备份。

## 启动

在 Windows 上安装 Python 3.13，在源码根目录打开 PowerShell。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

安装依赖后可直接双击 `run.bat`。启动脚本优先使用项目的 `.venv`，其次使用本机预设的 Anaconda py313 环境，最后使用 PATH 中的 Python。

首次试用可在源码目录之外新建一个空文件夹，按 Ctrl+N 创建项目，再用 Ctrl+I 导入 [samples](samples/) 中的模拟光谱。按 Ctrl+O 可重新打开项目中的 `project.labcraft`。

## 开发与文档

| 位置 | 内容 |
| --- | --- |
| [labcraft/](labcraft/) | 桌面应用代码，根目录 main.py 为启动入口 |
| [tests/](tests/) | 桌面功能回归测试 |
| [scripts/](scripts/) | 性能测试与模拟光谱生成工具 |
| [使用指南](docs/USAGE.md) | 界面操作、文件管理、绘图和修复 |
| [开发交接](docs/HANDOFF.md) | 模块职责、存储格式与下一阶段的 Igor 结果管理 |
| [路线图](docs/ROADMAP.md) · [开发日志](docs/DEVLOG.md) · [更新记录](CHANGELOG.md) | 版本演进及待办 |

在根目录使用已安装依赖的 Python 运行以下命令。

```powershell
python -m tests.test_app
python -m scripts.bench
```

当前版本尚未实现 Igor 拟合结果导入。后续计划整理与展示 Igor 已输出的参数和结果，拟合计算仍由 Igor 完成。
