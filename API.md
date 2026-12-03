# 小米运动健康 3.59.0 协议与客户端

2026-11-10 按完整 APK 重新核对。目标 com.mi.health / versionCode 359000，minSdk 26、targetSdk 35；APK SHA256：

`3f821b273bbfd02c2f71ddb78a07f7b51cf109d045b58499cbd7d297dd628250`

本文的“已确认”指 APK 声明、调用代码或原始指令证据。离线测试不等于服务端接受或设备互操作。当前电脑只读云请求超时，未在线验收通过；本轮未执行真实上传、删除、配对、短信或 OTA。

完整范围和未解项见 [REVERSE_ENGINEERING.md](REVERSE_ENGINEERING.md)。旧文档在工作区 analysis/reconstruction/legacy-API.md，其中 camelCase 请求字段、毫秒 wire 及“近期起点拉全部历史”已被本轮修订取代。

## 完整接口目录

`../analysis/reconstruction/dex-index/http-contracts.jsonl` 含 542 条 HTTP 声明、120 个服务，保留方法、路径、BaseUrl、Secret、参数位置及原始注解。部分为动态 URL 或空路径占位，声明数不等于可调用固定接口数。

```powershell
python tools/recon.py contracts --query diet --limit 10
python tools/recon.py models --query LatestFitnessData
python tools/recon.py source com.xiaomi.fitness.app.CloudInterceptor
```

Retrofit 注解被混淆。GET/POST/Query/Field/Body 等映射来自 classes12.dex 的 ekm$a.e / g 真实分支及下游 okhttp 调用，证据在 dex-index/annotation-map.json、retrofit-xrefs/，不是按名称猜测。

## 客户端

```python
from mihealth_client import client_from_config
from cloud_api import MiHealthCloudAPI, ENDPOINTS
client = client_from_config()
api = MiHealthCloudAPI(client)
latest = client.get_latest_fitness_data([("steps", 1)])
records = api.get_medical_data_by_time("ecg", start_sec, end_sec)
plan = api.get_current_week_training_plan()
# 任意已绑定的固定端点：api.request("服务.方法", 原始wire字典)
```

六个服务 Fitness、Weight、FDS、Track、Route、Training 共 118 个固定路径绑定、73 个可递归 DTO 别名模型。其余服务可查完整声明，不能据此认定认证及业务上下文已经实现。旧 MiHealthClient 的 *_ms 入参保持毫秒兼容，内部序列化为秒；新 cloud_api DTO 层使用原始 wire 值，不隐式换算。已知 Gson 别名会规范化，None 按默认 Gson 行为省略；未知模型不猜必填字段。

## 认证与签名

- 中国区 https://hlth.io.mi.com，海外区 https://region.hlth.io.mi.com。
- Cookie 为 cUserId、serviceToken、locale，配套 ssecurity。登录 SID=miothealth；密码散列为单次 MD5 大写。
- nonce = base64(随机8字节 || 大端int32分钟时间戳)。sessionKey = SHA256(base64decode(ssecurity) || base64decode(nonce))。
- 使用 RC4-drop1024。明文排序参数 SHA1 得到 rc4_hash__，与各参数分别加密；最终 signature 对加密后的排序参数再 SHA1。
- GET 放 query，POST 放 form。读取接口也可能是 POST，例如轨迹列表/详情。
- 普通健康服务 URL 和签名均包含 /app/v1/。
- **FDS URL=/healthapp/service/gen_download_url；签名 path=/service/gen_download_url**。Secret.pathPrefix="healthapp/" 必须从签名路径剥离。call 的 prefix 与 signature_prefix 分别表达这两种语义。
- 六服务默认 encryptResponse=true、filterSignatureKeys=[data]；Route 两个方法仅覆写登录策略。
- 数值业务 code != 0 抛 ApiError，认证错误抛 AuthError，不再将错误响应当空集成功。有副作用请求设置 retries=0、allow_auth_refresh=False，禁止传输重试和认证后自动重发。

## Wire 合同

下列路径除 FDS 外均在 /app/v1/ 下。完整字段与 HTTP 方法见目录和 cloud_api.ENDPOINTS。

| 端点 | HTTP | 核心 JSON 字段 |
|---|---|---|
| data/get_fitness_data_by_time | GET | key,start_time,end_time,reverse,next_key |
| data/get_medical_data_by_time | GET | 同上 |
| data/get_sport_records_by_time | GET | start_time,end_time,next_key,limit,reverse,category? |
| data/get_project_data_by_time | GET | key,start_time,end_time,reverse,next_key,limit? |
| data/get_latest_fitness_data / get_latest_medical_data | GET | **params**:[{key,limit,time?}] |
| data/get_fitness_data_by_watermark / get_sport_records_by_watermark | GET | phone_id,watermark |
| data/get_aggregated_fitness_data_by_time | GET | tag,key,start_time,end_time,reverse,limit,next_key |
| data/get_aggregated_fitness_data_by_watermark | GET | tag,phone_id,watermark,limit? |
| statistics/get_stat_data_by_time | GET | tag,key,next_key,limit,reverse,start_time?,end_time? |
| statistics/scan_sport_summary | GET | category?,granularity,start_time?,end_time?,limit,next_key?,stats_type,zone_offset；列表为 **summaries** |
| statistics/batch_get_sport_summary | GET | key_list |
| data/get_diet_records_by_time | GET | start_time,end_time,dining,limit,reverse,next_key |
| statistics/batch_get_diet_summary | GET | **key_list**:[{granularity,stats_type,time,zone_offset}] |
| relatives/get_fitness_data / get_aggregated_data | GET | **relative_uid**,tag,key,start_time,end_time,reverse,next_key,limit |
| relatives/get_latest_data | GET | relative_uid |
| running_route/get_user_routes_list | POST | start_time,next_key,limit,reverse,origin_type |
| running_route/get_user_routes_info | POST | route_ids |
| healthapp/service/gen_download_url | GET | **did**,items:[{suffix,**timestamp**}] |

