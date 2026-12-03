# 逆向记录入口

2026-11-10 已按完整 APK 重建索引。早期笔记含每 DEX 5000 条截断、未识别类级 Secret、序列化名错误等问题；原文保存在工作区 analysis/reconstruction/legacy-NOTES.md，不再作为当前协议依据。

- [协议与客户端](API.md)
- [全量范围与证据](REVERSE_ENGINEERING.md)
- DEX / Retrofit / Gson：../analysis/reconstruction/dex-index/
- Java / Smali：../analysis/reconstruction/jadx/
- 设备：../analysis/reconstruction/device/DEVICE_REPORT.md
- Native：../analysis/reconstruction/native/NATIVE_REPORT.md
- JS / 源图 / Protobuf：../analysis/reconstruction/javascript/ASSET_REPORT.md
- 本机只读云探测：../analysis/reconstruction/cloud-readonly-probe.json，仅状态/字段/计数，不保存健康值或凭据。

完整索引与在线可用是两种证据；当前云请求超时，不能宣布所有云端/设备功能验收通过。
