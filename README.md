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

脚本将输出二进制文件与全部离线只读资源（`lexicon.bin`、`grammar.gram`、`neural_lm.bin`、`neural_v3.bin`、`english.bin`、`strokes.bin`、`variants.bin`、`symbol_hints.txt`）的 `SHA-256` 摘要（其中 `strokes.bin` 可与本仓库 [`Resources/strokes.bin`](./Resources/strokes.bin) 逐字节比对），并逐项检验动态库依赖、未定义外部符号表、签名权限（Entitlements）及隐私清单：

- 最新构建实测输出见：[AUDIT_REPORT.txt](./AUDIT_REPORT.txt)

---

## 三、仓库目录说明

- [`verify_mosto_ipa.sh`](./verify_mosto_ipa.sh)：独立二进制零联网、零剪贴板、零共享容器核验脚本（MIT 许可）
- [`PrivacyInfo.xcprivacy`](./PrivacyInfo.xcprivacy)：伴侣主应用随包提交 Apple App Store 的官方隐私清单原件
- [`Keyboard-PrivacyInfo.xcprivacy`](./Keyboard-PrivacyInfo.xcprivacy)：键盘扩展（`MossOttoKeyboardExt.appex`）随包提交 Apple App Store 的官方隐私清单原件
- [`AUDIT_REPORT.txt`](./AUDIT_REPORT.txt)：最新发行版编译产物的 Mach-O 符号与权限自动审计记录
- [`ThirdParty/`](./ThirdParty/)：内置开放语言数据与离线手写笔画模板（《通用规范汉字表》、万象语法模型 `CC-BY-4.0`、`LCCC (MIT)`、`CrossWOZ (Apache-2.0)`、`ShareGPT-ZH (Apache-2.0)`、`pinyin-data`、`chinese-xinhua`、`OpenCC`、`SymSpell`、`Emojibase`、`Unicode CLDR`、`AnimCJK`、`Make Me a Hanzi`）的原始许可证全文
- [`Tools/build_strokes.py`](./Tools/build_strokes.py) 与 [`Resources/strokes.bin`](./Resources/strokes.bin)：依据 Arphic Public License §2(b) 公开的纯离线手写笔画模板构建脚本及只读二进制产物（10,315 条模板，可用于与 App Store / TestFlight 包内 `strokes.bin` 逐字节 SHA-256 核验）
- [`docs/`](./docs/)：官方网站与离线一致的隐私政策、用户协议与第三方合规致谢静态页面

---

## 四、问题反馈与词库建议

欢迎在本仓库的 **Issues** 提交漏词建议、多音字反馈、手感建议或兼容性问题，或发送邮件至：
- 官方支持：`support@mostoworks.com`
- 隐私合规：`privacy@mostoworks.com`
- 官方网站：https://mostoworks.com/keyboard/
