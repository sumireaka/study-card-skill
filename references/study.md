# 本地复习与打印

以下命令在项目根目录运行，`python` 指向独立虚拟环境。默认不记题。用户要求保存时才使用 `add`，含照片的题会将原文件复制进本地错题库。先移除整张照片里无关的个人信息，`crop` 仅改变显示范围。

```powershell
python scripts/study.py add examples/study/calculus.json
python scripts/study.py add examples/study/network.json
python scripts/study.py list --subject 数学 --chapter 定积分
python scripts/study.py review --unmastered --tag 积分
python scripts/study.py mark <题号> --mastery 2
python scripts/study.py pdf --chapter 定积分 --order test --duplex --title 定积分自测 --out output/test.pdf
python scripts/study.py pdf examples/lab/opamp.json --order paired --out output/opamp.pdf
```

把 `<题号>` 替换成 `list` 中的 20 位 id。`list`、`review`、无输入文件的 `pdf` 可搭配 `--id`（多次选多题）、`--subject`、`--chapter`、`--type`、`--date YYYY-MM-DD`、`--tag`（所有标签都需匹配）和 `--unmastered`。`review` 输出已有 PNG 路径，先发正面，用户核对时再发背面。只有 `mark` 增加复习次数并更新复习日期。0 未掌握，1 需提示，2 能独立完成，3 已掌握。

每题一个子目录，包含 `page.json`、`meta.json`、`front/`、`back/` 以及可选原照片。默认根目录为 `%USERPROFILE%\.math-solution-image\notebook`，可用 `--book D:\复习` 或环境变量 `MATH_CARDS_BOOK` 修改。迁移时复制整个目录。题号按规范化题干、已知公式、必要图形和所选照片内容计算。重复录入保留进度和原解，改写同义题、重新拍照不保证识别为同题。

每题须有独立题面及 `first`、`step`、`result` 和 `pitfall` 或 `review.reason`。`review` 允许填写 `subject/chapter/type/date/tags/knowledge/reason/hint`。没有错误作答时用一般易错点，避免猜测个人错因。题面仅包含 `question`、`given`、知识点及 `review.figures` 中明确提供的图。仅有照片时默认显示不带标记的照片，含文字题干时需显式设 `review.include_photo=true`。手写解答须裁掉。保存前核对正面没有泄题且信息完整，尤其检查波形仅放 `views:["inputs"]`、电路保留已知连接。示例见 [定积分](../examples/study/calculus.json)、[电阻网络](../examples/study/network.json)、[D 触发器](../examples/lab/dff.json)。

PDF 从结构化题目重新排版，可单次导出 1 到 300 题。`paired` 每题后跟解析，`test` 先题后解。`--duplex` 交替留装订边，必要时插入演算页使新题组从奇数页开始。打印选择 A4、实际大小、长边翻转。中文嵌入字体子集，公式使用路径，Matplotlib 和 Schemdraw 图层优先保留矢量，照片按原裁切分辨率嵌入。底色、分子图和部分标注仍是位图。脚本核对页数、A4、页码和栅格化正文后写入。交付前另看目录、公式上下标、图和分页。字体需有嵌入许可，遇到字体报错用 `--font` 指定可嵌入的 TrueType 字体。
