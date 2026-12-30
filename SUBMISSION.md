# SUBMISSION — `weekly-skill`：真实模板约束下的学术迁移与证据审计

**定稿版本：2.5.0（2026-12-30，本地候选，未发布、未提交）。** 本提交物是可安装 Skill，根目录为 `SKILL.md`，评测安装路径为 `/skills/weekly-skill`。包内仅含 UTF-8 文本，不含二进制、账号凭证、预制正式答案或符号链接。独立公开仓库地址见 `GITHUB_URL.txt`，仓库用于审阅同版脚本与文本证据；仓库当前停在已提交的 2.3.0 提交。2.2.0 以真实模板约束下的学术 deck 迁移/适配为主问题，同时保留从论文生成和定向 edit；2.3.0 在不改变任何既有判定的前提下补齐页级可核验标准、版式策略与对比度守卫、批量一致性审计、计划预检、合同字段解析与三分类不确定性；2.4.0 针对 2.3.0 的官方评测结果把交付表面恢复为紧凑形态（`result.json` 228,288 → 122,809 bytes，`SKILL.md` 30,823 → 27,506 bytes，删除数值型断路器与冗余的逐页规则文件），同时保留 2.3.0 的全部机械能力；**2.5.0 把指令面改写为协议体**（`SKILL.md` 27,506 → 13,925 bytes：硬规则、编号流程、内容规则、按真实 check id 的校验表、失败处置表、预算），新增 `assets/deck.schema.json` 机器可读契约与 `inspect` 生成的 `work/deck.template.json` 脚手架，把每个 PDF 源页渲染为 `work/source_pages/` 供模型查看，对作者写入的文本强制显式拟合并新增 `no_autofit` 检查，并在导出后做第二次独立导出比较（`independent_rerender` → `output/independent_audit.json`）；建议性审计不再重复写入 `exceptions`。

## 好任务

本题真正困难的不是“生成几页像 PPT 的文字”，而是：给定一个真实的 master/layout-based 模板与已有学术 deck，在不破坏母版、版式、主题和页脚几何，不丢失原图、原生表格、备注与来源，也不把未授权页面改写的前提下，把内容重新组织成可讲的页序。通用 LLM 常把段落重新贴进默认模板，母版继承只是视觉近似；裸 python-pptx 脚本能写入文本框，却很难稳定证明占位符属于实际 layout、图表等比、数字有证据、导出后文本仍在；模板工具又往往只解决配色，不留下可读回的页级证据。

因此本作品把问题收窄为 **模板约束下的学术迁移/适配 + 页级科学溯源**：模型只负责阅读证据、组织主张和写讲稿；确定性脚本负责真实模板继承、占位符绑定、原生图表表格、数字审计、导出读回和失败披露。从论文生成新 deck 作为同一管线的扩展模式，不另造一套视觉系统。

## 好作品

主路径是 **template-constrained migration/adaptation**：`inspect` 同时读取目标模板与起始 deck，确认 mode、页数、锁定页、原图/表格/备注与 layout；模型只写一份 `deck.json`，`build` 在目标模板上保留或重建实际页面，`review` 只可选地追加哈希绑定的视觉元数据。若输入是从论文生成的新 deck，则复用同一计划、证据和验证管线；定向 edit 则原地保留未触碰页。不得用“看起来像模板”的自定义视觉系统绕过真实模板继承。

### 四步、一个计划文件

```bash
python3 /skills/weekly-skill/scripts/ppt.py inspect
# 阅读 work/reading_pack.md 与 work/paper.txt，写 work/deck.json
python3 /skills/weekly-skill/scripts/ppt.py preflight   # 亚秒级、仅建议、恒返回 0
python3 /skills/weekly-skill/scripts/ppt.py build
# 实际查看 montage/必要单页，写哈希绑定的 work/visual-review.json
python3 /skills/weekly-skill/scripts/ppt.py review
```

