# 解题卡输入

[统一 Schema](../schema.json) 约束类型、必填字段、取值与长度。运行时本地读取这份文件，绘图前再检查坐标、连线、表格形状等关系。每个样例均可单独交给 `scripts/render.py`。

## 基础与兼容

根可以是 `{"pages":[题目,...]}`、单个题目或题目数组。每题必填 `title` 与非空 `rows`。题号放标题中。可选 `topic`、`photo`、`question`、`given`、`first`。渲染顺序为题型和标题、原图、文字题干、题目公式、第一步、各行。`first` 描述题面的线索与具体操作。每行只有一种内容，以下例子均为独立行。

|行|示例或用途|
|---|---|
|`step`|`{"step":"求导后代入初值。"}`。自动编号，保留原有圈号|
|`note`|`{"note":"分母不能为零。"}`|
|`math`|`{"math":"\\int_0^1 x^2\\,dx=\\frac13"}`|
|`check`|`{"check":"求导得到原被积函数。"}`|
|`pitfall`|`{"pitfall":"取对数时保留绝对值。"}`|
|`result`|`{"result":"x=1"}`、`{"result":{"text":"只有一个实根。","math":"x=1"}}` 或纯文字对象|

[旧版两题](../assets/example.json) 保留原输入。[一阶线性](../examples/01-linear.json)、[反三角换元](../examples/02-arcsin.json)、[复根方程](../examples/04-complex.json) 示范完整解答。快速出图用 `{"title":"公式","rows":[{"math":"\\sqrt{x^2+1}"}]}`。不会强加解题步骤。

### 照片

[照片裁切与标注](../examples/11-photo.json) 与同目录的 `exercise.jpg` 是模拟试题。`photo.path` 相对 JSON 文件解释，也可以给允许目录下的本地绝对路径。`crop` 和每个 `marks[].box` 均为未旋转原图上的 `[左,上,右,下]`，左上角为 (0,0)，右下边界不计入。读图软件若自动旋转，先把朝向校正后另存工作副本，再取像素坐标。框必须完全位于裁切区域。`label` 可省略，`color` 可取 `blue/red/green/orange`。标注用编号和图下注释，避免长文字遮题。

```json
{"path":"exercise.jpg","crop":[45,30,1280,317],"marks":[{"box":[75,140,605,271],"label":"观察系数","color":"blue"}]}
```

### 公式、矩阵与表格

- 公式为单条 MathText，不需美元符号，也接受成对的 `$...$`、`$$...$$`、`\(...\)`、`\[...\]`。支持分数、根式、上下标、求和、微积分、`\left...\right` 等。常见 `\dfrac`、`\tfrac`、`\frac12`、`\le`、`\ge` 等按等价写法处理。超长等式按外层关系符换行，无法安全拆开的请手动分步。不支持宏、任意 TeX、嵌套环境或整段 `aligned`。
- [矩阵与表格](../examples/09-matrix.json) 的 `matrix.rows` 为等长行数组。单元格放数字或公式字符串，`left/right` 为两侧公式，可选 `style` 为 `bmatrix`、`pmatrix`、`vmatrix`、`matrix` 或 `cases`。也可在一条公式里放一个同名 LaTeX 环境。`cases` 一列表示方程组，两列表示表达式与条件。JSON 中矩阵换行写 `\\\\`。
- `table.headers` 放列名，`rows` 为等长行数组。纯字符串按原文绘制，数字保持数值。有效数字、末尾零用字符串保留。公式用 `{"math":"\\frac12"}`，近似值用 `{"math":"0.50","approx":true}`。渲染器不自行四舍五入。长表按行分组，重复表头。

```json
{"matrix":{"left":"A=","rows":[[1,2],[3,"\\frac12"]],"style":"pmatrix"}}
```

## 函数图

参阅 [两曲线之间的面积](../examples/03-area.json)、[渐近线与切线](../examples/05-discontinuity.json)、[分段函数、换限与长题分页](../examples/10-piecewise.json)。`xlim/ylim` 和 `domain` 均为递增端点对。`axes` 控制零轴，默认开启。函数为实数，角度用弧度。

