# Mosto键盘 · 隐私与零联网公开审计仓库 (Public Privacy & Binary Audit)

本仓库是 **Mosto键盘（磨石工坊 · Mosto Works 出品）** 的公开安全审计、隐私清单与问题反馈仓库。

Mosto键盘是一款 **100% 本机离线运行** 的 iOS 中英文输入法（支持标准 26 键全拼、单手九宫格、小鹤/自然码/微软双拼、26 键滑行与纯离线手写识字 / 离线草稿）。核心解码引擎、词库与 UI 设计为闭源商业作品；为让每一位注重隐私的用户与独立安全研究员都能**不依赖口头承诺、直接从编译产物验证隐私边界**，我们公开全部隐私清单、第三方开放数据许可、离线手写笔画模板构建资料及独立 Mach-O 二进制核验工具。

---

## 一、三大可验证技术承诺

1. **键盘扩展（`MossOttoKeyboardExt.appex`）100% 物理级零联网**：
   - 不链接 `CFNetwork`、`Network.framework`、`WebKit`、`SafariServices`、`StoreKit`、`AdSupport` 或 `AppTrackingTransparency`；
   - 符号表零 `NSURLSession`、`nw_connection`、`CFSocket`、`_socket`、`_connect`；
   - 无需开启 iOS「允许完全访问」即可完整使用 34.4 万词典、全量 30,895 条成语、九宫格/双拼/全拼、触点纠错、26 键滑行、中英混输与纯离线手写识字 / 离线草稿（完全访问仅用于调用系统 Taptic 震动与按键音）；
   - **纯离线手写识字与离线草稿**：手写识字仅读取内置只读笔画模板 `Resources/strokes.bin`（10,315 条笔画模板，由 `Tools/build_strokes.py` 离线构建，零 GPL/LGPL 污染并依 APL §2(b) 全量公开于本仓库）；同屏「离线草稿」笔迹仅留存于当前输入会话内存，切出面板、失焦或关闭键盘即彻底清空，零磁盘落盘、零剪贴板读写，密码等安全输入框自动隐藏手写入口。
2. **零剪贴板读取 · 零 App Group 跨进程共享容器**：
   - 键盘扩展零 `UIPasteboard` 调用，且未配置任何 `com.apple.security.application-groups` 共享容器；键盘学习词频仅保存在键盘扩展自身的系统私有沙盒内，连伴侣主应用也无法读取你的输入记录。
3. **伴侣应用零追踪 · 原生 StoreKit 2 本地离线验签**：
   - [PrivacyInfo.xcprivacy](./PrivacyInfo.xcprivacy) 声明 `NSPrivacyTracking = false` 且 `NSPrivacyCollectedDataTypes` 为空（零数据收集）；可选的 `Mosto Pro` 一次性买断完全由 iOS 系统 `StoreKit 2` 在设备本地完成 JWS 签名校验，无自建业务服务器。

---

## 二、如何自行验证 App Store / TestFlight 安装包？

在任意安装了 Xcode Command Line Tools（含 `otool`、`nm`、`codesign`）的 Mac 上，对解包后的 `.ipa` 或 `.app` 运行本仓库自带脚本：

```bash
bash verify_mosto_ipa.sh /path/to/MossOttoKeyboard.ipa
```

脚本会计算二进制文件及包内各项离线资源的 `SHA-256` 摘要，并核验动态库依赖、未定义外部符号、签名权限（Entitlements）及隐私清单。旧版安装包仅列出实际包含的资源。