`inspect` 解析 workorder、精确页数、锁定页、模板/起始稿、图表资产与来源文本，生成阅读导航、layout gallery、证据索引和 `result.json` 骨架。`preflight` 在渲染前校验计划：页数、标题、讲稿、逐页与逐数字定位符、图表 ID 是否注册、图文混排、layout 选择器、workorder 记录完整性；它只打印修复提示并写入 `work/preflight_report.json`，不阻塞构建、不改变状态，`build` 在缺少报告时会自动执行。`build` 将一页一个对象的计划转换为实际 deck，并输出 PPTX、PDF、PNG/montage、证据映射、模板映射、版本差异和机械合规结果。模型读图后，`review` 应用绑定当前 PPTX/montage 哈希的页级视觉审核，不重渲染、不新增版本；机械通过与视觉通过分别记录。

### 2.5.0：指令面、源页可见性与独立重渲染

- **协议体指令面**：`SKILL.md` 27,506 → 13,925 bytes。硬规则 8 条、编号流程 7 步（含精确命令与要读写的文件）、内容规则表、校验表（按真实 check id 列出强制内容与容差）、失败处置表、预算（64 请求 / 900 s，700 s 停止开新工作，保留 ≥180 s 给导出、逐页查看与 review）。实现细节下沉到 `references/`。
- **机器可读契约与脚手架**：`assets/deck.schema.json`（JSON Schema 2020-12，含 `figures` 与 `table` 互斥约束）；`inspect` 生成 `work/deck.template.json`，预填页数、role 建议、workorder 指令标记、锁定页标记与图表候选，模型只替换 `_todo`（`_` 前缀键被转换器忽略）。
- **源页可见性**：`inspect` 把每个 PDF 源页渲染为 `work/source_pages/<source>/page-NN.png`（110 dpi）并生成 `contact-sheet.png` 与 `work/source_pages.json`；`brief.md` 明确要求在写定位符、图注或 bbox 之前先打开对应源页。
- **显式拟合**：标题占位符、正文占位符复用与 bullets 文本框写入 `MSO_AUTO_SIZE.NONE`，作者文本不再继承版式 `normAutofit`；新增 `no_autofit` 检查，slide 部件零 AutoFit 为 pass，模板自带部分只披露（模板部件必须逐字节一致）。
- **独立重渲染**：`build` 导出后对交付 PPTX 做第二次独立导出，逐页比较可见文本（相似度 ≥ 0.99）与预览像素（通道差 > 8 的像素占比 ≤ 0.5%），写入 `output/independent_audit.json` 并登记 `independent_rerender`；不通过只产生 warn 与异常，从不改变根状态。
- **建议性审计不再重复登记**：`advisory_findings` 已完整披露的测量不再写入 `exceptions`，避免一次正确交付在异常列表里看起来像有缺陷。

### 模板是结构权威

脚本按所有 master 的全局顺序枚举 layout，支持精确名称、全局序号和 `M<n>:name`。最终每页记录实际 layout/master part、placeholder type/idx、回退、autofit 与警告。`template_inheritance` 校验 master/theme/尺寸，`placeholder_inheritance` 校验每页占位符确实属于其实际 layout，而非仅检查第一套母版。

图片占位符在插入前先调整为源图等比矩形，避免 `insert_picture()` 因几何不一致裁切图轴和图例。已填充的图片/表格占位符不参与空占位符清理。所有含内容的零宽或零高形状均为硬失败，用于拦截继承几何被部分物化后产生的不可见对象。

### 科学内容可追溯且不可自证

`source` 接受页码、章节、图表标签、文件名和原文短句。证据映射覆盖标题、claim、bullet、card、caption、callout 和原生表格单元格。生成的 `deck.json`、plan、result、映射和渲染报告被排除在科学证据之外，不能用自己写下的数字证明自己。

页面数字在引用位置缺失时，只生成带 evidence/locator/quote 的候选建议，不自动附到 claim、bullet 或 slide；模型必须核对主体、指标、数据集、条件和单位后，显式填写具体 `source`。若科学来源不支持该数字，则保持 unmatched，触发 `numeric_audit` 失败和人工复核，不再自动豁免。计划中的图片和表格必须在最终 PPTX 中真实存在；图片匹配注册源文件哈希，原生表格逐单元格和 caption 读回核验。

### 多图、原生表格与兼容转换