健康/医疗/运动/聚合旧云时间范围为秒；CloudSyncLineRouter 的 HealthKit 新线才乘 1000。SportSummary 和亲友调用者还有秒命名/时区秒运算证据。轨迹库 start_time 保持原始 wire 值，不自动套用健康数据转换。

**Stat 可选时间窗口的单位仍未知**：APK 睡眠统计实际将它们设为 null。便捷方法默认省略；网关 /api/stat/<key> 仅接受明确的原始 start_time/end_time，不悄悄转换旧 start/end。

SportSummary 构造器默认 granularity=total、limit=1（非 total 为100）、stats_type=sport_stats_all（有 category 则 sport_stats_category）、zone_offset=0，空时间窗口省略。

饮食汇总使用当地零点秒；默认 granularity=daily、stats_type=diet_stats_all、zone_offset=28800。get_diet_summary(start_sec,end_sec) 构建日键，get_diet_summary_keys 接受精确 key_list。食物收藏等 GET 副作用也关闭自动重放。训练问卷 getAbilityPlanQuestion()V 是空路径、无参数、void 占位，行为未确认，未伪造问卷 URL。

17 个 CloudKey：steps, calories, sleep, heart_rate, stress, spo2, intensity, valid_stand, energy, goal, pai, blood_pressure, blood_sugar, headset, weight, vo2_max, menstruation。这是健康键集合，不是 App 全部功能集合。常见记录含 sid,key,time,value,zone_offset,update_time,watermark，value 可能是内嵌 JSON 字符串。

## 文件、设备与原生协议

FDS 返回值含 url,method,expires_time,obj_name,obj_key。先从 gen_fds_download_url 的 result 映射选实际 FDSResultValue，再调用：

```python
from fds import download_fds_file
path = download_fds_file(fds_value, destination="D:/Data/route.bin")
```

独立 Session 不向文件站点附带健康 Cookie；限制大小、流式写目标目录临时文件并原子替换，错误不暴露签名 URL。离线测试不代表已成功在线取得预签名 URL。

device_protocol.py 读取原包 69 份 schema、88 条版本路由。标量小端，位域按 highBitFirst；按 properties 插入顺序解析，原实现忽略 fieldOrder。3 份 schema 类型与宽度矛盾会明确拒绝；目录完整不等于所有型号可解析。提供 GPS schema 解析和 **HY 一种 OTA 家族**的分帧、CRC16/IBM、重组与响应解码，不连接设备。

native_crypto.py 对照两库 Ghidra 静态伪代码及指令实现 B-163/sect163r2：24字节小端私钥，保留低162位；公钥和共享结果均为48字节 x||y，不能替换成 P-192 或 x-only ECDH。解压为 zlib-wrapped DEFLATE；原 compressExternal 返回空数组，是 stub。

## 分页、同步与网关

时间分页发送整个请求窗口和 next_key，不再将起点缩到最近一天。旧 camelCase 测量不能证明正确字段下服务端忽略时间范围；全历史及完成性仍需成功云响应验证。达到页数上限或游标重复保留不完整标志。

水位流使用 watermark，末页及末页水位都持久化。返回事件保留服务器顺序，不合并同秒不同 key/sid 或覆盖更新/删除。on_page 流式模式不累积全量记录。认证和业务错误不能写成同步完成。

server.py 保留 SQLite/看板，医疗/项目/聚合公开 start/end 毫秒入参转 wire 秒；运动汇总使用真实默认值和 summaries；亲友使用 UID；云错误返回 JSON。Flask 验证使用测试客户端，未启动服务器、模拟器或 ADB。

实体设备绑定、表盘下发、所有 OTA 家族、NFC/支付、全部第三方 native 库语义、动态下载资源和服务端行为仍需对应证据，不能据静态目录宣称全功能实测完成。


## 功能中心只读接口（2026-11-11）

`GET /api/features/<section>?refresh=1&days=7&q=&id=` 将固定能力接入看板；八分类与路线详情的section分别为latest/diet/food/training/routes/route_detail/weight_plan/medical/project。饮食/医疗/项目范围为1至90天；latest按key取设备来源最近值，单条步数/热量不是今日合计。refresh不为1时可读取已存在SQLite镜像，不创建真实库。

食物搜索q必填，路线详情id必填。返回ok/items/source/fetchedAt/rangeDays/hasMore/note，记录字段与长内容受限，不返回token或预签名URL。失败返回非2xx和清晰错误，不返回空成功。训练先查plan_exist，未建计划不请求旧week_plan；个人路线默认每页10条，首游标为空字符串，使用POST。

2026-11-11八分类真实只读查询均成功，路线详情尚无真实路线样本。数据写入、账号刷新、设备控制、OTA及全历史完整性未由这次验收证明。
