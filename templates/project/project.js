// 整部片子的设置。镜头写在 shots/ 里，这里只管尺寸、配乐和谁先谁后
export default {
  title: "pencil-to-paint",
  width: 1080,
  height: 1920,
  fps: 30,
  duration: 15,
  audio: null, // 相对项目目录，例如 'assets/music.wav'

  // 牌匾、灯笼、旗子上的字。模型里用纹样 label0、label1… 贴上去
  font: { family: 'Ma Shan Zheng', css: '/node_modules/@fontsource/ma-shan-zheng/index.css' },
  labels: [], // 例如 [{ text: '江南', dir: 'v' }]

  // 每段：文件、从几秒到几秒。首尾相接，切点直接写鼓点的时间，会自动对齐到帧。
  // 首尾循环：最后一段再写一次开头的文件，加 shift: -duration，画面就会正好接回第 0 帧
  shots: [
    { file: 'demo.js', from: 0, to: 14.05 },
    { file: 'demo.js', from: 14.05, to: 15, shift: -15 },
  ],
}
