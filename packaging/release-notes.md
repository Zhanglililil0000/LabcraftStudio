## Labcraft Studio 0.37.0

- 在项目树多选光谱，右键「对比拟合参数…」，即可在分栏里查看参数表、调整峰序、导出 CSV，或按偏振等字段绘制带误差棒的趋势图。表格和图层共享快照，源记录缺失时保留旧值。
- 在「编辑 → 首选项 → 绘图」设置拟合曲线采样密度。默认 5 倍，可选择原始点、2 倍、10 倍或自定义点数。画布与图形导出同步，残差仍使用原始点。
- 图层文件夹可一键显示或隐藏整组曲线和残差。浏览与分析工具栏新增局部放大镜，用滚轮调整倍率，缩到最小后继续向下滚动即可退出。
- 修复工作区「⋯」菜单的弹出位置。

**兼容性**　现有 Storage V2 项目无需迁移。含参数表或参数图的绘图方案使用工作区版本 2，旧版软件无法打开。首次升级默认另存，请保留原方案。

Windows x64 安装版和便携版均未签名。便携版请完整解压后运行 LabcraftStudio.exe。校验值见 SHA256SUMS.txt。

### Windows x64

Compare saved fits in linked tables and plots, group by metadata, display error bars, and export CSV. Organize layers in folders and inspect details with the magnifier. Fit curves use 5× sampling by default, configurable in Preferences. Residuals still use the measured points. The panel menu now opens at its button.

Plans with parameter tables or plots require workspace version 2. Keep a copy of your old plan for earlier versions. No project migration is required.

Both builds are unsigned. Use the per-user installer or extract the entire portable ZIP before launching LabcraftStudio.exe. Verify downloads against SHA256SUMS.txt.