`figures` 支持两列及多行原生网格，每图独立计算 contain-fit 矩形、caption、source 和最终哈希。逐图 caption 缺失会产生明确警告，不再以“本页存在任意图注”代替全部图注检查。

表格保持为可编辑原生对象。旧计划中的 `cards` 与封面 `metrics` 被转换为模板中的原生卡片、要点或 meta 行；超过卡片容量的内容转为完整要点并记录排版风险，不静默截断。新建备注只保留可口述讲稿，证据原文集中在 `claim_source_map.json`。

### edit/adapt 以变更范围为边界

未提及页面默认按原顺序保留，显式 `remove` 不会重新出现。edit 对锁定页和未触碰页同时比较语义内容、规范化 XML/style 与 relationships；adapt 对未修改的标题、段落、备注、caption、图片哈希和原生表格行进行保真检查。只改标题不会清空正文或图表，跨模板适配也不会把原生表格序列化为项目符号。

### 可交付的失败

无 LibreOffice、扫描 PDF、图片提取失败、缺失图表、模板继承破坏、数字无依据、导出文本丢失或适配范围越界，均进入异常与人工复核。硬要求未解决时交付 `status: partial` 和可编辑成果，不通过修改结果文件掩盖问题。

### 2.3.0：页级可核验标准、版式策略与批量一致性

本节全部为**只增不改**：`finalize._derive_delivery_status` 只要存在 `fail` 即返回 `partial`，因此新增检查一律只产生 `pass` / `warn` / `not_executed`，且不进入 `hard_ids`；`slides[]` 保留原有全部键，只增加新键；`result.json` 不再压缩。

- **版式策略与对比度守卫**：`assets/layout-policy.json`（`layout-policy/v1`）集中定义正文 14 pt、标题 20 pt、图注/标签/表格 10 pt 的下限，标题最多 2 行，对比度 4.5:1（大字 3.0:1），图片短边 144 pt，等比容差 0.03，几何容差 1%，备注最少 10 字符与重复率 0.8；优先级为 `max(模板基准字号, 策略下限)`，策略从不收紧模板，也不用于无限缩小内容。渲染侧新增 `_readable_text_color`：仅在实测对比度不足时把文字颜色向黑/白混合到刚好达标，**从不改变字号与几何**。
- **批量一致性审计**（`geometry-report.json`，`batch-audit/v1`）：标题/页脚/页码矩形与页面尺寸一致性、空占位符残留、图片等比与短边、逐页字号阶梯与下限、声明字体与 PDF 嵌入字体（含东亚字体替换）、全部实测对比度对。所有 finding 的 severity 恒为 `warn`。
- **逐页金标准**（`page-gold.json`）：每页给出 `must_have`、来源锚点与逐条检查（规则、阈值、定位符、可接受范围、实测值、状态、不确定性），状态只取 `pass`/`warn`/`not_executed`，无法测量时降级并写明原因；`ghost_deck.md` 只保留有序标题，用于标题叙事测试。
- **模板规则映射**（`template_rule_map[]`）与**字体/颜色/版式映射**：逐页记录模板提供的 layout、占位符与主题，应用后的绑定、回退、autofit、警告与理由；映射块给出模板原始值、应用值与理由。
- **六要素覆盖**（论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染）、**三分类不确定性**（`[material_missing]` / `[cannot_judge]` / `[run_failed]`，并附结构化 `uncertainty_detail` 与 `missing_information`）、**合同字段解析**（未知字段按结果、产物或诚实 null 解析，null 必带 `null_reasons`，并给出 `output_contract` 镜像与字段来源）。
- **原生图表披露**：起始稿中已存在的 PowerPoint 原生图表对象会被保留，并以 `native_chart_inventory` 警告级别披露其数据未被本 Skill 重渲染或复核；计划中新建的原生 `chart` 仍按 `CHART_UNSUPPORTED` 硬失败，不静默丢弃。
- **预算协议**：SKILL.md 顶部给出 64 请求 / 900 s 预算下的执行顺序与熔断（48 请求或 700 s 即停止打磨并交付当前完整状态），并列出六类异常的必需行为。

