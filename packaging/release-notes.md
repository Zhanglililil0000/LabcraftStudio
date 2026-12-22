## Labcraft Studio 0.36.0

- 在「编辑 → 拟合函数库」新建、试算和管理普通函数、实数多峰与复数多峰。拟合记录和绘图方案会保留公式快照，修改或删除本地函数后仍可还原历史曲线。
- 在「拟合结果 → 新建」或「粘贴 Igor」中选择「仅保存参数」，可保留系数、误差、固定状态、共享关系及导入原文。此模式不生成曲线。
- 修复内置模型导入零宽度峰失败的问题。若某个峰只在 SSP 出现，PPP 中的振幅为 0 且标记为 `*HELD*`，该峰在 PPP 中允许零宽度，保留原峰号并按零贡献计算。

现有 Storage V2 项目无需迁移。Windows x64 安装版和便携版均未签名。便携版请完整解压后运行。

### Windows x64

Create and preview custom formulas in the Fit Library. Saved fits and plot plans retain their formulas. Parameters-only records preserve coefficients and Igor logs without generating curves. Built-in models now accept zero-width peaks when the amplitude is explicitly held at zero for that dataset.

Use the per-user installer or extract the entire portable ZIP before launching LabcraftStudio.exe. Both packages are unsigned. SHA256SUMS.txt contains the checksums.
