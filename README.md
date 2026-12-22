# 稳行 · 大件运输稳定性工作台

稳行用于公路大件运输的稳定性、液压支承、失压及挂车纵梁受力与变形计算。工作台采用独立 Windows 窗口、TypeScript 界面和 Python 求解服务。计算、模型和结果均在本机处理。

详细步骤、参数解释与常见问题请参阅[桌面版用户手册](docs/用户手册.md)。

## 本次更新

左侧「工程版本」「车辆参数库」可保存独立版本及复用挂车配置。结果页、方案对比与 Word 使用同一份综合校核。实测对照支持桌面模板或命令行，详见[计算与验证记录](docs/四阶段验证记录.md)。

倾覆安全系数固定为 k1=3。旧模型按 3 复算，计算过程记录原值。逐悬架编点按横坡正负分别采用右侧或左侧限值，零横坡取较小值。实际支反力无效时，横坡校核判为不满足，实际反力排序留空。

横坡分级默认采用「严格口径」。系统先联立求出允许状态的目标倾角，再按两侧反力与位移差计算 β1、β2，最后反算复核。可切换「原书口径」对照。可在「轮胎与储能器」选填实测轮胎负荷—下沉曲线、悬架荷载—油压曲线和储能器 p-V 曲线；结果同时给出给定横坡下的实际车板倾角 ψ实际 = α + β1(α) + β2(α) + β0。

三纵列逐悬架交叉编点可进入横坡分级，按 B/C 回路等效左右受力点、等效 b 和支持三角形输出 β1、β2、ψk、αk，并标明低侧与承载最大回路。两台两纵列挂车可横向拼成 4 纵列、6 个独立回路（支持不等纵列距、两车净距、实测外廓、阀组互联均压及车组连接刚度、车板高差和相对扭转）；内置「横向拼车 · 两台两纵列六回路」练习模板。

~~~powershell
python -B -X utf8 tools/verify_observations.py
python cli.py measure "模型.stab_model" -o "实测模板.csv"
python cli.py measure "模型.stab_model" --table "已填实测.csv" -o "实测对照.json"
~~~

在「计算过程」中可以核对求解器版本、横坡口径、评价边界和实际使用的缺省值。若反算发现多个平衡解，请先核对输入和标定曲线。负限值仅供诊断，不能作为通过依据。给定坡面出现负支反力时，实际倾角显示为不可用。

## 新手开始

