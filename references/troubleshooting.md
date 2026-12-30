# 出问题了

先跑 `node tools/doctor.mjs`，它会指出缺什么、用哪条命令装。

## 环境

| 现象 | 原因和办法 |
|---|---|
| FFmpeg 报 `dyld: Library not loaded`、`command not found` | macOS 上 Homebrew 的 ffmpeg 会在升级别的包之后坏掉。先 `brew reinstall ffmpeg`；不行就 `brew install ffmpeg-full`。脚本会跳过坏的、自己找到 `ffmpeg-full`，不用改路径 |
| `Unrecognized option 'fps_mode'` 或 `'vsync'` | 新旧版本改了名字。所有命令走 `tools/ff.sh ffmpeg …`，会自动换 |
| 用自己的 ffmpeg / Chrome / Python | 环境变量 `FFMPEG`、`CHROME_PATH`、`PYTHON` 写完整路径，再删掉项目里的 `.machine.json` 让它重新认 |
| `No module named numpy` | 用 `tools/ff.sh python`，不要直接 `python3` |
| Linux 服务器没有显卡 | 只能软件渲染，会非常慢，`doctor.mjs` 会提醒。显卡驱动装了还认不到，换着试 `ANGLE=vulkan`、`gl-egl`、`gl`。字体随项目带，不用另装 |
| puppeteer-core 装不上 | Node 要 22.12 以上 |

## 渲染

| 现象 | 原因和办法 |
|---|---|
| 有几秒全黑、或者“画布丢了” | 显存不够。脚本会自动重试 3 次；还不行就关掉别的大软件，`JOBS=1 node tools/film.mjs …` |
| 整台电脑卡死 | 有人绕过脚本同时开了好几个渲染。只用 `film.mjs`，它自己排队，最多 4 个 |
| “X 秒没有画面” | `project.js` 的 `shots` 中间断了，或者文件里的镜头 `t0/t1` 没盖住 |
| “没有模型 / 没有叫…的道具” | 模型脚本没跑，或者名字写错 |
| 着色器编译失败 | `vert:` 里的 GLSL 写错，报错里有行 |
| 改了代码画面没变 | 只重渲改过的文件影响的段落。模型重新生成过会自动认出来；还不变就 `--force 起-止` |
| 一段和下一段接口处笔触跳了一下 | 用了 `Math.random()`、或者在 `draw` 里攒了数。画面只能由 `t` 决定 |

## 画面

| 现象 | 原因和办法 |
|---|---|
| 整屏一种颜色 | 镜头钻进了浪、地、模型里。鼓点后镜头抬高、退远；`shock` 和 `splash` 的高度调小 |
| 铺色的时候一直闪 | 染色中心在镜头背后，或者碎片贴着镜头。中心往前放，`burst` 的 `near` 调大 |
| 切换那一帧是两个画面叠在一起 | 镜头文件里的切点写成了手填的数，改用 `K.cut(鼓点)` |
| 下一个引爆物被挡住 | 上一次的碎片还没落完。`life` 调短，或者换到另一个镜头文件 |
| 太阳、发光把颜色洗成黄色 | `K.glow` 超过 .5，或者 `sun` 的光晕太大 |
| 远处糊成一团 | 东西太多。减数量，天空和地面换成对比低的颜色，把主角后面空出来 |
| 地面有一圈圈的线 | 铅笔排线和地面坡度打架，`height` 的起伏放缓 |

## 声音

| 现象 | 原因和办法 |
|---|---|
| 鼓点全都差一点点 | 手机、播放器有延迟，以 `check.py` 的毫秒数为准 |
| BPM 差一倍 | 90 和 180 听起来是同一首，看小节头对不对就行 |
| 推荐的引爆点不对味 | 耳朵说了算。`beats.json` 的 `hits` 里挑，写进分镜；分镜检查会核对是不是真有鼓 |
