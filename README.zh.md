[🇷🇺 Русский](README.md) · [🇬🇧 English](README.en.md) · 🇨🇳 中文 · [🇪🇸 Español](README.es.md)

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark-zh.png">
  <img src="assets/logo-light-zh.png" alt="SUPERSTACK" width="620">
</picture>
</p>

### 不经证明，绝不说“完成”的 AI 智能体

**用你自己的话描述产品。得到一个能运行的版本，以及打开它的地址。宣布完成的是检查程序，而不是模型。**

[![version](https://img.shields.io/badge/version-0.19.2-1f6feb)](.claude-plugin/marketplace.json)
[![tests](https://img.shields.io/badge/tests-3327-2ea043)](tests)
[![mutations](https://img.shields.io/badge/mutations-1193-8957e5)](tests/mutations/)
[![python](https://img.shields.io/badge/python-3.8%2B-3776ab)](#系统要求)
[![dependencies](https://img.shields.io/badge/dependencies-none-555555)](#系统要求)
[![license](https://img.shields.io/badge/license-MIT-97ca00)](LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757)](#快速开始)
[![build](https://github.com/edvardgrishin27/superstack-plugin/actions/workflows/gates.yml/badge.svg)](https://github.com/edvardgrishin27/superstack-plugin/actions/workflows/gates.yml)

## 你能得到什么

SUPERSTACK 是一个插件。你写一句话，比如
*“我想要一个可以预约理发的网站”*，就能得到一个能运行的版本。不需要会编程。
最后你会收到一份报告，其中 **“如何打开”** 一节给出成品的链接。

插件可以在三个程序里使用。

- **Claude Code。** 安装方法见下面的“快速开始”。
- **Google Antigravity。** 2026 年 12 月 5 日完成了从需求到成品网站的实际运行，并通过全部检查。安装说明在 `plugins/superstack/hosts/antigravity/INSTALL.md`。
- **DeepSeek Harness。** 同一天完成了同样的实际运行，也通过全部检查。安装说明在 `plugins/superstack/hosts/deepseek/INSTALL.md`。

Codex 的插件包已完成，安装说明在 `plugins/superstack/hosts/codex/INSTALL.md`。

徽章上的数字由发布脚本根据完整检查的结果自动写入。完整的技术说明见
[英文版](README.en.md)。

## 它解决什么问题

AI 智能体写代码很快，但什么时候算“做完”，由它自己决定。熟悉的麻烦就从这里来。
SUPERSTACK 用单独的机制解决每一个问题，每个机制都在一个你可以打开查看的文件里。

| 通常出什么问题 | 怎么解决 |
| --- | --- |
| 智能体说“完成了”，网站却打不开 | 项目的自动检查通过，工作才算关闭，聊天里的话不算数。连续三次失败后，智能体会停下，“没修好”会写在报告第一行。做好的网站会自动打开 |
| 需求做着做着丢了一半 | 你的原话被逐字记录，每条需求都有编号。只有用你自己的话才能删掉一条需求 |
| 审查者拿着构建时用的同一份计划审查，自然挑不出问题 | 验收智能体只看到你的原始请求和改动，拿不到计划 |
| 智能体替你决定计划已经批准 | 你对计划说的“好”只取自你自己的消息。你没说之前，不会写代码 |
| 一次修改把原本能用的东西弄坏了 | 每次修改前都会拍快照。一句“恢复原样”就能回去 |
| 不知道进展如何、还剩多少 | 浏览器里有进度页。上面的主数字只统计机器验证过的部分 |
| 网站在真实页面上出毛病 | 做好的网站会在浏览器里打开并检查。文字不溢出、不重叠，图片不破损，过长的名字和价格不会撑坏版面，手机上不用放大。同意勾选框保持正常大小，字体带有俄文字母 |
| 网站看起来像典型的 AI 模板 | 动手之前你先选方向、看设计画板。颜色和字体按原样进入代码。60 条反模板规则在手机和电脑上检查做好的页面，其中 54 条由代码检查，6 条由单独的评审看截图。每个问题都会指出它在页面上的位置 |
| 每次都要重新解释你的品味 | 你的品味（“大标题”“不要卡片”）和你有意定下的例外，会用你的原话记下来。后面的页面都会照着做 |
| 网站把编造的信息当成关于你业务的事实 | 你没说过的事实（资质、地址、价格、评价）要么标注“示例”，要么留作可见的空位。未标注的会被页面检查拦下 |
| 中断之后一切从头开始 | 工作从原来的地方继续。开工前，插件只问只有你知道的事 |
| 回答里全是听不懂的术语 | 回答用简单的语言写成。俄语回答中的术语由代码拦截 |

## 工作时的样子

<p align="center">
<a href="assets/dash-now-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-now-en-dark.jpg"><img src="assets/dash-now-en-light.jpg" alt="编写代码：正在构建哪一部分，还剩多久" width="32%"></picture></a>
<a href="assets/dash-waiting-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-waiting-en-dark.jpg"><img src="assets/dash-waiting-en-light.jpg" alt="需要你：轮到你时，面板会叫你" width="32%"></picture></a>
<a href="assets/dash-done-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-done-en-dark.jpg"><img src="assets/dash-done-en-light.jpg" alt="报告：两部分都经机器验证" width="32%"></picture></a>
</p>

进度面板在 Claude Code 内置浏览器中打开，并自动刷新。左：正在做什么、还剩多久。中：轮到你时面板会提醒你。右：报告，每一部分都经机器验证。这是真实页面，数据来自一次基准运行（报名表单，两个部分），截图已译成英文。深色和浅色主题用一个按钮切换。

<p align="center">
<a href="assets/dash-words-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-words-en-dark.jpg"><img src="assets/dash-words-en-light.jpg" alt="台账：左边是你的原话，右边是机器如何确认" width="100%"></picture></a>
</p>

台账在同一页面。左边逐字记录你的请求，系统推断出的需求单独标注；右边是检查的退出码和时间。“助手自述”的数字单独列出，从不与已验证的数字相加。

## 工作原理

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-it-works-dark.gif">
  <img src="assets/how-it-works-light.gif" alt="SUPERSTACK 检验线。订单箱从请求出发，经过需求印章、执行者、检测台和盲审验收，进入完成托盘" width="100%">
</picture>
</p>

订单箱沿生产线前进。**1** 你的请求，**2** 印章打上带编号的需求，**3** 执行者构建，**4** 检测台，只有指针归零闸门才打开，否则箱子退回执行者，**5** 封闭亭内的盲审验收，验收者只能看到请求单，**6** 完成，链接在报告里。后方是“停”刹车和“恢复原样”的快照卷盘。

从一句话到一个地址，插件走六步。

1. 逐字记下你的话，只问只有你知道的事。谁来预约，重复预约怎么办，客户之后看到什么。
2. 把回答变成需求清单和产品应如何工作的描述。在画布上画出界面，把颜色和尺寸以精确数值写进代码。
3. 展示计划。你说“好”之后才会写第一行代码。
4. 把任务一个一个交给编程智能体。每个任务都从零开始，不带之前对话的包袱。
5. 运行项目自己的检查。检查没通过，工作就不算完成。
6. 请一个独立的智能体只读你的原始请求和改动。它只回答一个问题：做的是不是你要的。

### 出问题时

三句话就能脱困。不需要记任何特殊词。

```mermaid
flowchart LR
    U(["你"]) -- "“恢复原样”" --> O["/oops<br/>先展示会恢复什么，<br/>你同意后再回滚"]
    U -- "“不能用了”" --> X["/fix<br/>找到第一个<br/>断开的环节"]
    U -- "“停”" --> S["/stop<br/>不再开始新步骤，<br/>直到你说“继续”"]
```

## 快速开始

下面是在 Claude Code 中的安装方法。Antigravity 和 DeepSeek Harness 各有自己的安装说明，见 `plugins/superstack/hosts/`。把下面这段文字粘贴给你的 Claude Code，它会自己完成安装。

```
帮我安装 SUPERSTACK。在终端里依次执行下面这三条命令，一次一条，
第一条报错也不要停：

CLAUDECODE= claude plugin marketplace add edvardgrishin27/superstack-plugin
CLAUDECODE= claude plugin marketplace update superstack
CLAUDECODE= claude plugin install superstack@superstack

如果第一条命令回答 "Marketplace 'superstack' is already installed"，
这不是错误，继续往下。第二条命令每次都要执行，它会刷新软件包列表。
CLAUDECODE= 前缀是必需的。不要安装其他任何东西。
完成后用一句话说明已经装好，并告诉用户彻底退出应用（Mac 上按 Cmd+Q）
再重新打开。在同一个窗口里开新对话不行，插件只在启动时读取。
```

也可以在终端里安装。

```bash
claude plugin marketplace add edvardgrishin27/superstack-plugin
claude plugin marketplace update superstack
claude plugin install superstack@superstack
```

然后彻底关闭 Claude Code 再打开，用普通的话写下你想要什么。

## 命令

一共七个。不用记，每个命令也能听懂普通的话。

| 命令 | 也可以这样说 | 做什么 |
|---|---|---|
| `/go` | “我想要一个预约网站” | 把新产品从一句话带到经过检查的版本 |
| `/change` | “改一下按钮”“加一个字段” | 对已经能用的东西做一次小修改，前后各拍一次快照 |
| `/what` | “我在哪”“下一步做什么” | 一行当前状态和一个下一步 |
| `/stop` | “停”，恢复时说“继续” | 一句话暂停，不再开始新步骤。正在进行的工作不会被打断 |
| `/oops` | “撤销”“恢复原样” | 把项目文件夹恢复到修改前的状态，先展示会恢复什么 |
| `/fix` | “不能用了”“又报错了” | 按顺序检查系统各个环节，停在第一个断开的地方，给出一个动作 |
| `/superstack` | “检查我的安装” | 查看你的 Claude Code 配置，未经同意不做任何改动 |

## 与知名工具集的对比

SUPERSTACK 一栏给出了可以打开的文件。其他工具集的数据来自它们 2026 年 12 月 5 日的代码和说明，无法核实的地方会直接写明。对比项按 SUPERSTACK 的承诺选取，所以它在多数行领先；其他工具集更强的地方见最后一行和下表。

| 对比项 | SUPERSTACK | Superpowers | Skills Matt Pocock | Spec Kit |
| --- | --- | --- | --- | --- |
| 为谁而做 | 用自己的话描述产品的人，以及开发者 | 开发者 | 工程师，其说明里这样写 | 开发者和团队 |
| 谁决定“完成” | **退出码**，非零就不结束这一轮；构建中最多重试三次（`hooks/verify-gate.py`） | 模型，依据规则文本 | 模型，依据规则文本 | 模型，核对命令输出 “Converged” |
| 必须让测试失败的故意破坏 | **有**，全部登记在 `tests/mutations/` | 无 | 无 | 无 |
| 工具自身的测试 | **有**，完整测试在干净环境中通过（`tools/gauntlet.py`） | 79 个文件 | 未找到 | 401 个文件，测试的是安装程序 |
| 盲审验收 | **有**，审查者只拿到请求和改动（`tools/blind_accept.py`） | 无，审查者拿到计划 | 无，审查者拿到规格说明 | 无，对照规格、计划和任务 |
| 进度面板上的数字 | **来自文件**，“口头说的”单独列出（`tools/progress.py`） | 没有面板 | 没有面板 | 没有面板 |
| “恢复原样” | **有**，一句话，每个阶段都有快照（`tools/checkpoint.py`） | 通过单独的 git 分支，没有专门命令 | 无 | 无 |
| 一个字就能停 | **有**（`tools/pause.py`） | 无 | 无 | 无 |
| 你的需求清单 | **有**，逐字记录并编号，只能用你的原话删除（`tools/manifest.py`） | 计划中的任务 | 带编号的任务 | 带编号的需求，由模型编写 |
| 怎么开始用 | 装一次插件，然后用七个命令和普通的话 | 插件，技能自动启用 | 插件，每个项目单独设置 | 单独的 Python 程序 `specify`，再逐步执行命令 |
| 设计检查 | **有**，60 条反模板规则，54 条由代码在真实页面上检查，6 条由评审看截图（`tools/craft_check.py`） | 讨论时在浏览器里显示草图，不检查做好的页面 | 无 | 无 |
| 在哪里运行 | Claude Code、Google Antigravity 和 DeepSeek Harness（`plugins/superstack/hosts/`） | Claude Code 和其他智能体 | Claude Code 和其他智能体 | Claude Code 和其他智能体 |

### 什么时候其他工具集更合适

| 你的情况 | 更合适的选择 |
| --- | --- |
| 你用的是上面列表之外的智能体 | 其他工具集也能装进别的智能体 |
| 只需要一种方法，比如测试驱动开发，不需要整条流程 | 选 Matt Pocock 或 Superpowers 里的单个技能 |
| 想自己写规格说明、亲手推进每个任务 | Spec Kit 为此提供了框架 |

## SUPERSTACK 绝不会做的事

- **检查不通过，就不算完成。** 构建中最多重试三次，之后停下并在报告里写明“没修好”（`hooks/verify-gate.py`、`tools/verify.py`）。
- **不在你对计划说“好”之前写代码。** 这个“好”由代码从你的消息记录里确认（`tools/said.py`、`tools/handoff.py`）。
- **不在没有你原话的情况下删掉你的需求**（`tools/manifest.py`）。
- **不删除 Claude Code 的设置。** 用隔离区代替删除，第一次修改前先备份（`tools/apply.py`）。
- **不复制你的密钥**（`tools/apply.py`、`tools/log.py`）。
- **说“停”之后不开始新的步骤。** 正在进行的工作不会被打断（`tools/pause.py`）。
- **不显示没有测量过的数字**（`tools/progress.py`、`tools/sync_public.py`）。

## 系统要求

- **Claude Code**，桌面应用或终端。
- **Google Antigravity 和 DeepSeek Harness。** 两者都在 2026 年 12 月 5 日完成了从需求到成品网站的实际运行，并通过全部检查。安装方法和各程序的差异见 `plugins/superstack/hosts/<程序>/INSTALL.md`。
- **Codex。** 2026 年 12 月 16 日完成了从需求到成品网站的实际运行。安装后需要信任一次 SUPERSTACK 的钩子，并且 Codex 只有在你允许后才会在浏览器中打开页面。进度面板会在应用内、聊天旁边打开。安装说明在 `plugins/superstack/hosts/codex/INSTALL.md`。
- **Python 3.8 或更新版本**，用系统自带的即可。没有第三方依赖。
- **macOS 和 Linux** 已完整验证。Windows 代码已就绪，但还没有做过实际运行。
- 产品用你写的语言回答。部分钩子和工具直接输出的消息是俄语。

## 许可证

MIT，见 [LICENSE](LICENSE)。

设计检查的部分内容基于 Apache 2.0（Impeccable）和 MIT（Emil Kowalski 的 skills）授权的作品，详见 [NOTICE](plugins/superstack/NOTICE.md)。
