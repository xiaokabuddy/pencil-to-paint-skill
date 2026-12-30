#!/bin/sh
# 不管机器上装的是哪种 ffmpeg，都用同一条命令：
#   tools/ff.sh ffmpeg  -i in.mp4 -fps_mode passthrough out_%03d.png
#   tools/ff.sh ffprobe -show_format in.mp4
#   tools/ff.sh python  models/umbrella.py
# 自动跳过装坏的 ffmpeg、找到 Homebrew 的 ffmpeg-full，-vsync / -fps_mode 按版本换
exec node "$(dirname "$0")/machine.mjs" "$@"
