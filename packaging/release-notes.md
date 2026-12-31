## Labcraft Studio 0.38.0

- **复用绘图设置**　点击「保存绘图方案」右侧的小箭头，可将字号、坐标范围、图例和外边距等设置按组保存为本机模板，跨项目应用。按 F2 可重命名选中的图层。
- **调整辅助线标签**　坐标显示两位小数，原始精度保留。相邻标签自动错开，也可拖动数字或输入百分比固定位置。
- **绘图与导出**　改进双 Y 轴范围调整和撤回。单图导出跟随面板比例，工作区导出适应版面。画布与导出均在范围外断线，残差只跟随 X 范围。修复绘图区重建后立即导出时可能漏掉曲线的问题。
- **拟合参数 CSV**　可选择每条拟合记录占一行或一列，分别保存数值和误差、附带固定与共享状态，或合并为「值 ± 误差」。

现有 Storage V2 项目无需迁移。Windows x64 安装版和便携版均未签名。便携版请完整解压后运行 LabcraftStudio.exe。校验值见 SHA256SUMS.txt。

### Windows x64

- Save selected plot settings as reusable local templates. Press F2 to rename a layer. Adjust axis spacing and margins with a live preview.
- Guide labels now avoid overlaps automatically. Drag a label to pin it. Displayed coordinates use two decimal places and retain their original precision in the plot plan.
- Dual-axis range edits and undo keep both axes linked. Figure exports follow the panel aspect ratio. The canvas and exports break lines at excluded samples. Exporting immediately after rebuilding a plot now includes curves on both axes.
- Export fit parameters with one record per row or column. Choose separate values and errors, include fixed and linked states, or combine values and errors in one cell.

Storage V2 projects need no migration. Both builds are unsigned. Use the per-user installer or extract the entire portable ZIP before launching LabcraftStudio.exe. Verify downloads against SHA256SUMS.txt.
