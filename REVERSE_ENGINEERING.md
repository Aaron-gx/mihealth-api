# 小米运动健康全量分析记录

日期：2026-11-10。目标为本工作区 `../sample/base.apk`，不是线上最新 App 或所有手表固件。

## 当前结论

本轮完成全 APK 声明索引、Java/Smali 批量导出、内置 JavaScript 分块与源图恢复、全部 native 库符号清点，并将健康云及关键设备协议做成可测试的 Python 实现。**尚未达到“所有 App 功能都已逆向并经过在线/设备验收”**：最初云探测超时，现已成功只读查询八类产品接口；真实设备及其他动态服务内容仍未提供运行证据，第三方 native 库也没有逐函数语义复核。

| 范围 | 已完成的静态工作 | 验证边界 |
|---|---|---|
| APK 身份/manifest | com.mi.health 3.59.0 / 359000，minSdk26 / targetSdk35，122项权限 | 未验证 APK 签名、未启动 App |
| 全部 DEX | 13 DEX、106,581 类、707,325 方法、454,320 字段；每个 DEX 校验 SHA1/Adler32/边界 | 声明与字节码完整，不代表每个方法语义均已人工解释 |
| Java/Smali | 67,153 个导出单元；原始106,581类全部映射到源码拥有者；逐文件hash检查通过 | 385单元有反编译问题，其中195单元仅有Smali；对应fallback无缺失 |
| HTTP | 120服务、542条声明，GET315 / POST227；13条动态URL，另有空路径占位 | 非空path共526；声明不能直接等同可用固定接口 |
| JSON | 1,197个带显式 Gson别名的模型、4,649字段 | 无显式注解字段另保留在全类定义；服务端接受性待验证 |
| 健康云实现 | 六服务118个固定绑定、73个递归DTO别名模型 | 离线合同通过；八类产品查询现已在线通过，非全部118端点验收 |
| 内置JS | 8包全部静态解析，9,683,050 AST节点，12,600 factory声明候选，31/31源图源文件恢复 | factory跨包可重复；完整语法/原文字节不是完整运行语义 |
| Protobuf | 58份原文、370 message、28 enum，缺失import为0 | 含标准类型、IPC、遥测和设置，不能全称为设备控制协议 |
| native库 | 129库全部ELF符号/JNI清点，1062条JNI导出记录（含ABI重复） | 只对两个关键业务库做函数级导出，未复核其余库全部语义 |
| 原生加密/压缩 | B-163完整共享点、wire编码、私钥mask、限长zlib解压 | Python为离线参考实现；未执行原库，未做真实绑定 |
| 二进制健康/GPS | 69 schema、88版本路由，按原解析器端序/字段顺序实现 | 3份原始schema数值宽度矛盾严格拒绝，未用真实健康文件实测 |
| 设备升级 | HY家族分帧/CRC/重组/响应离线codec | 不代表其他General/Eco/Huami家族，也未刷固件 |

所有分析产物在工作区 `../analysis/reconstruction/`，新增 JADX JAR 位于 `D:/Software/jadx-headless-mcp/`。未启动 ADB、模拟器、App 或开发服务器；未执行真实云端写入、绑定、通知或 OTA。本轮原始个人配置、数据库和既有导出未改动。

## 产物导航

| 路径（相对 analysis/reconstruction） | 内容 |
|---|---|
| `dex-index/summary.json` | 原 APK/13 DEX hash、定义数量、完整性 |
| `dex-index/classes.jsonl` / `all-classes.txt` | 全部类/方法/字段/注解/代码offset，取消旧5000条截断 |
| `dex-index/http-contracts.jsonl` | HTTP及参数绑定、原始注解、BaseUrl/Secret |
| `dex-index/annotation-map.json` / `retrofit-xrefs/` | 混淆注解真实指令分支及下游调用证据 |
| `dex-index/wire-models.jsonl` | 所有显式 Gson字段别名 |
| `dex-index/members.jsonl` | 11,241个ZIP成员的逐项hash和分类 |
| `jadx/sources.jsonl` / `sources/` | 每导出单元的源码/Smali位置、hash、反编译错误标记 |
| `jadx/class-source-owners.jsonl` / `class-coverage.json` | 原始类到导出源码拥有者映射；额外23个JADX身份单独计数 |
| `jadx/completion.json` | Java/Smali导出完成性、缺失项、fallback数量和总字节数 |
| `cloud-contracts.json` | 六服务合同、DTO、调用者时间单位及默认值证据 |
| `cloud-readonly-probe.json` | 只读在线探测状态；不保存凭据、签名URL或健康值 |
| `device/DEVICE_REPORT.md` | 绑定、BLE、表盘、OTA、通知、NFC的具体类/方法与未知项 |
| `native/NATIVE_REPORT.md` | 两个核心ARM64库的地址、伪C/汇编/调用表/算法证据 |
| `javascript/ASSET_REPORT.md` | 8包封装、AST/模块/源图/Proto恢复方法及局限 |
| `javascript/code-index/verification.json` | 全部12,600原片段的原字节范围及三种文件hash校验 |
| `javascript/rea-static-evidence.json` | 整包与两个聚焦模块的REA静态证据 |

