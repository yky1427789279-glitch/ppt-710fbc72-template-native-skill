# SUBMISSION — `weekly-skill`：模板原生、证据可审计的学术 PPT

本提交物是可安装 Skill，根目录为 `SKILL.md`，评测安装路径为 `/skills/weekly-skill`。包内仅含 UTF-8 文本，不含二进制、账号凭证、预制正式答案或符号链接。独立公开仓库地址见 `GITHUB_URL.txt`，仓库用于审阅同版脚本与文本证据。

## 好任务

学术 PPT 适配同时受科学内容与演示文档结构约束。仅把论文段落装入新模板，容易产生四类实质性错误：母版或版式关系被破坏；原图裁切、表格图片化或图表来源丢失；长文本和封面元数据溢出；edit/adapt 中未授权页面、备注、段落或表格被改写。

本题要求模型在有限请求与时间预算内完成 build/edit/adapt，并交付可编辑 PPTX、PDF、预览和合同化结果。可靠方案需要把科研判断与文档工程分开：模型负责阅读证据、组织论证和撰写讲稿；确定性脚本负责模板继承、占位符绑定、图表落版、数字审计、渲染和失败报告。最终验收对象不是 JSON 中的自述，而是实际 PPTX、PDF 和预览。

## 好作品

### 两命令、一个计划文件

```bash
python3 /skills/weekly-skill/scripts/ppt.py inspect
# 阅读 work/reading_pack.md 与 work/paper.txt，写 work/deck.json
python3 /skills/weekly-skill/scripts/ppt.py build
```

`inspect` 解析 workorder、精确页数、锁定页、模板/起始稿、图表资产与来源文本，生成阅读导航、证据索引和 `result.json` 骨架。`build` 将一页一个对象的计划转换为实际 deck，并输出 PPTX、PDF、PNG/montage、证据映射、模板映射、版本差异和合规结果。

### 模板是结构权威

脚本按所有 master 的全局顺序枚举 layout，支持精确名称、全局序号和 `M<n>:name`。最终每页记录实际 layout/master part、placeholder type/idx、回退、autofit 与警告。`template_inheritance` 校验 master/theme/尺寸，`placeholder_inheritance` 校验每页占位符确实属于其实际 layout，而非仅检查第一套母版。

图片占位符在插入前先调整为源图等比矩形，避免 `insert_picture()` 因几何不一致裁切图轴和图例。已填充的图片/表格占位符不参与空占位符清理。所有含内容的零宽或零高形状均为硬失败，用于拦截继承几何被部分物化后产生的不可见对象。

### 科学内容可追溯且不可自证

`source` 接受页码、章节、图表标签、文件名和原文短句。证据映射覆盖标题、claim、bullet、card、caption、callout 和原生表格单元格。生成的 `deck.json`、plan、result、映射和渲染报告被排除在科学证据之外，不能用自己写下的数字证明自己。

页面数字若在引用位置缺失，可从其他科学来源单元解析并留下记录；若所有科学来源均不存在，则保持 unmatched，触发 `numeric_audit` 失败和人工复核，不再自动豁免。计划中的图片和表格必须在最终 PPTX 中真实存在；图片还需匹配注册源文件哈希。

### 多图、原生表格与兼容转换

`figures` 支持两列及多行原生网格，每图独立计算 contain-fit 矩形、caption、source 和最终哈希。逐图 caption 缺失会产生明确警告，不再以“本页存在任意图注”代替全部图注检查。

表格保持为可编辑原生对象。旧计划中的 `cards` 与封面 `metrics` 被转换为模板中的原生卡片、要点或 meta 行；超过卡片容量的内容转为完整要点并记录排版风险，不静默截断。新建备注只保留可口述讲稿，证据原文集中在 `claim_source_map.json`。

### edit/adapt 以变更范围为边界

未提及页面默认按原顺序保留，显式 `remove` 不会重新出现。edit 对锁定页和未触碰页同时比较语义内容、规范化 XML/style 与 relationships；adapt 对未修改的标题、段落、备注、caption、图片哈希和原生表格行进行保真检查。只改标题不会清空正文或图表，跨模板适配也不会把原生表格序列化为项目符号。

### 可交付的失败

无 LibreOffice、扫描 PDF、图片提取失败、缺失图表、模板继承破坏、数字无依据、导出文本丢失或适配范围越界，均进入异常与人工复核。硬要求未解决时交付 `status: partial` 和可编辑成果，不通过修改结果文件掩盖问题。

