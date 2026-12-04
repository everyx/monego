# Monego · 中英文混排优化

[Monego](https://github.com/cseelus/monego) 是 Monaco 的复刻（等宽，带粗体与斜体）。这个 fork 只改一件事：**让它在中文语境里排版正常**——外加修掉上游的元数据缺陷。

## 为什么要改

Monaco 的字形在 em 里占得比较满，和中文等宽字体（这里以 Maple Mono CN 为参照）混排时，英文会显得比中文大一号。

**所以要动的是三件事**：

1. **墨迹大小**。这个有可量的目标：Sarasa Mono SC、Noto Sans SC（Source Han Sans 血统）、IBM Plex Sans JP 三款"天生为混排设计"的字，拉丁 cap 高都落在汉字墨迹高的 **0.808–0.820**（SHS 的做法是把 Source Sans 整体放大 11.7% 去追汉字；日文排版界的"欧文放大 10–15%"反算出来也是这个区间）。Monaco 出厂是 0.837（cap 0.758em / 汉字 0.906em），偏大一档。
2. **格子宽度**。等宽字体的 advance 就是网格：终端把 advance 取整成整像素当列宽，全角汉字再占两列。**advance 不能跟着墨迹一起缩**，否则列数和中文的 2:1 关系都会漂。
3. **字形横向比例**。Monaco 的小写字母在 em 里几乎是方的（`x` 宽高比 1.01），Maple 的是 0.78，并排看就是"英文扁"。等比缩放改不了这个，只能横向压。

上游第 1、第 3 件都没做；最早的版本在修第 1 件时顺手把第 2 件弄坏了（详见下面的"格子"一节）。现在三件分开：**`K` 改墨迹大小，`pin_advances` 把 advance 钉回上游，`CONDENSE` 只压横向**。

13px em（ghostty `font-size = 10`，96dpi → 13ppem）下的渲染实测：

| | advance → 格子 | 大写墨迹 | `x` 墨迹 | 汉字墨迹 | 大写/汉字（几何） | `x` 墨迹占格子 |
|---|---|---|---|---|---|---|
| 上游 Monego（K=1.00） | 7.80 → **8px** | 10px¹ | 7px¹ | — | 0.837 | — |
| 旧版（K=0.96，advance 一起缩） | 7.48 → **7px** | 10px | 7px | 12px | 0.803 | **100%** |
| 现在（K=0.96 + CONDENSE=0.97，advance 钉回上游） | 7.80 → **8px** | 10px | 7px | 12px | 0.803 | 88% |
| Maple Mono CN 本体 | 7.80 → **8px** | 10px | 8px | 12px | 0.828 | 75% |

¹ 13px 下墨迹高度会被栅格化取整成整像素（1px ≈ 7.7%），所以 0.837 和 0.803 在这一档都渲染成 10px；差距得上 2× 屏才看得出来（26ppem 下 0.792 vs Maple 0.833）。

K=0.96 让大写/汉字从出厂时的 0.837 落到 0.803，正好站在 Sarasa（0.810）和 Noto（0.808）那一档。

**残留差异**（不是缩放能解决的）：

- Monaco 的字形比 Maple 宽：`H` 墨迹 0.458em vs 0.414em（+11%），`v/x/y` 宽 16%~19%。小写整体只宽 **3.3%**（0.4596 vs 0.4451em，逐字中位 0.94）——Maple 在 `i l f r t` 上反而更宽（有衬线/尾巴）。
- 墨迹在格子里偏左：em 抬高是按原点缩的，墨迹中心从 0.302em 挪到 0.302×K em，右留白因此比左多 ~0.3px（13ppem）/ 0.6px（26ppem）。要修得平移轮廓或改 `FontMatrix` 的 e 分量，前者破"轮廓逐点不变"这条不变量，后者在 hinting 下按整像素跳变，比现在的横向不均更难看，所以不做。

### 横向还压一点：`CONDENSE`

网格修好之后剩下一个显眼的差异：**Monaco 的小写字母在 em 里几乎是方的**。`x` 墨迹 0.527em 宽 × 0.524em 高（宽高比 1.01），`o` 0.89、`m` 0.95；Maple Mono CN 分别是 0.78 / 0.79 / 0.86。并排看就是“英文扁、中文挺”。这个差距等比缩放（`K` 或改字号）永远改不掉，只能横向压。

为了不破“轮廓逐点等于上游”这条可审计的不变量，压缩放在 CFF `FontMatrix` 的 x 分量里，而不是改轮廓：轮廓一个点不动，advance 来自 `hmtx`、不受 `FontMatrix` 影响，所以**格子、列数、行高、中文的 2:1 关系全部不动，只有墨迹变窄**。

`CONDENSE=0.97` 的依据（跨 11–32ppem 共 22 档实测，**不要用单档取整结果下结论**）：

| 判据 | 0.97 的实测 |
|---|---|
| 墨迹面积比 | 严格等于参数：97% |
| 渲染小写墨迹宽度比（中位） | 0.978，22 档里 20 档更窄、1 档持平、1 档略宽（13ppem 上 +0.12px） |
| 对照 Maple | Maple 的小写墨迹平均只比 Monaco 窄 3.3%，所以 0.97 就是“靠近参照物”的那一档 |

为什么不能按单档挑：取整方向逐档翻面。0.97 / 0.96 / 0.95 在 13ppem 上渲染出来**比 1.00 还宽** 0.08–0.12px（压缩只改了笔画覆盖、没跨过像素边界），0.94 才回到持平。四者彼此相差 ≤0.12px，属于同一档，选哪个是偏好；可机检的只有墨迹面积（1% 一档）。

### 格子：为什么 advance 必须钉住

- ghostty **1.4** 的列宽是 `@round(advance)`（`src/font/Metrics.zig`，1.2.0 还是 `@ceil`，1.3.0 改的）；而 Linux 上 FreeType 默认开 hinting，advance 在取整前**已经被量化成整数**。所以 13ppem 下的分界线是 7.5px 而不是 8px：上游 7.80px → 8 列，K=0.96 的 7.48px → **7 列**。列数凭空多了 12.5%，英文把格子撑到 100%，这才是"还是显得大"的真正来源——墨迹高度其实一直是对的。
- 2× 屏（26ppem）上旧版同样掉一档（15px vs 上游 16px），钉住之后一并修好。
- 钉住后 `K` 不再影响列宽与中文的 2:1 关系，也就不用再为"改 K 会不会改布局"设红线。

### ghostty 侧的另一个坑：中文回退字号

- 写在 `font-family` 列表里的字体（`Monego` 之后的 `Maple Mono CN`）**不做任何缩放**，和主字体同 pt（`src/font/SharedGridSet.zig` 里 `size_adjustment = .none`）。
- 只有**系统发现**的缺字回退才按 `ic_width`（"水"字 advance）归一（`src/font/main.zig` 的 `default_fallback_adjustment`）；主字体没有"水"时退到 x-height 归一，这时中文会被缩小 10–18%，而且随字号抖动（0.83–0.93）。

**所以 `font-family = Maple Mono CN` 这一行不能省**：省掉就会落到发现路径，中文被悄悄缩小，而且不再是你选的那个中文字体。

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

## 改参数

两个旋钮，语义都是**相对上游的比例**，`1.0` = 上游原样：

| 旋钮 | 改什么 | 默认 | 不改什么 |
|---|---|---|---|
| `K` | 墨迹与纵向度量的整体大小（抬 `unitsPerEm`） | 0.96 | advance、格子、列宽 |
| `CONDENSE` | 墨迹的横向比例（CFF `FontMatrix` x 分量） | 0.97 | advance、格子、行高、轮廓 |

```sh
make clean && make K=0.95 CONDENSE=0.94 && make check
```

（默认目标就是 `all`，`make` 等价于 `make all`。这条命令会覆盖 `dist/` 里的产物；只想看效果不留改动就 `git checkout -- dist/`。）

三点约束：

- **两个旋钮都不改列宽**：advance 由 `pin_advances` 钉回上游的 em 比例，任何组合渲染出来的格子和上游一模一样（13ppem 下 8px），中文始终是两个格子。`K` 同时缩放墨迹与行高（`hhea`/`OS/2` 的纵向度量），`CONDENSE` 只横向压墨迹。
- **13px em 下的分辨率是 1px ≈ 7.7%**：`K` 在 0.92–0.96 之间栅格化后是同一档（大写 10px）；`CONDENSE` 在 0.94–1.00 之间彼此相差 ≤0.12px 渲染宽度，肉眼分不出，只有墨迹面积（约 1% 一档）能分辨。想更细的调节得改字号，不是改参数。
- **改了就要抬 `FONT_REVISION`**（只在 `tools/build.py` 里定义一处，`tools/verify.py` 直接读它）：否则已经装过旧版的机器会把新版当成同一个字体，字体缓存不刷新。

## 相比上游修了什么

元数据与网格层面的修复，不改字形轮廓：

| 项 | 上游 | 现在 |
|---|---|---|
| advance / 网格 | 随 `K` 一起缩：13ppem 下 7.48px → 列宽变 7px，中文 2 格关系漂移 | 钉回上游的 em 比例，列宽与上游逐像素一致（`hhea.advanceWidthMax`、`OS/2.xAvgCharWidth` 同步） |
| 字形横向比例 | 1.00（小写墨迹宽高比 1.01，方） | `CONDENSE=0.97`，写在 CFF `FontMatrix` 的 x 分量里，轮廓与 advance 都不动 |
| `head.created` / `modified` | 2086 年 / 1904-01-01（fontTools 直接告警） | 固定构建时间，可复现 |
| name ID 3 | Mac 记录是 `Monego-Regular-2015:3:16`，Windows 记录是 `Monego-Regular` | 两平台同一个值，含 em、`K` 与 `CONDENSE` |
| CFF `FontBBox` | Regular/Italic/Bold 是 1000-upem 时代的旧值（Regular 的 xMax 还单独错：194 vs 804）；BoldItalic 本来就是对的 | 按实际字形重算，与 `head.bbox` 一致 |
| `post.isFixedPitch` | 65536 | 1 |
| `head.fontRevision` / name ID 5 | 1.0 / `Version 1.000` | 1.300 / `Version 1.300` |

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
- `pin_advances` 必须排在 `scale_em` **之后**（要用新旧 upem 换算），并排在 `fix_metadata` 之前——顺序反了等于把缩放后的 advance 再钉一次。
- `condense_glyphs` 必须排在 `fix_cff_matrix` **之后**——它乘的就是那个矩阵；放前面会被 `fix_cff_matrix` 覆盖。
- 改动字形的步骤要排在 `fix_bbox` **之前**，否则包围盒算的是旧字形。
- 加完字形跑 `make check`：逐字形断言要求「上游有的字形必须存在，轮廓逐点一致，advance 等于上游 advance × 新 em / 旧 em」——所以补字形不会误报，改坏已有字形或忘了钉 advance 会立刻失败。

`make check` 还有一条幂等断言：用当前 K 从 `upstream/` 重建到临时目录，字节必须和 `dist/` 完全一致。产物只能由管线生成，手改会失败。

## 上游状态

上游 [cseelus/monego](https://github.com/cseelus/monego) 在 `ad2acdc`（2024-01-08）之后就没再更新过，本仓库是**永久分叉，不跟踪上游**，也没有同步流程。

`upstream/` 里的四个文件是冻结的基线：既当构建输入，也是 `make check` 里「已有字形未被改动」断言的比较对象。真要换基线（上游复活，或换成别的 Monaco 源），直接把那四个文件替换掉再跑 `make check`——断言会指出哪里对不上；同时上面的像素数字要重算，`K` 可能要重选，`FONT_REVISION` 也要抬一档。

## 许可证

仓库用 Unlicense，见 [LICENSE](LICENSE)；字体文件内部的 name 表也是同样的声明。

但**字形本身来自 Apple 的 Monaco**（粗体与斜体经 [vjpr/monaco-bold](https://github.com/vjpr/monaco-bold) 合成，那个仓库没有许可证文件）。Apple 从未授权再分发 Monaco 的字形，这是上游就存在的风险，本 fork 没有解决它，也无法替你评估——要商用或对外分发，先自己过一遍这个血统问题。