67,153 是关闭匿名类内联等选项后的导出单元数量；REA默认解析报告49,984顶层类。这两项与原始DEX类定义数不是同一种计数，不能相加。JADX核心自报 dev，固定上游headless包为0.7.1，以JAR SHA256而非显示版本串绑定工具身份。

最终 `jadx/completion.json` 为 complete_export=true：Java导出文本341,453,676字节，fallback Smali21,390,312字节，缺失导出单元0，缺失fallback0。这里的“完成”是文件导出及完整性校验，all_method_semantics_verified 仍为 false。

## 已落地的代码

- `mihealth_client.py`：params/key_list/did/timestamp、snake_case及秒单位、FDS独立签名前缀、轨迹POST、HTTP临时错误重试、业务错误、完整请求窗口、分页不完整标记、水位末页与事件保序。
- `cloud_api.py`：六服务118绑定，常用医疗/项目/统计/饮食/计划/轨迹/数据上传删除方法；写操作禁止传输及认证后自动重发。
- `fds.py`：独立Session、无健康Cookie、限大小、流式写目标目录、原子替换和签名URL脱敏。
- `device_protocol.py`：schema目录/版本路由/二进制解码、GPS及HY OTA离线codec。
- `native_crypto.py`：sect163r2/B-163，24字节小端私钥，48字节x||y公钥和共享点；原生mask及zlib解压边界。
- `login.py`：设备号一致性、真实serviceToken缺失失败、登录重试/资源关闭修复。
- `server.py` / `tools/export_all.py`：同步修正下游旧字段、单位、运动汇总列表及亲友UID，避免客户端已改而网关/脚本仍发送旧合同。

## 关键协议发现

1. 最新数据字段是 `params`，不是 Kotlin 属性名 `dataList`；饮食汇总是 `key_list`，不是时间窗口对象。
2. FDS body 为 `did` / `timestamp`；请求URL包含 `/healthapp/`，签名却必须剥离该前缀。两层已分别测试。
3. 旧健康云时间范围为秒，HealthKit新线才乘1000。Stat实际调用省略窗口，显式窗口单位仍未知，未伪造默认单位。
4. 时间范围换成真正wire字段后，不能沿用过去错误camelCase探测得出的“近期起点拉全部历史”假设。现在保留完整请求范围，停滞游标不标为完成。
5. 水位流必须保留多key、多sid及更新/删除顺序，不能按同秒去重。最后一页也必须写入并推进游标。
6. native绑定不是按24字节私钥猜出的P-192：函数常量和运算证明为B-163，共享结果包含x和y。独立Node/OpenSSL向量验证了Python实现。
7. 原生 `compressExternal` 返回空数组，是原包stub；不能凭函数名假造压缩功能。
8. BinarySchemaDecoder默认标量小端；HY OTA某些字段却是大端。位域还独立受highBitFirst控制，不能全局套一个端序。

## 证据锚点

- REA APK声明：`ev_a69be3d43ffc7e761f6fa3d1eb89833708cd0d36ea4304efb3fa1bb18d278232`，保存在 `rea-package-4096.json`，解码manifest另存 `AndroidManifest.xml`。
- REA归档图：`ev_2bcb523e1361573c84d276cc199cf6e7a3ef73f4293716aa067aa8b1eb2e1cf5`，完整bundle在 `D:/Data/NorthStarBuild/logs/xiaomi-apk-inventory-evidence.json`。节点/边/成员出现次数与ZIP成员数定义不同。
- Retrofit真实绑定：classes12.dex / `ekm$a.e` code_offset2135196、`g` 2130312；完整分支与注解默认值保留在索引。
- JADX官方JAR SHA256：`6e5eacf500b64292bfb73c49797c1958f6ee44646e43e868039ae7feb573ff75`。
- native为 **direct Ghidra静态fallback**，不是REA native成功调用；Windows集成provider未覆盖本次ARM64路径。已用现有Ghidra导出encrypt507 / compress197个文件内函数，含thunk和225 / 77个带警告函数。伪C不是准确原始C源码。
- REA整plugin JS语义扩展曾耗尽1GB worker堆，保留partial证据；随后8包使用纯Babel AST完成语法/分块/字节hash验证。聚焦dial-commerce及native-bridge模块解析完整，但动态语义仍unknown，不把它写成全包语义已恢复。