1. 安装 Python 3.10 或更新版本，并在安装时勾选加入 PATH。Windows 桌面窗口需要 Microsoft Edge WebView2 Runtime。 [Microsoft 官方安装说明](https://learn.microsoft.com/zh-cn/microsoft-edge/webview2/concepts/distribution)
2. 双击 `start.bat`，在独立窗口中使用工作台。已有兼容依赖时可直接启动。需要安装组件时，脚本在项目目录创建 `.venv`，并使用本机配置的 pip 源。随项目提供的界面文件可直接运行。
3. 启动后可直接填写空白工程。第一次使用时，打开顶部 **练习案例**，选择「平板挂车 · 两点在前」，按操作步骤完成计算和出图。案例结果页提供对照值。开始实际项目时，点击 **新建模型** 并填写经核实的项目数据。
4. 点击“开始计算”进入独立结果页，查看稳定性等级、塌点结果、警告、建议和分组计算过程。图纸区域可查看编点图和受力图，使用滚轮缩放、拖动平移或点击“全图”恢复；编点图预览由本次 DXF 渲染，可导出可编辑 DXF。也可保存模型或导出 JSON、PNG 和 Word 计算报告。
5. 首次保存模型时选择文件位置，之后点击 **保存模型** 更新原文件，点击 **另存为** 可建立副本。需要交接时，在结果页点击 **导出复核资料**，将本次输入模型、计算报告、计算数据和图纸保存为 ZIP。

窗口异常退出后，可在「设置 → 恢复工程草稿」继续填写最近一次写入的草稿。恢复的模型以副本打开，保存时另选文件位置。

日常启动使用 `start.bat`。终端中也可用已配置依赖的解释器运行 `python desktop.py` 或 `python main.py`。三者进入同一个免登录 Windows 桌面工作台。命令行计算可独立运行。

| 命令 | 用途 |
|---|---|
| `start.bat check` | 检查 Python、WebView2、运行依赖和界面文件，输出结果后退出。 |
| `start.bat prepare` | 检查并按需安装项目依赖，完成后退出。 |
| `start.bat verify` | 逐个验收内置算例，核对练习对照值、复算与文件清单，并检查 PNG 解码、DXF 尺寸与 Word 插图的一致性。 |
| `start.bat verify-desktop` | 在 Windows 验收首用流程、模型保存和重算、图纸导出及复核 ZIP。 |
| `start.bat build` | 开发者编译 TypeScript，需 Node.js 和 npm。 |

桌面运行依赖包含出图组件。仅使用命令行导出时，也可单独安装 `requirements-export.txt`。

**免安装绿色文件夹**：`python tools/build_green.py` 以 PyInstaller onedir 方式生成 `dist/稳行绿色版/`（exe + 运行时 + resources，约 126 MB），整体复制到任意位置、双击 exe 即用，目标机无需安装 Python。详见 [docs/绿色版打包说明.md](docs/绿色版打包说明.md)。

## 命令行

```powershell
python cli.py calculate "examples/例3-3初算_一点在前_储能器开启.stab_model" -o result.json
python cli.py calculate "examples/例3-1_平板挂车_两点在前.stab_model"
python cli.py compare "examples/例3-3初算_一点在前_储能器开启.stab_model" "examples/例3-3措施后_两点在前_关闭储能器.stab_model" -o comparison.json
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type review_zip -o review.zip
python cli.py verify-review review.zip
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type report -o report.docx
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type support -o support.png
python cli.py export "examples/例3-3初算_一点在前_储能器开启.stab_model" --type support_dxf -o support.dxf
```

输入为原版 `.stab_model` JSON；输出包含 `results`、`warnings` 和 `steps`，不可用的非有限数值以 `null` 表示。错误输出到 stderr，退出码为 1。界面与 CLI 使用相同的 `app.service.calculate` 和原求解器。

接收复核资料后，可从桌面「设置 → 核验复核资料」打开 ZIP，核对包内清单、求解代码和复算结果。命令行可加 `--json` 输出摘要。核验命令退出码为 `0` 时文件与清单相符且复算一致，`1` 表示文件核验失败，`2` 表示文件核验通过，但存在复算差异或无法复算。

结果页的「方案对比」可选一份已保存模型或内置练习作为基准，复算后并排列出主要条件、稳定性控制值和已计算的车架结果。`compare` 的参数顺序为基准、当前，变化量为当前值减基准值。

### 挂车受力与变形

在参数步骤中开启“挂车受力与变形计算”，输入最前和最后的货物支点距前端横梁的距离、货物重心偏移、材料弹性模量及整车纵梁总惯性矩；正、负弯矩、剪力和变形允许值可选填，未填时仅给出计算值。结果页提供弯矩和相对变形曲线，计算过程同时进入报告。

命令行使用同一模型文件：设置 `beam_enabled: true`，并提供 `beam_front_m`、`beam_rear_m`、`beam_cargo_xg_mm`、`beam_e_mpa`、`beam_i_mm4`；可选限值为 `beam_positive_limit`、`beam_negative_limit`、`beam_shear_limit`、`beam_deflection_limit`。单位和工程假设见[第四章整理](docs/第四章_挂车受力与变形_整理.md)。示例中的参数仅用于演示，不可作为车辆参数。

受力与变形计算覆盖 2 至 8 个托架、轴线无净扭矩的静载工况以及多段共曲率加强区。四回路以车货与空车反力差计算货物增量。货物重心需单独输入，动力效应和局部构件强度另行验算。

结果页的五张车架工程图可逐张导出 DXF 或 PNG，计算书引用同一组图纸。命令行类型为 `loading_dxf`、`beam_forces_dxf`、`moment_dxf`、`shear_dxf`、`deflection_dxf`。DXF 中纵向位置按毫米绘制，曲线纵坐标按图示单位读取。

「两轴挂车 · 预拱与加载后线形」练习可核对弹性位移和加载后线形的不同控制位置。结果页可定位控制截面，截面 CSV 含断点与变形控制点。

「车架分析」可展开「纵梁截面明细」，逐处核对弯矩、截面两侧切向力、弹性变形和加载后线形。可单独导出 CSV（`beam_csv`），也可随复核资料交接。

多托架、预拱和加强区的填写方法见[用户手册](docs/用户手册.md)，独立算例见[扩展模型与验证记录](docs/扩展模型与验证记录.md)。

命令行可直接计算 `examples/练习_四托架_两段纵梁加强.stab_model`。模型用 `beam_reinforcements` 记录各段起点 `start_m`、终点 `end_m` 和新增等效刚度 `added_ei_kNm2`，区间可相邻。已有单段输入文件可继续打开计算。

本版保存的模型采用第 6 版文件格式，可打开现有模型。用到分位置限位参数的模型应在本版或更新版本复算。命令行模型可在 `collapse_stop_properties` 中按轴线、纵列填写限位的 `limit_kN` 和 `stiffness_kN_mm`，轴线和纵列从 1 开始编号。未填写的值沿用统一设定。分回路额定载荷使用 `circuit_suspension_limits_kN`，例如 `{"B":180,"C":125}`。

托架位置可从距货物重心或车组中点的旧资料偏距换算。桌面端在挂车受力页使用「换算托架坐标」。CLI 可用下面的命令生成一份换算后的模型。

```powershell
python cli.py convert-supports "examples/例4-1_四托架与纵梁加强.stab_model" --reference cargo --position-unit m --positions="5,2,-2,-5" -o "换算后.stab_model"
python cli.py import-route-table "模型.stab_model" "勘测路段.csv" --mode replace -o "更新路段.stab_model"
```

## 适用范围和限制

- 标准编点提供两种教材三点布置和对称三点手工编点。四回路请使用逐悬架编点并填写刚度。使用独立转盘的长货车组仍需专用几何模型。
- 逐悬架编点支持 2 至 4 纵列、三个或四个液压回路与停用悬架。可计算水平和坡面静载、几何临界角与失压后的剩余支承筛查。四回路以实测或厂家给出的整组刚度与支承高差计算载荷分配。填写机械限位数据后可计算首触，四回路区分载荷转移与绕剩余两点转动。模型与独立手算见 `docs/多纵列计算调研.md`。
- 四回路可在载荷转移或绕轴首触后复核完全失压静载。填写机械限位间隙和单处刚度后，计算各悬架与多处限位的分力。结果支持桌面预览、PNG、Word 和 JSON。命令行使用 `python cli.py export 模型.stab_model --type settled -o 失压后静载图.png`。
- 失压筛查、塌点接触与失压后静载支持可编辑 DXF，分别使用 `failure_dxf`、`collapse_dxf`、`settled_dxf`。黑色车体外框为示意，轴距和纵列距采用毫米尺寸标注。PNG 预览由同一份 DXF 图元渲染。完整清单见 `docs/出图清单.md`。
- 坡面力学校核可输入设计侧风或按教材估算，分别计算制动与双向侧风工况的回路载荷、合力落点、整体附着需求和侧风首次静力边界。
- 同一车辆和装载状态可录入多个路段。结果页可从控制指标直接打开对应的力学工况图。Word 计算书和复核资料包含控制路段 PNG，详见「三纵列 · 多路段工况对比」。命令行可用 `--type route_csv` 导出明细，或用 `--type forces --section 4` 导出第 4 路段的 PNG。
- 逐悬架编点可在结果页切换水平面和给定坡面，按轴线、纵列核对车货合计载荷。复核包包含逐轴与逐悬架静载表，CLI 可用 `--type axle_csv` 单独导出。
- 教材标准编点的塌点校核对应 C 点失去支承。需要检查各回路退出支承和限位接触时，请使用逐悬架编点。
- 两纵列标准编点要求横向重心偏移为零，手工合力坐标须满足对称三点几何。逐悬架编点接受横向重心偏移。
- 编点 DXF 为 R2010，模型空间单位为毫米；轴间距、首末轴跨距和纵列距采用可编辑的尺寸标注。轴点位置按输入绘制，悬架符号和车体黑色外框为示意，外框不是实际尺寸；不可将轴线跨度当作车身总长。图框不代表指定纸张尺寸或打印比例。中文字体使用微软雅黑，其他 CAD 环境可能需要替换字体。
- 原书存在公式口径差异；严格口径与偏心停车侧风处理已更新，使用旧模型时应重新计算并核对差异。详细公式、适用条件和已知差异见 `docs/设计文档_公路大件运输稳定性检测系统.md` 与 `docs/第三章_运输稳定性_整理.md`。
- 教材公式、历史参数来源和相关规范版本见 [规范出处与现行版本核对表](docs/规范核对表.md)，软件内可从「设置 → 参考依据」查看。稳行用于车辆稳定性和挂车受力变形校核。路线通行评价、桥涵验算和许可管理按各自适用规范办理。

## 开发和验证

代码结构、界面构建和验收步骤见 [开发与交付验收](docs/开发说明.md)。运行 `python -B -X utf8 -m unittest discover -s tests -q` 验证服务和示例，运行 `python -B -X utf8 verify.py` 复算教材标准三点算例。