- 基础资源包括 `lexicon.bin`、`grammar.gram`、`neural_lm.bin`、`neural_v3.bin`、`english.bin`、`strokes.bin`、`variants.bin` 和 `symbol_hints.txt`。可将 `strokes.bin` 与本仓库的 [手写模板](./Resources/strokes.bin) 逐字节比对。
- `neural_v4.bin` 使用 LCCC、CrossWOZ 和自建中文语料离线训练，在本机按用户按键约束组句并打分，不主动续写。
- `key_context_v4.bin` 根据当前拼写中相邻的按键评估字词搭配，`selection_v4.bin` 比较整句候选。
- 五种拼音布局共用 `phone_v4.bin`，根据本次输入的完整音节序列判断各位置可能对应的汉字。模型采用三层 Transformer 编码器，隐藏维度 96，注意力头 4 个，前馈层维度 192。
- `lattice_v4.bin` 直接从拼写按键中判断音节边界和可能的汉字，`choice_v4.bin` 比较同一串按键对应的整句候选，参与候选排序。
- `reading_v4.bin` 根据按键判断音节边界和可能的读音，结合相邻汉字的搭配和整句语境比较同码候选。
- `duel_v4.bin` 结合改动位置和前后文，比较同一串按键的两种完整读法。
- `lead_v4.bin` 在九宫格中比较同一串按键对应的完整候选，辅助判断是否调整首选。这组离线训练的独立权重从构建 1057 起随键盘扩展分发。
- Mosto Works 使用筛选后的 [LCCC](./ThirdParty/lccc-MIT-LICENSE.txt)、[CrossWOZ](./ThirdParty/crosswoz-Apache-2.0-LICENSE.txt) 和自建中文组合样本离线训练上述模型。整句排序训练还会比较键盘对合成输入给出的不同候选。模型只随键盘扩展分发，不包含原始对话，不收集用户输入用于训练。
- `mask_v4.bin` 来自哈工大讯飞联合实验室的 [中文 ELECTRA 小型生成器](https://huggingface.co/hfl/chinese-electra-180g-small-generator/tree/1eaae8e9a46729e458014614eedd62b1de383d48)。Mosto Works 提取 TensorFlow 模型数值参数，按语法索引裁剪并重排词表，使用同一批筛选语料和合成样本继续训练，仅在本机评估已输入候选中的字词搭配。[Google 中文 BERT](https://huggingface.co/google-bert/bert-base-chinese/tree/8f23c25b06e129b6c986331a13d8d025a92cf0ea) 只在离线蒸馏时提供训练分数，不随应用分发。两项模型均采用 Apache 2.0 许可。[修改声明](./ThirdParty/mask_v4-NOTICE.txt) 与扩展内同名文件一致，完整许可正文收录于下列 MiniRBT-H256 许可文件及应用内第三方致谢。
- `syntax_v4.bin` 结合上述语料和 [jieba 0.42.1](./ThirdParty/jieba-MIT-LICENSE.txt) 的词性与词频统计。仅在构建期聚合 `dict.txt` 的数据，安装包不含该词典原文。
- `rank_v4.bin` 使用自建候选样本训练判别排序模型，辅以 NeuralV3 分数蒸馏。ShareGPT-ZH 曾用于旧版模型，未直接用于 V4 训练。
- `semantic_v4.bin` 由 Mosto Works 基于哈工大讯飞联合实验室（HFL）的 [MiniRBT-H256 固定版本](https://huggingface.co/hfl/minirbt-h256/tree/446e1b4012b10946f479563005700c54c9db3f7c) 修改。保留六层编码器，裁剪词表并替换逐字判错分类头，使用 LCCC、CrossWOZ 和自建合成错例继续训练。安装包仅包含按键候选判别所需的参数与映射，不含对话原文。修改声明写入模型文件头，详见 [修改说明与 Apache-2.0 许可](./ThirdParty/minirbt-h256-Apache-2.0-LICENSE.txt)。

- 最新构建实测输出见：[AUDIT_REPORT.txt](./AUDIT_REPORT.txt)

---

## 三、仓库目录说明

- [`verify_mosto_ipa.sh`](./verify_mosto_ipa.sh)：独立二进制零联网、零剪贴板、零共享容器核验脚本（MIT 许可）
- [`PrivacyInfo.xcprivacy`](./PrivacyInfo.xcprivacy)：伴侣主应用随包提交 Apple App Store 的官方隐私清单原件
- [`Keyboard-PrivacyInfo.xcprivacy`](./Keyboard-PrivacyInfo.xcprivacy)：键盘扩展（`MossOttoKeyboardExt.appex`）随包提交 Apple App Store 的官方隐私清单原件
- [`AUDIT_REPORT.txt`](./AUDIT_REPORT.txt)：最新发行版编译产物的 Mach-O 符号与权限自动审计记录
- [`ThirdParty/`](./ThirdParty/)：开放语言数据、构建组件与离线手写笔画模板（《通用规范汉字表》、万象语法模型 `CC-BY-4.0`、`LCCC (MIT)`、`CrossWOZ (Apache-2.0)`、`ShareGPT-ZH (Apache-2.0)`、[jieba 0.42.1 (MIT)](./ThirdParty/jieba-MIT-LICENSE.txt)、[MiniRBT-H256 (Apache-2.0)](./ThirdParty/minirbt-h256-Apache-2.0-LICENSE.txt)、[中文 ELECTRA 和 BERT（Apache-2.0）](./ThirdParty/mask_v4-NOTICE.txt)、`pinyin-data`、`chinese-xinhua`、`OpenCC`、`SymSpell`、`Emojibase`、`Unicode CLDR`、`AnimCJK`、`Make Me a Hanzi`）的版权和许可声明
- [`Tools/build_strokes.py`](./Tools/build_strokes.py) 与 [`Resources/strokes.bin`](./Resources/strokes.bin)：依据 Arphic Public License §2(b) 公开的纯离线手写笔画模板构建脚本及只读二进制产物（10,315 条模板，可用于与 App Store / TestFlight 包内 `strokes.bin` 逐字节 SHA-256 核验）
- [`docs/`](./docs/)：官方网站与离线一致的隐私政策、用户协议与第三方合规致谢静态页面

---

## 四、问题反馈与词库建议

欢迎在本仓库的 **Issues** 提交漏词建议、多音字反馈、手感建议或兼容性问题，或发送邮件至：
- 官方支持：`support@mostoworks.com`
- 隐私合规：`privacy@mostoworks.com`
- 官方网站：https://mostoworks.com/keyboard/
