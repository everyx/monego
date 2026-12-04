# Monego · 中英文混排优化

[Monego](https://github.com/cseelus/monego) 是 Monaco 的复刻（等宽，带粗体与斜体）。这个 fork 只改一件事：**让它在中文语境里排版正常**——外加修掉上游的元数据缺陷。

## 为什么要改

Monaco 的字形在 em 里占得比较满，和中文等宽字体（这里以 Maple Mono CN 为参照）混排时，英文会显得比中文大一号。13px em 下的实测：

| | 大写高（13px em 渲染实测） | `H` 墨迹宽（设计值，em） |
|---|---|---|
| 上游 Monego | 11px | 0.480 |
| 本 fork（K=0.96） | **10px** | **0.461** |
| Maple Mono CN | 10px | 0.420 |

把整族缩到 0.96 后，渲染出来的大写高与 Maple 齐平，横向墨迹也收一点；**格子宽度没变**（advance 7.80px → 7.49px，ghostty 取 `ceil` 后仍是 8px），所以列数不重排、中文仍占 2 格。这是选 0.96 而不是随便挑一个数的原因：它刚好把大写高落到 10px，再往下就动排版了。

残留差异：Monaco 的字形天生比 Maple 宽（14%~22%），等比缩放只收掉 4%，中英混排里英文仍略满。要彻底对齐得改字形本身，不属于这个 fork 的范围。

## 安装

装 `dist/` 下的四个文件，缺一个都不行：

```
Monego-Regular.otf  Monego-Italic.otf  Monego-Bold.otf  Monego-BoldItalic.otf
```

```sh
sudo make install                      # 先构建再装 → /usr/share/fonts/monego
make install PREFIX=$HOME/.local       # → ~/.local/share/fonts/monego，不用 root
```

不装包也行：直接把这四个文件拷进字体目录。Arch 用 `packaging/PKGBUILD`（`otf-monego-git`）。

装完自查（`make install` 已经跑过 `fc-cache`；手工拷贝的话先 `fc-cache -f`）：

```sh
fc-list | grep -i monego                     # 应有 4 条
fc-match -f '%{file}\n' Monego:style=Bold    # 应指向 Monego-Bold.otf
```

终端里字体名写 `Monego`；已经开着的终端要重启才会换字体。

**为什么不能只装 Regular**：家族里缺 bold/italic 时，终端和 GTK **不会**合成假粗体。fontconfig 对任何请求都返回最接近的 face，于是 ghostty（`src/font/Collection.zig` 里 `if (!have_bold)` 那段）和 pango 的合成分支永远进不去——粗体、斜体会静默退化成常规字重，不报错也不提示。

## 改缩放比例

`K` 是唯一的旋钮，语义是**相对上游的绝对比例**：`K=1.0` 就是上游原大小，默认 `0.96`。

```sh
make clean && make K=0.95 && make check
```

（默认目标就是 `all`，`make` 等价于 `make all`。这条命令会覆盖 `dist/` 里的产物；只想看效果不留改动就 `git checkout -- dist/`。）

两点约束：

- **K ≤ 0.897 会改变排版**：ghostty 的格子宽 = `ceil(advance)`，13px em 下上游 advance 是 7.80px。K 一旦让 advance 掉到 7px 及以下，格子宽从 8px 变 7px，整行窄 12.5%。这是 ghostty 1.4 的实测值；格子取整是各终端自己的实现，换终端后同样的 K 可能直接改变列宽。
- **改了就要抬 `FONT_REVISION`**（只在 `tools/build.py` 里定义一处，`tools/verify.py` 直接读它）：否则已经装过旧版的机器会把新版当成同一个字体，字体缓存不刷新。

## 相比上游修了什么

元数据层面的修复，不影响字形渲染，影响的是字体注册、缓存和部分渲染器的包围盒计算：

| 项 | 上游 | 现在 |
|---|---|---|
| `head.created` / `modified` | 2086 年 / 1904-01-01（fontTools 直接告警） | 固定构建时间，可复现 |
| name ID 3 | Mac 记录是 `Monego-Regular-2015:3:16`，Windows 记录是 `Monego-Regular` | 两平台同一个值，含 em 与 K |
| CFF `FontBBox` | Regular/Italic/Bold 是 1000-upem 时代的旧值（Regular 的 xMax 还单独错：194 vs 804）；BoldItalic 本来就是对的 | 按实际字形重算，与 `head.bbox` 一致 |
| `post.isFixedPitch` | 65536 | 1 |
| `head.fontRevision` / name ID 5 | 1.0 / `Version 1.000` | 1.100 / `Version 1.100` |

## 目录与扩展

```
upstream/          冻结的上游原件：构建输入 + 校验基准，不要手改
dist/              产物，安装用的就是这四个
tools/build.py     构建管线（缩放 + 元数据修复）
tools/verify.py    make check 的断言
```

`tools/build.py` 是管线结构：每个改动是一个 `@step` 函数，按注册顺序执行。以后加合字、补字形、调某个字符，都是往这个文件里加一个函数，不要另写脚本，也不要引入命令行开关——顺序依赖必须集中在一处。

顺序规则（写代码时会踩）：

- 新加字形的步骤放在 `scale_em` **之前**，那时坐标还在上游的 2048 upem 单位里，会被缩放自动带上；放在之后就得自己按 2133 设计。
- 改动字形的步骤要排在 `fix_bbox` **之前**，否则包围盒算的是旧字形。
- 加完字形跑 `make check`：逐字形断言要求「上游有的字形必须存在且完全一致，新增字形允许」，所以补字形不会误报，改坏已有字形会立刻失败。

`make check` 还有一条幂等断言：用当前 K 从 `upstream/` 重建到临时目录，字节必须和 `dist/` 完全一致。产物只能由管线生成，手改会失败。

## 上游状态

上游 [cseelus/monego](https://github.com/cseelus/monego) 在 `ad2acdc`（2024-01-08）之后就没再更新过，本仓库是**永久分叉，不跟踪上游**，也没有同步流程。

`upstream/` 里的四个文件是冻结的基线：既当构建输入，也是 `make check` 里「已有字形未被改动」断言的比较对象。真要换基线（上游复活，或换成别的 Monaco 源），直接把那四个文件替换掉再跑 `make check`——断言会指出哪里对不上；同时上面的像素数字要重算，`K` 可能要重选，`FONT_REVISION` 也要抬一档。

## 许可证

仓库用 Unlicense，见 [LICENSE](LICENSE)；字体文件内部的 name 表也是同样的声明。

但**字形本身来自 Apple 的 Monaco**（粗体与斜体经 [vjpr/monaco-bold](https://github.com/vjpr/monaco-bold) 合成，那个仓库没有许可证文件）。Apple 从未授权再分发 Monaco 的字形，这是上游就存在的风险，本 fork 没有解决它，也无法替你评估——要商用或对外分发，先自己过一遍这个血统问题。
