# pencil-to-paint-skill

**把一个主题做成「3D 铅笔素描，在重鼓上炸成厚涂颜料」的卡点短视频。** 给 Claude Code 和 Codex 用的 Skill。

*An agent skill for Claude Code and Codex that turns a topic into a beat-synced short video: a 3D pencil-sketch world that bursts into thick impasto paint on every heavy drum hit. Rendered with Three.js + GLSL in headless Chrome, encoded with FFmpeg. No Blender, no image or video generation models. The agent answers in your language.*

![自带示例《一盏灯》的八个瞬间](docs/demo.jpg)

你只管说想做什么、在关键的地方点头或者提意见。听鼓点、分镜、建模、写镜头、渲染、检查，由它一步步做。

<img src="docs/half.jpg" width="320" alt="半染色定帧：左边铅笔排线，右边厚涂颜料">

## 三步开始

**1. 把文件夹放到 Skill 目录**

```bash
git clone https://github.com/xiaokabuddy/pencil-to-paint-skill.git

# Claude Code（所有项目都能用；只给一个项目用就放到那个项目的 .claude/skills/）
mkdir -p ~/.claude/skills && cp -R pencil-to-paint-skill ~/.claude/skills/

# Codex（只给一个项目用就放到那个项目的 .agents/skills/）
mkdir -p ~/.agents/skills && cp -R pencil-to-paint-skill ~/.agents/skills/
```

**2. 看看电脑行不行**

```bash
node ~/.claude/skills/pencil-to-paint-skill/scripts/doctor.mjs
```

缺什么它会说，并给一条安装命令。

**3. 新开一个会话，说你想做什么**

> 用 pencil-to-paint-skill 做一条 15 秒的“江南四季”

也可以点名叫它：Claude Code 里打 `/pencil-to-paint-skill`，Codex 里打 `$pencil-to-paint-skill`。

想先看看效果，不用 AI 也能把自带示例渲出来：

```bash
node ~/.claude/skills/pencil-to-paint-skill/scripts/new-project.mjs ./试一下
cd 试一下 && node tools/film.mjs draft      # → out/draft.mp4
```

## 怎么跟它说

**没想好做什么**

> **你**：想做个铅笔变彩色的卡点视频，做什么主题好？
> **它**：给你五个方向——① 国风《哪吒闹海》：红绫一直是红的 → 一抽劈开海面 → 整座水晶宫翻出水面 ② 四季《一把伞》…… 选一个，或者告诉我想怎么混。

**只有一个主题**

> **你**：大闹天宫，30 秒
> **它**：我先按竖屏、30 秒、内置鼓点来，有想用的歌就发我。你点头后，我按鼓点排一份分镜表：第几秒、什么东西炸、镜头怎么走、怎么接下一段。

**有参考视频，或者有完整脚本**

> **你**：参考.mp4 是我想要的感觉，主题换成机甲
> **它**：参考片 28 秒 9 段，8 次切换有 7 次落在重鼓上，每次炸的东西都不一样。我学它的节奏，画面全换成机甲，分镜如下……

**改片子，直接说秒数**

> **你**：8 秒那里船穿过桥了，结尾太拖
> **它**：（只改那两处，只重渲那几秒）

## 它会在哪几步停下来问你

| 步骤 | 你会看到 | 你要定的 |
|---|---|---|
| 1 需求和素材 | 主题、画幅、时长、配乐四样的取值 | 对不对 |
| 2 分镜 | 贴着鼓点、按秒排的表 | 故事和每一炸 |
| 3 样片 | 开场 10 秒有声片 + 一张半铅笔半颜料的定帧 | 画风、笔触、第一炸够不够狠 |
| 4 预览 | 540p 全片，带声音 | 穿帮、错字、颜色、拖沓 |
| 5 正式渲染 | 1080p 成片 + 自动体检 | |
| 6 交付 | 成片、关键帧、发布提醒 | |

分镜必须过几条硬规矩才会给你看：每次重鼓换不同的东西和运镜、安静段也一直有东西在动、第一炸尽量在 4 秒内、首尾能循环。

## 需要什么

| | |
|---|---|
| 系统 | macOS 或 Linux。目前只在 macOS（Apple M2）上实际跑过，Linux 的处理写了但还没实测，欢迎反馈 |
| Node | 22.12 以上 |
| 浏览器 | Google Chrome、Chromium 或 Edge |
| FFmpeg | 带 libx264 的版本（实测 9.1；旧版本的参数名会自动换）。Mac 上 `brew install ffmpeg`，装坏了会自动找 `ffmpeg-full` |
| Python | 3.9 以上，要 numpy、scipy、Pillow；没有会装在项目自己的 `.venv` 里 |
| 网络 | 建项目时用 npm 装三个包，之后不联网 |

**硬件**：要有真显卡，内存建议 16 GB。Apple M2、16 GB 实测：

| 15 秒的片子 | 用时 |
|---|---|
| 540p 预览 | 约 40 秒 |
| 1080p 正式版，每帧 16 次采样 | 4 分半到 6 分钟，看场景多复杂 |

60 秒的片子按帧数推算大约乘 4，镜头里东西越多越慢。默认同时渲 3 段，最多 4 段；16 GB 的电脑开得更多会爆显存、整段黑屏，所以脚本里锁死了。渲出黑帧会自动重试 3 次。

## 目录

```
SKILL.md              给 AI 看的主流程：分流 + 六步
agents/openai.yaml    Codex 里的名字和默认提示词
references/           用到哪步读哪份：选题、分镜、建模、镜头、审片、排错
scripts/              命令行工具，建项目时复制到 tools/
  new-project.mjs     建项目
  doctor.mjs          环境自检
  test_beat.py        合成一段没有版权问题的鼓点
  beats.py            听鼓点：BPM、重鼓、安静段、推荐引爆点、裁歌
  breakdown.py        拆参考视频
  storyboard.py       查分镜规则、打印表格
  view.mjs still.mjs  看模型、看静帧（含半染色定帧）
  film.mjs            样片 / 预览 / 正式版，分段并行、只重渲改过的
  check.py            成片体检：鼓点、黑帧、闪烁、循环、关键帧
  ff.sh               统一的 FFmpeg / Python 入口
templates/project/    新项目的底子
  engine/             铅笔 + 颜料双层着色器、染色、碎片、水面、镜头
  models/             建模工具、13 种现成配角、20 种纹样
  shots/demo.js       15 秒示例《一盏灯》
evals/                给 Skill 自己用的测试题
```

## 发布前留意

- 画面闪得快。体检报告说偏高时，在开头或简介提醒光敏人群。它是近似算法，不能代替正式的光敏检测。
- 用别人的歌要有授权。内置鼓点是程序合成的，随便用。
- 参考视频只学节奏和手法，别照搬角色、画面和文案。

## 许可

代码 MIT，见 [LICENSE](LICENSE)。用到的第三方软件见 [THIRD_PARTY.md](THIRD_PARTY.md)。