```json
{"plot":{"xlim":[-2,2],"ylim":[-3,3],"functions":[{"expr":"1/x","breaks":[0],"label":"反比例函数"}],"asymptotes":[{"x":0},{"y":0}],"points":[{"at":[1,1],"label":"(1, 1)"}],"tangents":[{"at":[1,1],"slope":-1}],"shade":[{"domain":[0.5,1],"upper":0}]}}
```

- `functions` 按数组顺序编号，从 0 开始。每项给出 `expr`，可给 `label`、`domain` 和 `breaks`。标签为纯文字。表达式只允许十进制常数、`x pi e`、括号、`+ - * / ** ^`，以及单参数的 `sin cos tan arcsin arccos arctan sqrt exp log ln log10 abs sinh cosh tanh`，`log` 为自然对数。乘号不能省略。
- 单独列出已知断点。脚本屏蔽非有限值，并在除数、正切分母过零等位置断线。有限采样无法推断所有奇点。分段函数按区间分别列出，开闭端点用 `points` 的 `open` 标明。不要跨未定义区间填色。窄区间或快振荡函数应放大窗口分图检查。
- `points[].at` 为已算好的交点或标注位置，`position` 可指定 `ne/nw/se/sw`。`tangents` 给切点和斜率，`asymptotes` 给 `x` 或 `y`。`shade` 的 `upper/lower` 引用函数编号，省略 `lower` 表示横轴。由 Agent 验证顺序和数值。

## 电路

[串并联与方向](../examples/06-circuit.json) 和 [开关、二极管、电感、电容、电流源](../examples/12-components.json) 覆盖全部元件。节点坐标向右、向上为正，建议按 3 至 4 个单位留间距。`branches` 是节点之间的直线段，折线用中间节点与 `wire`。连接处分段并共用节点名，无节点的交叉不连接。并联支路沿不同位置布线。`ground` 是接地节点名数组。`labels` 的单项为 `{"node":"A","label":"A","position":"nw"}`。

```json
{"circuit":{"nodes":{"A":[0,0],"B":[0,4],"C":[4,4],"D":[4,0]},"branches":[{"kind":"voltage","from":"A","to":"B","positive":"to","label":"6 V"},{"kind":"wire","from":"B","to":"C"},{"kind":"resistor","from":"C","to":"D","label":"3 Ω","current":{"direction":"forward","label":"I"}},{"kind":"wire","from":"D","to":"A"}],"ground":["A"]}}
```

`kind` 可选 `resistor capacitor inductor voltage current switch diode wire`。电压源必须指定 `positive` 为 `from` 或 `to`，其他元件可用同字段标参考极性。电流源箭头、二极管阳极到阴极沿 `from → to`。开关必须写布尔 `closed`。`current.direction` 的 `forward` 表示沿支路正向，`reverse` 为反向。电流源内部箭头表示源方向，外侧参考箭头可以与它相反，使用题目给定的方向和符号。`side` 指面向支路终点时元件名所在侧，默认 `left`，可改 `right`，电流箭头在另一侧。标注用简短纯文字。

## 化学

[乙醇与苯](../examples/07-molecules.json) 中的 `molecule` 可以放一个对象或并排 1 至 3 个。`smiles` 只接受确定的 SMILES，`label` 可选。使用 RDKit 做结构解析和二维布局。不要按分子式反推唯一结构。

```json
{"molecule":[{"smiles":"CCO","label":"乙醇"},{"smiles":"c1ccccc1","label":"苯"}]}
```

[离子与可逆反应](../examples/08-reaction.json)、[计量数与条件](../examples/13-combustion.json) 使用 `reaction`。每个物种的 `formula` 用普通化学式，如 `Ca(OH)2`。电子用 `{"formula":"e","charge":-1}`。整数 `coefficient` 默认 1，`charge` 为带符号电荷数，`state` 可选 `s/l/g/aq`。`condition` 以文字置于箭头上方。`reversible` 为真时用可逆箭头。单独画反应式无需 RDKit。脚本不检查是否配平或条件是否成立。

```json
{"reaction":{"reactants":[{"formula":"Ag","charge":1,"state":"aq"},{"formula":"Cl","charge":-1,"state":"aq"}],"products":[{"formula":"AgCl","state":"s"}]}}
```

## 复习与电子技术

题级 `review`、筛选与打印见 [错题本](study.md)。`logic`、`response` 和 `circuit.devices` 的端口、单位及示例见 [电子技术](electronics.md)。
