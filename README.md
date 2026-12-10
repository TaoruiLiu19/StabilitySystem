# 稳行 · 大件运输稳定性工作台

在本机计算公路大件运输挂车稳定性。工作台使用独立桌面窗口、TypeScript 界面和只监听本机的 Python 服务；计算、模型和结果均在本机处理。求解器沿用本项目原有《公路大件运输技术》第三章实现。

详细步骤、参数解释与常见问题请参阅[桌面版用户手册](docs/用户手册.md)。

## 新手开始

1. 安装 Python 3.10 或更新版本，并在安装时勾选加入 PATH。Windows 桌面窗口需要 Microsoft Edge WebView2 Runtime（Windows 11 与新版 Windows 10 已自带）。
2. 双击 `start.bat`，在独立桌面窗口中使用工作台，不会打开浏览器。服务端口由系统自动分配。`start.bat` 是唯一启动入口：它会自行定位 Python、检查并按需安装 `requirements-desktop.txt` 中的依赖（缺失时才联网，首选默认源，失败自动改用清华镜像）、在 `app.ts` 比 `app.js` 新时重新编译界面，然后拉起窗口。首次运行需要联网安装依赖，之后启动只需一两秒。
3. 先载入一个学习示例，依次查看货物、挂车、编点、轮胎及道路参数。示例值仅供学习，实际计算时逐项替换为经核实的项目数据。正式项目建议点顶部 **新建模型** 从零开始：工程数值全部为空，只预置两纵列、三点编点等结构性选项，避免误用示例数值。
4. 点击“开始计算”进入独立结果页，查看稳定性等级、塌点结果、警告、建议和分组计算过程。图纸区域可查看编点图和受力图，使用滚轮缩放、拖动平移或点击“全图”恢复；编点图预览由本次 DXF 渲染，可导出可编辑 DXF。也可保存模型或导出 JSON、PNG 和 Word 计算报告。
5. 完成后关闭桌面窗口。模型和报告通过窗口下载功能保存；请根据下载提示或系统下载设置查找文件，计算结果不会自动保存。

也可在终端运行 `python desktop.py`。命令行计算不依赖桌面窗口。

`start.bat` 的两种调试用法：`start.bat check` 只做环境自检（定位 Python、装依赖、校验界面文件）后退出，不打开窗口；`start.bat build` 强制重新编译 `frontend/app.ts`（需要 Node.js 与 npm，首次会自动 `npm install`）。

导出工程图和 Word 报告需要额外安装依赖：`python -m pip install -r requirements-export.txt`。只计算和保存 JSON 不需要这些依赖。

## 命令行

```powershell
python cli.py calculate "examples/例3-3初算_一点在前_储能器开启.stab_model" -o result.json
python cli.py calculate "examples/例3-1_平板挂车_两点在前.stab_model"
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type report -o report.docx
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type support -o support.png
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type support_dxf -o support.dxf
```

输入为原版 `.stab_model` JSON；输出包含 `results`、`warnings` 和 `steps`，不可用的非有限数值以 `null` 表示。错误输出到 stderr，退出码为 1。界面与 CLI 使用相同的 `app.service.calculate` 和原求解器。

### 挂车受力与变形

在参数步骤中开启“挂车受力与变形计算”，输入两个货物支点距前端横梁的距离、货物重心偏移、材料弹性模量及整车纵梁总惯性矩；正、负弯矩、剪力和变形允许值可选填，未填时仅给出计算值。结果页提供弯矩和相对变形曲线，计算过程同时进入报告。

命令行使用同一模型文件：设置 `beam_enabled: true`，并提供 `beam_front_m`、`beam_rear_m`、`beam_cargo_xg_mm`、`beam_e_mpa`、`beam_i_mm4`；可选限值为 `beam_positive_limit`、`beam_negative_limit`、`beam_shear_limit`、`beam_deflection_limit`。单位和工程假设见[第四章整理](docs/第四章_挂车受力与变形_整理.md)。示例中的参数仅用于演示，不可作为车辆参数。

目前仅覆盖两纵列、自动三回路、两个货物支点、静态对称及等截面纵梁；结果不包含车辆自重、动力效应和局部构件强度。货物重心需单独输入，车辆资料缺失时不能判定车架安全。

## 适用范围和限制

- 新入口支持两种三点编点及满足对称条件的手工编点。四点支承的自动布点与后续计算不兼容，长货车组缺少专用几何参数，两种模式均被禁用，等待建模和独立验证。
- 三纵列、四纵列的完整计算尚未完成；输入这两种情况时程序会拒绝套用两纵列计算。计算依据和待验证内容见 `docs/多纵列计算调研.md`。
- 塌点结果仅覆盖原书规定的三点支承、C 点失去支承工况，不能代表全部回路失效情景。下沉量超出几何适用范围时程序会拒绝计算。
- 原求解器没有将横向重心偏移 `yg` 纳入计算，因此新入口要求 `yg=0`；手工坐标也须满足对称三点几何条件。手工编点图仅显示合力位置，不推测各轴悬架分组。
- 编点 DXF 为 R2010，模型空间单位为毫米；轴间距、首末轴跨距和纵列距采用可编辑的尺寸标注。轴点位置按输入绘制，悬架符号和车体黑色外框为示意，外框不是实际尺寸；不可将轴线跨度当作车身总长。图框不代表指定纸张尺寸或打印比例。中文字体使用微软雅黑，其他 CAD 环境可能需要替换字体。
- 原书存在公式口径差异；两个口径选择沿用原项目实现。详细公式、适用条件和已知差异见 `docs/设计文档_公路大件运输稳定性检测系统.md` 与 `docs/第三章_运输稳定性_整理.md`。
- 教材引用的 GB 50009—2001、JTJ 001—1997 已有更新版本（GB 55001—2021、JTG B01—2014）；大件运输另有现行专用规范 JTG/T 2213—2023、JTG 4110—2024。公式出处与现行版本的逐条对照见 `docs/规范核对表.md`（软件内「设置 · 参考依据」也可查）。本软件只做车辆稳定性与挂车受力变形，不含通行评价与桥涵验算。结果不能替代运输方案设计、现场测量或专业审核。
- 旧版 Qt 界面（`main.py` 与 `app/ui/`）仍留在仓库中作为历史代码参考，但已移除启动脚本，不是入口；如需运行，安装 `requirements.txt` 后执行 `python main.py`。旧界面不具备新入口的限制校验。

## 开发和验证

`frontend/app.ts` 是界面源代码，`frontend/app.js` 是已编译的运行文件；修改 TypeScript 后用 Node.js 和 npm 运行 `npm install`、`npm run build`。`frontend/docs.js` 是内置到「设置 · 计算依据」中的教材整理稿，先运行 `python -m pip install -r requirements-docs.txt` 安装文档构建依赖，再运行 `python tools/build_docs.py` 从 `docs/*.md` 生成，改动文档后需重新运行并一并提交。`desktop.py` 管理窗口和本地服务生命周期；`backend/server.py` 是本地 HTTP 适配层，`app/service.py` 负责校验和数据转换，`app/core/` 保留计算核心。运行 `python -m unittest discover -s tests -v` 验证服务和示例，`python verify.py` 复算原书例题。Windows 终端如遇字符编码问题，可先设置 `$env:PYTHONIOENCODING="utf-8"`。
