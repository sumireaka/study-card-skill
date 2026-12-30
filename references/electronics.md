# 电子技术制图

按 [格式](format.md) 在解题步骤中插入行。脚本只从结构化条件生成教学图。先由 Agent 独立求解并核对模型、方向、有效电平和单位。

## 数电

见 [半加器](../examples/lab/half-adder.json)、[多路选择与译码](../examples/lab/selector.json)、[触发器](../examples/lab/dff.json)、[计数器](../examples/lab/counter.json)。

```json
{"logic":{"inputs":["A","B"],"outputs":["Y"],"gates":[{"op":"nand","in":["A","B"],"out":"N"},{"op":"not","in":["N"],"out":"Y"}],"views":["diagram","expression","table","kmap"],"expect":{"Y":"0001"}}}
```

- `gates` 按依赖顺序给出。每个网名只能有一个驱动端，图中同名端口相连。可用 `and/or/not/buf/xor/xnor/nand/nor`，多输入异或表示奇校验。`mux` 端口依次为选择位和数据，可为 S、D0、D1 或 S1、S0、D0 至 D3。`decode` 的 `code` 是高有效译码编号。真值表按输入顺序从全零递增，首位最高。`expect` 填独立计算的输出位串，有冲突就停止。卡诺图支持 2 到 4 个输入，按格雷码排列。
- 时序题用 `state` 替代 `gates`。`kind` 选 `dff/tff/jkff/counter`。`data` 依次给 D、T 或 J 和 K 的网名，计数器省略且设置 `modulus`。给定 `initial`、`clock` 与 `edge`（`rising/falling`）。输出从高到低排列。单行支持一个同步器件。
- `timing.times` 从 0 严格递增，`end` 为右端点。`signals` 中每个输入位串与采样时刻等长，每位保持到下一时刻。有效沿与数据同时改变会报错。`expected` 对照理想采样值。`views` 中 `inputs` 只画输入，`wave` 展示完整波形。非零 `delay` 为输出固定传输延迟，单位同时间轴，不模拟竞争、亚稳态、建立保持时间或器件实测延迟。

## 模电

见 [反相运放](../examples/lab/opamp.json)、[RC](../examples/lab/rc.json)、[NPN](../examples/lab/npn.json)、[NMOS](../examples/lab/nmos.json)。

- `circuit.devices` 指定 `kind`、`at` 和 `pins`。`opamp` 使用 minus、plus、out，`npn/pnp` 使用 base、collector、emitter，`nmos/pmos` 使用 drain、gate、source。`at` 指定各组第一个端子的位置，其他端子取 Schemdraw 实际锚点。`pins` 把端子映射为不重复的节点名，直接在 `branches` 连接，不在 `nodes` 重复声明。电源简化或工作区假设写在说明中。
- 支路可用 `id/value/unit` 给定参数，例如 `"id":"R1","value":10,"unit":"kΩ"`。沿用旧 `label` 时单位由 Agent 核对。`expect:[{"part":"Rf","between":["M","O"]}]` 在合并导线和地后核对元件两端，零件自身不算导线。标注方向、极性与原题还需人工核线。
- `{"response":{"model":"RL","R":100,"L":0.1,"volts":1,"views":["step","frequency"]}}` 使用 SI 单位的电阻、电感、电容与阶跃幅度。RC 取电容电压，RL 取电阻电压，初始零储能、串联、理想电压源和空载。时间常数分别为 RC 与 L/R。频率图横轴为频率与截止频率的比，幅值按一阶低通传递函数计算。`response` 参数独立填写，核对其与电路图的单位换算及取样节点。复杂有源电路没有内置 SPICE 仿真，不能推测偏置或实测波形。