## 复现与验证

全部测试只用合成数据、fake transport、离线字节向量和本地APK。Flask测试通过导入前注入假配置/不存在的临时DB，避免读真实配置或启动服务器。

```powershell
$env:TEMP='D:/Data/NorthStarBuild/temp'
$env:TMP=$env:TEMP
python -W error::ResourceWarning -m unittest discover -s tests -q
node --test tests/test_js_assets.cjs
git diff --check

python tools/recon.py status
python tools/recon.py classes --query Ota --limit 20
python tools/recon.py source com.xiaomi.fit.fitness.parser.schema.BinarySchemaDecoder
python tools/recon.py contracts --query getFDSDownloadUrl --limit 1
```

完整提取/分块命令见专项报告。Java导出可断点续跑；显式选择D盘临时目录，按进程限制新增类数，避免大APK单进程堆不断增长。导出器不会运行目标APK。

```powershell
python tools/decompile_apk.py ../sample/base.apk --out ../analysis/reconstruction/jadx --jar D:/Software/jadx-headless-mcp/jadx-headless-mcp-0.7.1-all.jar --jdk D:/Software/jdk-21.0.12.1+1 --temp D:/Data/NorthStarBuild/temp
```

首次静态交付Python 130项、Node 4项测试通过，当时只读云探测为ReadTimeout；未重试登录、发送验证码或执行真实写操作。完整请求范围下的真实全历史分页和数据完整性仍不能由离线测试证明。

## 仍待补足的验收

| 事项 | 现有产物 | 还缺的证据 |
|---|---|---|
| 六服务线上可用性 | 固定绑定、合同测试与八类产品查询成功 | 其余端点、真实非空训练/路线样本及全部写操作的实际行为 |
| 绑定完整状态机/BLE通知 | Java、JNI算法、channel源码和边界报告 | 对应设备的握手/通知/断连重连及能力协商记录 |
| 所有OTA家族、表盘下发 | 全源码/声明，HY离线codec | 具体型号、固件/表盘包及设备交互记录；不能泛化HY行为 |
| NFC/支付/eSIM | 源码与HTTP/Proto索引 | 硬件/系统服务、授权/区域与服务端状态；未尝试真实操作 |
| 其他native库完整语义 | 全129库符号/JNI清单 | 其余第三方库逐函数分析；不能把符号清点算作算法复原 |
| 动态资源/服务端逻辑 | APK内8包及接口声明 | 实际下载版本/资源和服务响应；APK不包含服务端实现 |
| Stat显式时间窗口 | nullable DTO和实际省略调用 | 使用非空窗口的真实调用/服务响应 |

以上是明确未完成项，不以“接口可查”“空响应”“代码已导出”替代可用验收。反编译资源、凭据、健康库和原始APK未提交或公开发布。


## 产品功能落地（2026-11-11补充）

新增 `health_features.py` 和看板功能中心；工作站客户端及固定绑定同步更新，Web与原生Android提供八分类、路线详情、CSV导出/分享，Agent新增 `health.xiaomi`。七类快照沿既有healthTelemetry域同步，单项失败保留旧值。此轮不是再次导出源码，而是把已验证能力接入实际功能入口。

云端本人账号只读检查：latest/diet/food/training/routes/weight_plan/medical/project全部成功。无训练计划通过plan_exist识别；路线每页10条成功，30条请求返回-8。latest的57条多源数据按key归并为10个指标，不能在前50条截断导致丢指标。测试日志仅记录状态、条数和字段名，未保存健康值、token或签名链接。

当前Python 145项与Node资产4项通过；工作站的接口/页面/Agent/同步回归、构建和Android类型检查另见相邻项目 `docs/adr/0012-xiaomi-feature-integration.md`。仍未部署、制作本轮安装包、执行ADB或设备操作。路线详情没有真实路线样本，已有合同/模拟验证不等于真机或全部云功能验收。