## 好效果

以下合成与本地回归的基础是 **2026-12-29 的 2.0.0 定稿**；2.1.0 增加结果合同/审阅附件，2.2.0 将 root 状态与可选视觉元数据解耦、增加模板保护部件字节审计，并收窄主问题叙事。运行环境为 Python 3.12.10 与 LibreOffice 26.8.4.1。完整 `next-fix/tests` 发现套件在两个 LibreOffice 集成开关均启用后，实际 unittest 结果为 **Ran 67 tests，OK，无 skip（105.127 s）**，包含 readability、真实 LibreOffice 表格、视觉审核、pairing/no-op 集成，以及 `sources` 基线、紧凑映射、结构化讲稿、审阅附件、模板字节审计和起始 deck 模式推断测试。这里只采用 unittest 的实际输出，不采用主 Agent shell 管道对 stderr 的误标，也不声称 shell exit 0。

### 六案例最终结果

六个全新且双向绑定的 work/output 对使用旧原始计划的新副本；输入适配均记录在各案 `input-adaptations.json`，不计作官方结果。下表的 compliance 顺序为 pass / warn / fail / skipped：

| 本地案例 | 页数 | mechanical / visual / root | compliance | 实际核验摘要 |
|---|---:|---|---|---|
| build-clean 合成正例 | 7 | ok / pass / ok | 24 / 0 / 0 / 3 | 显式 applied 1/2/3；原生表 5×3 单元格与 caption 精确；Fig.1 源哈希一致；无视觉 issue |
| 多 figure 合成正例 | 7 | ok / pass / ok | 24 / 0 / 0 / 3 | 两图独立 caption、零裁切、等比且源哈希一致；终稿保留一项源图内部字号的非阻塞视觉 warning |
| edit remove | 7 | ok / pass / ok | 24 / 1 / 0 / 2 | `src6:removed`；源 1/4/5/7 页 content+XML/style+relationships 不变，锁定 1/7 页通过；warning 是 fixture 未给总页数 |
| adapt | 7 | ok / pass / ok | 24 / 0 / 0 / 3 | 7 个源页未修改内容、notes、caption、图像哈希和原生表行均保留；源第6页已有省略号标题未擅改并作视觉 warning |
| 真实中文 Attention（本地论文） | 10 | ok / pass / ok | 25 / 0 / 0 / 2 | 直接使用原始 `deck.json`，仅新增 instructions，未二次归一化 `slide_plan.json`；Fig.1 哈希一致；第6/7页两个原生表全单元格和 caption 精确 |
| 99.7% 无来源负例 | 7 | partial / pending / partial | 22 / 0 / 2 / 3 | 仅 `plan_validation`、`numeric_audit` 失败；unmatched=1，resolved/suggestions/exemptions 均为空，不要求视觉通过 |

五个正例均在 build 后实际查看 montage，必要时查看全尺寸页，再写入 `reviewer=model`、覆盖所有实际页且绑定当前 PPTX/montage 哈希的 `work/visual-review.json`。`review` 前后 PPTX/PDF/montage、版本和 change-record 内容不变；修复后重复 build 均保持 no-op，版本和 change round 不增加。独立终稿读回还核对了 output_contract、模板指纹/尺寸、表格终稿、figure caption/哈希/等比/零裁切，以及两个 compliance 汇总的一致性。

真实视觉审核发现过两项阻塞问题：双行 callout 的末行溢出底色，以及多图页源图文字过小。前者在 `deck.py` 中最小修复为按文本框上下 margin、paragraph space-after 和行高计算 band，并对超长 callout 显式 overflow；后者通过本地输入副本移除重复 key/callout、扩大媒体区。两案均重新 build、重新读图和重新 review；v1 issues 记录保留，未伪写 pass。

### 独立 fresh-agent-v2 与第二版最终真实复核