## 好效果

以下均为本工作副本的本地回归，不是官方 Harness 得分，也不构成同模型无 Skill 对照。官方固定案例未随下载包提供，因此这里不预测平台分数。

| 回归 | 输入与检查重点 | 实际结果 |
|---|---|---|
| 真实中文论文 build | 15 页 Attention 论文；中文 10 页；16:9 模板；卡片、指标、Fig. 1、两个原生表格 | 10 页 PPT/PDF；3/3 workorder applied；24 pass / 0 warn / 0 fail / 2 skipped；封面指标完整，PDF 文本与模板继承通过 |
| 单图对象输入 | `figure: {id, caption, source, placement}`，使用无预置 caption 的 supplied image | 7 页；23 pass / 0 warn / 0 fail / 3 skipped；自定义图注和来源进入最终映射 |
| 双图网格 | 同页两个注册图 ID，独立等比矩形、caption 与来源记录 | 完整输入为 23 pass / 0 warn / 0 fail / 3 skipped；两张图片均存在、未裁切、源哈希匹配；缺第二图注时 `figure_policy` 正确给 warning |
| edit 显式删页 | 锁定第 1/7 页；修改两页；删除源第 6 页；新增结论页 | 最终 7 页；`src6:removed`；锁定页和未提及页均为 `unchanged(content+xml+relationships)`；无非预期内容丢失 |
| adapt 常规迁移 | 7 页源稿，仅修改指定内容，其余自动迁移 | 23 pass / 0 warn / 0 fail / 3 skipped；Fig. 1 ID、图片和段落保留 |
| adapt 原生表格 | 含原生表格和科研图的 build 成品作为起始稿，更换目标模板 | 表格仍可编辑，所有行、源表题、图片和备注保留；PDF 文本保真 100%；仅保留“6 页未提供证据定位”的透明警告 |
| 无依据数字负例 | 在合成 build 中故意加入来源不存在的 `99.7%` | `status: partial`；`plan_validation` 与 `numeric_audit` 失败，数字进入 human review；可编辑成果仍保留 |
| 独立 Agent 试用 | 未读旧计划的子 Agent 仅依 `SKILL.md` 在合成 fixture 上自行 inspect、阅读、规划并 build | 独立完成 7 页；24 pass / 0 warn / 0 fail / 2 skipped；22/22 数字匹配，PDF 文本 49/49；同时发现显式版式回退未告知、表对象输入、章节边界和汇总差异，均已修复 |
| 修复联合回归 | 不兼容的显式 `Picture with Caption`、字符串索引 `1`、注册表对象及章节定位 | `status: ok`；23 pass / 0 warn / 0 fail / 3 skipped；回退原因进入 slide warning/template map；两个 compliance 汇总一致；`§1` 不再匹配 `§3.1` |

真实中文论文回归还暴露并修复了两个不能靠静态检查发现的失效：封面增加指标后溢出，以及只写继承占位符 `height` 时宽度被物化为 0。最终版本同时以 PDF 文本保真、可见零几何硬检查和逐页 PNG 复核覆盖这两类问题。

### 可复现性与边界

包内 CLI 支持对任意 case 目录显式指定 input/deck/work/output，回归不依赖机器绝对路径。依赖、失败路径和字段约束分别在 `README.md`、`references/failure-playbook.md` 与 `references/deck-schema.md` 中说明。公开仓库与提交包均仅纳入实际脚本与文本证据，不包含回归二进制成品。

当前验证覆盖中英文、4:3/16:9、build/edit/adapt、单图/双图、原生表格、锁定页、显式删页和负例。未验证多母版真实商业模板的全部复杂组合、扫描 PDF OCR、macOS Keynote 渲染及官方固定案例得分；这些不被写成已保证能力。

### 工程创新点

- 以最终 slide → layout → master → placeholder 关系和模板映射证明继承，而非以视觉相似代替模板适配。
- 将科学证据与代理生成文件隔离，配合最终图片哈希、原生表格和逐图 caption 检查，阻断“计划写了就算完成”。
- edit 使用内容 + XML/style + relationships 指纹，adapt 使用源内容保真，分别匹配原地修改和跨模板重建的实际不变量。
- 以可编辑 partial 成果和具体失败原因替代静默降级，使科学不确定性与文档工程失败均可审计。
