## Labcraft Studio 0.35.0

- 浏览模式可用 Ctrl+R 设置单张光谱的 X/Y 范围。缩略图和重新打开的预览沿用该范围，分析绘图方案保持独立。
- 实验类型支持自由输入，新增 UV-VIS、NMR、FTIR、XPS、XRD 和 PL。选择 SFG 时自动显示偏振，其他类型可通过「添加字段」填写。
- 直接复制到项目的有效光谱会自动创建伴随文件。无法读取的文件会跳过，可在「文件 → 检查完整性与重建索引」查看详情。若提示可能为外部移动，请先核对原伴随文件。
- 修复文件在外部删除后，未保存的实验信息阻止切换、刷新或退出的问题。
- 工具栏新增「新建 Markdown」和分析模式的「保存绘图方案」。修复部分环境中语言菜单失效及 Windows 启动脚本换行问题。

### Windows x64

Use Setup.exe for a per-user installation or extract the entire portable ZIP before launching LabcraftStudio.exe. Both packages are unsigned. SHA256SUMS.txt contains the checksums.

Preview ranges now persist per spectrum, including thumbnails. Experiment types accept custom text and more presets. The app registers valid spectra copied into a project, reports unreadable files, and lets you discard pending edits when a file disappears. Toolbar shortcuts are available for creating Markdown notes and saving plot plans.

现有 Storage V2 项目无需迁移。Windows 安装包和便携版均未签名，便携版请完整解压后运行。