- 独立 `fresh-agent-v2` 使用本地真实 Attention 论文和目标模板完成 10 页：root / mechanical / visual = **ok / ok / pass**，compliance = **25 / 0 / 0 / 2**。实际查看 montage 和 10 个全尺寸页；记录一项第3页原图内部标签偏小的非阻塞视觉 warning，无未解决 error。证据为 `next/fresh-agent-v2/output/result.json` 与 `next/fresh-agent-v2/work/visual-review.json`。
- 本次最终真实复核把独立原始 `fresh-agent-v2/work/deck.json` 逐字节复制到新证据目录（SHA-256 均为 `f129930c11e79d162424a420e0189da5ec1f41ab6d1a4a32ff705afc99543c42`），直接用于唯一一次 build；没有修改原始独立计划，也没有手工二次归一化 `slide_plan.json`。
- 新 work/output 的真实 inspect 将三个整数 workorder index 分别解析为目标 **4 / 6 / 7**，`target_source` 均为 `index`，仅 **lock 7**，unmapped 为空。build 的数字审计为 46 checked / 42 matched / 4 years_exempt / **0 unmatched**；workorder 三项均 applied 到 4/6/7；第6/7/8页三个原生表的单元格与 caption 全部读回一致；模板指纹和尺寸一致，placeholder、静态 QA、PDF/PNG、文本完整性和机械总检查均通过。
- build 后正常处于 mechanical ok / visual pending；随后实际用 `read_image` 查看当前 montage 的全部10页及 slide-03、04、06、07、08、09、10 全尺寸 PNG，写入绑定当前哈希的真实 visual-review，再运行 review。最终 root / mechanical / visual = **ok / ok / pass**，compliance = **25 / 0 / 0 / 2**；仍只有第3页一项非阻塞视觉 warning，无 error 级问题，因此没有为视觉效果修改 plan 或功能代码。
- review 前后 21 个受监视文件的 bytes/SHA-256 全部一致；PPTX/PDF/PNG、版本快照与 diff 的 mtime 也不变，版本保持 v1、change round 保持 1。output 下 `versions.json` 与 `change_records.json` 两个镜像仅刷新 mtime，内容和哈希不变，已单独披露。终稿 PPTX SHA-256 为 `c9755d592981e0c5261b409f7a942fe44e81930bb9a022506ef6394b14ffb378`，montage SHA-256 为 `c156215099a0779ed373fac4181ed813515d1e8809e7c8375c960ef55381190b`。
- 2.2.0 在同一真实计划上重新构建，build 后 `result.json` 为 **99,793 bytes**；随后执行一次没有视觉记录的 `review`（返回 0）后为 **100,014 bytes**：root / mechanical / visual = **ok / ok / pending**，`visual_review.blocking=false`，顶层 `sources` 为1条论文记录，compliance = **25 / 0 / 0 / 2**。模板保护部件读回 **25/25 全部保留**（最终包另含3个新建 notesMaster/theme 部件，全部列明为允许新增）；结果保留10页 content map、179个定位索引和60条主张的最佳摘录，完整映射仍在 `claim_source_map.json`。本次 PPTX SHA-256 为 `deeb26baaab15e395b6cd7f9e9495d88d6ad25917393a936447c322e3e3c6bda`，montage SHA-256 为 `21ca4ebd5531d5cfc3beb9c4bc37a10c60e260952906990cb18d552ac0a7faa1`。
- 候选同时新增 `evidence-map.md`、`evidence-map.json`、`speaker-notes.md`、`verification.json` 和 `template-verification.json` 五个确定性审阅附件，均从最终 PPTX/PDF、模板映射和证据记录读回生成；`notes` 现在也接受 `transition/emphasis/backup/limits` 结构化讲稿对象。

### 2.3.0 本地验证（已提交为 Attempt 198606，得分 56.3333）

以下数字均来自本地实际运行输出，回归二进制与日志不进入提交包。

