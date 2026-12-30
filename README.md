# 拍题解题卡 · math-solution-image

![解题卡示例](gallery/03-area.png)


给支持图片输入、Skill 与本地 Python 的 Agent 使用。把题图或文字题交给 Agent，默认收到按题分页的高清中文 PNG。卡片从题目的可见线索讲起，解释第一步的选择，再给出推导、验算、易错点和结论。也可以只画一条公式、一个函数图或在题图上做标记。

**职责分工**　[SKILL.md](SKILL.md) 指导 Agent 识题、追问、解题、核对及交付。[scripts/render.py](scripts/render.py) 只接收结构化 JSON，离线排版制图。向脚本传入照片文件本身不会自动识题。识别能力取决于使用的 Agent，不需要额外的模型接口或 TeX 安装。

## Windows 一键安装

从 [GitHub 下载 ZIP](https://github.com/sumireaka/study-card-skill/archive/refs/heads/main.zip)，解压后在含 `install.ps1` 的文件夹打开 PowerShell。需要 Python 3.10 以上，推荐 3.12 x64。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

脚本自动查找 Python，用独立虚拟环境安装 Pillow 和 Matplotlib，检查中文字体并绘制一张示例，成功后启用 Skill。执行策略只对该次进程生效。首次安装需能访问包源。数字逻辑、波形、数学、表格、照片标注与反应式都在基础版中。按需在上面的命令末尾加参数，已有环境可重复运行。

| 参数 | 作用 |
|---|---|
|`-Circuit` / `-Chemistry` / `-Pdf`|分别加装 Schemdraw、RDKit、PDF 组件，可同时指定|
|`-All`|包含上述三项|
|`-Upgrade`|从解压的新源码重新安装，复用虚拟环境，变更前归档旧副本。已有依赖仍满足要求时不强制更新|
|`-Uninstall`|移出技能目录，保留备份和错题。仅归档本安装器创建且未在用的环境|
|`-HomeDir D:\codex-home`|指定安装根目录，后续操作用相同目录|
|`-Python C:\Python312\python.exe`|指定带 venv 的 Python|
|`-Font C:\Windows\Fonts\msyh.ttc`|指定可用的中文字体并保存设置|

项目名为 study-card-skill，保留原 Skill 标识 `math-solution-image`。解压目录是源码，内含 [30 张成品图](gallery)。默认使用 `%USERPROFILE%\.codex` 下的 `skills\math-solution-image` 和 `venvs\math-solution-image`，预览见 `previews\math-solution-image\install-test.png`，旧版移到 `backups`。升级时保留额外配置文件，编辑过的包内代码可在归档中找回。其他 Agent 需将 Skill 放到其扫描目录并指定虚拟环境解释器。

### 使用场景

| 发送给 Agent 的请求 | 样例 |
|---|---|
|“拍下来的题请讲清楚为什么先换元。”|[定积分](gallery/03-area.png) · [原题标注](gallery/11-photo.png)|
|“把这道题加入错题本，先别给我看答案。”|[本地复习与 A4 双面打印](references/study.md)|
|“画半加器的真值表，再核对触发器波形。”|[半加器](gallery/half-adder.png) · [触发器](gallery/dff.png)|
|“画反相放大器，检查反馈接线。”|[运放](gallery/opamp.png) · [RC](gallery/rc-2.png) · [电子技术说明](references/electronics.md)|

### 使用已安装版本

新开 Codex 会话，发送题图并说“这题怎么想到第一步？请做成解题卡。”也可明确写 `$math-solution-image`。如果当前会话还没发现新技能，重新打开 Codex 再试。要用命令检查安装，可在工作目录执行以下 PowerShell 命令。

```powershell
$skill = Join-Path $env:USERPROFILE '.codex\skills\math-solution-image'
$python = Join-Path $env:USERPROFILE '.codex\venvs\math-solution-image\Scripts\python.exe'
& $python "$skill\scripts\render.py" "$skill\examples\03-area.json" --out-dir .\area-output
```

只装了基础版时，可向同一个虚拟环境补充实际需要的包。

```powershell
& $python -m pip install "schemdraw>=0.23,<1"
& $python -m pip install "rdkit>=2024.3"
```

### 只试跑源码

下列命令从源代码文件夹执行，不会注册 Skill。虚拟环境建在同级目录，无需修改 PowerShell 执行策略。

```powershell
py -3.12 -m venv ..\.cards-venv
$py = '..\.cards-venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py scripts/render.py assets/example.json --out-dir .\output\legacy
& $py -m pip install -r requirements-optional.txt -r requirements-pdf.txt -r requirements-dev.txt
& $py -m unittest discover -s tests -v
& $py tests/render_examples.py --out-dir .\output\examples
& $py tests/benchmark.py --runs 5
```


## macOS / Linux 手动安装

一键安装脚本 `install.ps1` 是 Windows 专属；代码本身是跨平台 Python。macOS / Linux 手动安装：

```bash
git clone https://github.com/sumireaka/study-card-skill.git
cd study-card-skill
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# 可选：电路 / 化学结构 / PDF
pip install -r requirements-optional.txt -r requirements-pdf.txt
python scripts/render.py assets/example.json --out-dir output
```

然后把整个目录复制到你的 Agent 的 skills 扫描目录（如 `~/.codex/skills/math-solution-image` 或 `~/.claude/skills/math-solution-image`），并确保 Agent 调用的是上面虚拟环境里的 Python。需要中文字体，缺字时用 `--font` 指定本地字体路径。

## 数据与绘制

在已激活的虚拟环境中，最短入口如下。

```powershell
python scripts/render.py input.json --out-dir output
```

```json
{
  "title": "先观察分母的导数",
  "topic": "定积分 / 换元",
  "question": "计算下列定积分。",
  "given": "\\int_0^1\\frac{2x}{1+x^2}\\,dx",
  "first": "分子恰好是分母的导数。把分母作为新变量，分子和微分就能一起换掉。",
  "rows": [
    {"step":"令分母为 u，并把上下限一起换掉。"},
    {"math":"u=1+x^2,\\quad du=2x\\,dx,\\quad 0\\mapsto1,\\quad1\\mapsto2"},
    {"step":"新变量为正，直接用对数积分。"},
    {"math":"\\int_1^2\\frac{du}{u}=\\ln 2-\\ln 1"},
    {"check":"对换元前对应的对数求导，可还原被积函数。"},
    {"pitfall":"新下限为 1，不能沿用原来的 0。"},
    {"result":"\\ln 2"}
  ]
}
```

- 详见 [输入规范和逐种示例](references/format.md) 与 [JSON Schema](schema.json)。兼容原单题对象、题目数组、`pages` 外层及 `step/math/note/result` 字符串形式。原版 [assets/example.json](assets/example.json) 保持不变。全部新样例在 [examples](examples)。
- 默认保存到 `math-images`，文件名为 `solution-01.png` 等。每题独立，长题续页保留题目和页码。默认 1080 像素宽，单页最高 2480 像素，按内容收尾。`--width` 可设 720 至 1800。渲染先暂存整批，输入有误不会发布半套结果。成功时替换同名 PNG，不清理目录里的其他旧文件。只使用本次打印的输出路径。
- Windows 默认测量微软雅黑。缺字时加 `--font "C:\Windows\Fonts\msyh.ttc"` 或其他本地中文字体。未附带商业字体。MathText 只覆盖常用数学语法，无法安全拆开的超长公式会提示拆行。图上的坐标、切线、箭头与化学式按输入绘制，交付前仍需检查实图。
- 题图默认仅从 JSON 文件所在目录及其子目录读取。旧版绝对路径可指向该范围，其他本地目录用可重复的 `--photo-root "D:\题图"` 授权。拒绝网络地址、越界文件、符号链接与目录联接。原图坐标按未旋转像素给出。函数表达式只解释白名单算术语法，无任意 Python、Shell 或网络执行入口。
- 按需加载专用模块。表格使用 Pillow，公式使用缓存的 MathText 字形，函数图使用 Matplotlib 及其自带依赖 NumPy，电路用 Schemdraw，结构式用 RDKit。反应式使用结构化物种及 MathText。没有物理受力图或动画模块。

## 质检与故障排查

- 用 `python scripts/render.py input.json --out-dir output --report` 输出 `quality.json`。逐页记录实际墨迹边界、内容块与尝试次数。遇到可恢复的布局问题最多再试一次，仍无法容纳时按行号拆分。禁止用裁剪或修改等式绕过错误。
- 质检分开报告布局、结构与采样校验、待 Agent 验算的数学内容。边界通过无法证明解题正确。复杂图形内部的语义、未知奇点、标注方向须另行核实。
- 缺 Python 时指定 `-Python`。下载失败检查代理与包源，安装器使用独立 pip 配置。缺字时指定 `-Font`。PDF 字体无法嵌入时换用允许嵌入的 TTF。电路或分子缺包时重新运行安装器加对应参数。
- Windows 上可用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests\install-windows.ps1` 在随机临时目录复测基础安装、重复运行、升级、卸载。无中文字体时加 `-Font`。测试不触碰真实错题本。

## 测试与维护

[验收记录与计时](references/verification.md) 列出本机实测、覆盖范围和未验证项。`tests/test_cards.py` 使用标准库 unittest，安装 `requirements-dev.txt` 后还会以 Draft 2020-12 检查 Schema 和所有示例。`tests/render_examples.py` 需要两个可选库，生成整套图库。`tests/benchmark.py` 区分新进程、字体缓存与同进程复用。

扩展一种行类型时，先改 `schema.json`，再在 `scripts/cards/layout.py` 分派到独立模块，补示例与渲染测试。`model.py` 只解释本项目用到的 Schema 关键字，增加新关键字时同步加入运行时校验。`equations.py` 负责公式与矩阵，`graphics.py` 管字体和排版度量，`insets.py` 管表格和照片。图像、拓扑与化学分别在 `plots.py`、`circuits.py` 与 `chemistry.py`。

本版由已有的 `math-solution-image` 源包演进。第三方库由 pip 单独安装，发布包不含第三方库本体、字体、Python 或虚拟环境。依赖按各自包内许可证使用，包括 Pillow 的 MIT-CMU、Matplotlib 的项目许可、Schemdraw 的 MIT 和 RDKit 的 BSD-3-Clause。