- 全量 unittest：**101 项，OK，1 项 skip**（真实原生表集成使用另一开关）；启用 LibreOffice 集成开关后，build → no-op → 新 review → edit 全链路通过。
- 真实 10 页 Attention 案例（逐字节复用独立 `fresh-agent-v2/work/deck.json`，未二次归一化，全新 work/output 对单次 build）：root / mechanical / visual = **ok / ok / pending**，compliance = **32 / 0 / 0 / 2**，`result.json` **228,288 bytes**，`preflight` = `SPEC_PREFLIGHT_OK`（0 warning）。
- 批量审计 `all_pass=true`，仅 11 条信息级 finding（10 条 `font_size_inherited`、1 条 `ea_font_substituted`：导出 PDF 的 CJK 字形由 NotoSansSC 渲染，PPTX 仍保留主题字体名，已在 `font_audit.ea_substitution` 中披露）。
- 对比度最小实测值由 2.2.0 同一计划的 **3.58:1**（12 处不达标）提升到 **4.68:1**（0 处不达标），字号与几何未变。
- 逐页金标准：**81 pass / 0 warn / 39 not_executed**；`not_executed` 均为该页不存在对应对象或无实测对比度对，逐条写明原因，无一条伪造为通过。
- 新增七项检查（`batch_consistency`、`font_size_floor`、`contrast_policy`、`figure_geometry`、`native_chart_inventory`、`action_titles`、`language_matches_task`）在该案例上全部 `pass`，未新增硬失败，未出现 ok→partial 回归。
- 包检查：35 个文件、约 1.09 MB（上限 50 个文件 / 2 MB）；文本扩展名白名单、UTF-8、Python 语法、SKILL.md frontmatter、SUBMISSION 三节、`GITHUB_URL.txt` 与凭证扫描全部通过。

### 2.4.0 本地验证（未发布、未提交）

以下数字均来自本地实际运行输出，回归二进制与日志不进入提交包。

- 全量 unittest：**101 项，OK，1 项 skip**；启用 LibreOffice 集成开关后全链路通过。
- 真实 10 页 Attention 案例（逐字节复用独立 `fresh-agent-v2/work/deck.json`，全新 work/output 对单次 build）：root / mechanical / visual = **ok / ok / pending**，**compliance = 25 / 0 / 0 / 2**（与 2.2.0 的合规账本完全一致），`advisory_findings` = 7 项全 pass，`result.json` **124,655 bytes**（2.3.0 为 228,288 bytes，2.2.0 为 100,014 bytes），`preflight` = `SPEC_PREFLIGHT_OK`（0 warning）。
- 起始稿路径回归（注入含 1 个原生图表的起始稿）：`status=ok`、`compliance = 25 / 0 / 0 / 2`、`advisory_findings` 含 1 条 warn（`native_chart_preservation`）、`template_relation=different_design`、`native_chart_preservation={starting:1, delivered:0, dropped:1}`、`NATIVE_CHART_DROPPED` 异常、`result.json` 119,873 bytes；新增检查未改变根状态。
- 夹具回归（全新配对 `inspect` + 夹具自带 `deck.json`）：`adapt` = ok/ok、compliance **24 / 0 / 0 / 3**、`template_relation=same_design`；`multifigure` = ok/ok、compliance **24 / 0 / 0 / 3**、advisories 2 条 warn（`font_size_floor`、`figure_geometry`）；负例 `unsupported-99-7` = partial/partial、compliance **22 / 0 / 2 / 3**，失败项仍为预期的 `plan_validation` 与 `numeric_audit`，未新增硬失败。
- 批量审计 `all_pass=true`（11 条信息级 finding）；对比度最小实测值 **4.68:1**（2.2.0 同一计划为 3.58:1），字号与几何未变。
- 逐页金标准：**81 pass / 0 warn / 39 not_executed**；`not_executed` 逐条写明原因，无一条伪造为通过。
- 紧凑化：`slides[]` 恢复 2.2.0 形状（9,266 bytes）；`page_gold_standard` 内联改为 `page_gold` 摘要并指向 `page-gold.json`；`template_rule_map` 改为摘要并指向既有 `template_map.json`（不再写第二个逐页规则文件）；删除 `output_contract` 镜像（保留 `null_reasons` 与 `contract_field_sources`）；`contrast_audit`/`font_audit`/`layout_policy` 改为摘要加报告路径；审计测量整体移入 `advisory_findings`。新增键全部位于 `result.json` 尾部，前导顺序与 2.2.0 一致。
- 包检查：35 个文件、约 1.11 MB（上限 50 个文件 / 2 MB）；文本扩展名白名单、UTF-8、Python 语法、SKILL.md frontmatter、SUBMISSION 三节、`GITHUB_URL.txt` 与凭证扫描全部通过。

### 可复现性、已知评测状态与边界

六案例 2.0.0 证据位于 `next/regression/v2-complete-20261229-003741/`；当前 67 项 unittest 日志位于 `next-fix/unittest-v22-final.log` 与 `unittest-v22-final.stderr.txt`；2.2.0 build-only 真实复核位于 `next-fix/regression/v25-real/`，其 `result.json` 绑定当前 PPTX/montage 哈希并保留 pending 视觉元数据。这些回归二进制和日志均不进入提交包。包内 CLI 支持显式 input/deck/work/output，依赖、失败路径和字段约束见 `README.md`、`references/failure-playbook.md` 与 `references/deck-schema.md`。

**已知官方评测状态：** 第一版早期 Attempt **186256**、**197783** 为 `evaluation_error`；第一版重新提交的 Attempt **198453** 最终得 **24 分**。第二版 Attempt **197883**（`ARMI:2612.000189`）最终得 **57 分**，状态 `scored`、`scoreIsFinal=true`、`outcome=partial`，`harbor_errors=0`。2.2.0 以 Attempt **198518** 提交，最终得 **65.3333 分**（`scored`、`scoreIsFinal=true`、`outcome=partial`、`harbor_errors=0`），评语为 “Solid — refine for a more complete and rigorous solution.”。2.3.0 以 Attempt **198606** 提交，最终得 **56.3333 分**（`scored`、`scoreIsFinal=true`、`outcome=partial`、`harbor_errors=0`），评语档位为 “Partial credit — push your agent for a more complete, genuinely-derived solution.”，较 2.2.0 下降 9.0 分；平台只返回聚合分，无逐案例/逐维度明细。2.4.0 为针对该结果的本地候选，**未发布、未提交，没有 2.4.0 的官方成绩**；本文件不声称任何未取得的分数。

当前本地覆盖中英文、4:3/16:9、build/edit/adapt、单图/双图、原生表格、锁定页、显式删页、负例、视觉审核和 no-op。多图源图内部文字仍小于正文、adapt 起始稿已有省略号标题，真实 Attention 第3页原图内部标签偏小，均已透明披露。未验证多母版真实商业模板的全部复杂组合、扫描 PDF OCR、macOS Keynote 渲染及官方固定案例；这里没有官方分数或可提交性保证。

### 工程创新点

- 以最终 slide → layout → master → placeholder 关系和模板映射证明继承，并对参考模板的 master/layout/theme/notesMaster 部件做 SHA-256 字节级审计，而非以视觉相似代替模板适配。
- 将科学证据与代理生成文件隔离，配合最终图片哈希、原生表格和逐图 caption 检查，阻断“计划写了就算完成”。
- edit 使用内容 + XML/style + relationships 指纹，adapt 使用源内容保真，分别匹配原地修改和跨模板重建的实际不变量。
- 以可编辑 partial 成果和具体失败原因替代静默降级，使科学不确定性与文档工程失败均可审计。

### 创新边界（相对已有方案）

- **通用 LLM 直接排版**：能写出像 PPT 的文字和配色，但母版/版式只是视觉近似，图号与证据容易脱节；本 Skill 保留参考模板保护部件字节，逐页读回实际 layout/placeholder，并让每个主张挂到可定位原文。
- **裸 python-pptx / 模板工具的浅层套用**：能写文本框和复制模板，但字号、图表等比、表格单元格、备注分离和导出文本保真靠人工；本 Skill 把这些变成确定性的构建与读回检查，失败会落到具体 check 与异常。
- **商业演示工具**：交互式、上手快，但通常产出私有或位图工程，批量一致性与页级证据链不可复跑；本 Skill 交付可编辑 PPTX、真实 PDF/PNG、模板映射、证据映射和版本记录，不替代科学结论审查或重新作图。
- **相邻课题**：本课题只负责把论文/研究材料变成可讲、可核验、可编辑的学术演示；不负责科学发现、科研绘图重绘或写作润色。
