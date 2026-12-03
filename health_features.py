"""User-facing, read-only health features shared with the NorthStar collector.

No configuration, database or network is touched on import. All cloud calls
are selected here; callers cannot supply an arbitrary endpoint or write action.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from cloud_api import MiHealthCloudAPI
from mihealth_client import AuthError, client_from_config, load_config

SECTIONS = ("latest", "diet", "training", "routes", "food", "route_detail", "medical", "project", "weight_plan")
TITLES = {"latest": "更多健康指标", "diet": "饮食记录", "training": "本周训练计划",
          "routes": "运动路线", "food": "食物查询", "route_detail": "路线详情",
          "medical": "医疗记录", "project": "健康项目记录", "weight_plan": "体重管理计划"}
KEYS = ("steps", "calories", "heart_rate", "spo2", "stress", "weight", "pai", "vo2_max", "blood_pressure", "blood_sugar", "energy", "intensity", "valid_stand", "menstruation")
LABELS = {"steps": "步数", "calories": "热量", "heart_rate": "心率", "bpm": "心率", "spo2": "血氧",
          "stress": "压力", "stress_value": "压力", "weight": "体重", "pai": "活力指数", "vo2_max": "最大摄氧量",
          "blood_pressure": "血压", "blood_sugar": "血糖", "energy": "能量", "intensity": "活动强度",
          "valid_stand": "站立", "menstruation": "经期", "duration": "时长", "distance": "距离",
          "food_name": "食物", "food_weight": "食物重量", "protein": "蛋白质", "fat": "脂肪",
          "carbohydrate": "碳水化合物", "plan_name": "计划", "name": "名称", "title": "名称",
          "dining": "餐次", "route_name": "路线", "route_id": "路线编号", "start_time": "开始时间",
          "end_time": "结束时间", "status": "状态", "goal": "目标", "day": "日期", "week": "周",
          "calory": "热量", "defaultQuantity": "默认份量", "unit": "单位",
          "quantifierList": "份量换算", "height": "身高", "birthday": "出生日期", "gender": "性别编码", "tips": "提示",
          "high_zone_pai": "高强度活力", "medium_zone_pai": "中强度活力", "low_zone_pai": "低强度活力",
          "daily_pai": "当日活力", "total_pai": "总活力", "date_time": "日期", "type": "类型编码",
          "vo2_max_level": "摄氧量等级编码", "systolic": "收缩压", "diastolic": "舒张压", "value": "数值", "source": "来源"}
UNITS = {"steps": "步", "calories": "千卡", "bpm": "次/分", "spo2": "%", "weight": "kg", "distance": "m", "duration": "秒"}
PRIVATE = {"url", "download_url", "upload_url", "service_token", "servicetoken", "ssecurity", "pass_token", "passtoken", "token", "signature", "authorization", "cookie", "apikey", "api_key", "password", "secret", "headers", "imgurl", "downloadurl", "uploadurl", "avatarurl", "pictureurl"}


def safe_value(value, depth=0):
    if depth > 5:
        return "…"
    if isinstance(value, dict):
        return {str(k): safe_value(v, depth+1) for k, v in list(value.items())[:40]
                if str(k).lower() not in PRIVATE and not str(k).lower().endswith(("url", "urls"))}
    if isinstance(value, list):
        return [safe_value(v, depth+1) for v in value[:50]]
    return value[:2000] if isinstance(value, str) else value


def record(row, index=0, section="latest"):
    if not isinstance(row, dict):
        row = {"value": row}
    row = dict(row)
    value = row.get("value")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            pass
    if isinstance(value, dict):
        row = {**{k: v for k, v in row.items() if k != "value"}, **value}
    row = safe_value(row)
    title = row.get("food_name") or row.get("route_name") or row.get("plan_name") or row.get("name") or row.get("title") or LABELS.get(row.get("key"), row.get("key")) or f"记录 {index+1}"
    excluded = {"value", "key", "time", "_t", "sid", "zone_name", "zone_offset", "update_time", "watermark", "family", "ts", "num", "id", "healthLight"}
    fields = [{"key": k, "label": ("重量" if k == "weight" and section in ("food", "diet") else LABELS.get(k, k)), "value": v,
               "unit": UNITS.get(k, "") if section == "latest" and k not in ("duration", "distance") else ""}
              for k, v in row.items() if k not in excluded and v is not None]
    if not fields and value is not None and not isinstance(value, dict):
        fields = [{"key": "value", "label": "数值", "value": safe_value(value), "unit": ""}]
    truncated = False
    for field in fields[:16]:
        display = field['value']
        if isinstance(display, (dict, list)):
            display = json.dumps(display, ensure_ascii=False, separators=(",", ":"))
        if isinstance(display, str) and len(display) > 600:
            field['value'] = display[:600] + "…（内容过长，已截取）"
            truncated = True
    return {"id": str(row.get("route_id") or row.get("id") or index), "title": str(title)[:150],
            "time": row.get("time") or row.get("_t"), "fields": fields[:16], "truncated": truncated or len(fields) > 16}


def unpack(response):
    result = response.get("result") if isinstance(response, dict) and "result" in response else response
    if result is None:
        return [], False
    if isinstance(result, list):
        return result, False
    if isinstance(result, dict):
        for key in ("data_list", "diet_records", "route_list", "food_list", "foods", "items", "list", "plans", "week_plan", "summaries"):
            if isinstance(result.get(key), list):
                return result[key], bool(result.get("has_more"))
        # Some latest endpoints return a dictionary keyed by metric.
        if result and all(isinstance(v, list) for v in result.values()):
            return [dict(item, key=item.get("key", key)) if isinstance(item, dict) else {"key": key, "value": item}
                    for key, values in result.items() for item in values], False
        return ([result] if result else []), bool(result.get("has_more"))
    return [{"value": result}], False


def mirror_records(path, section, start_ms, end_ms):
    """Read an existing local mirror; never create/migrate the real database."""
    if not path or not Path(path).is_file() or section not in ("latest", "diet", "medical", "project"):
        return None
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        table = "dedup" if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dedup'").fetchone() else "records"
        if section == "latest":
            rows = []
            for key in KEYS:
                item = db.execute(f"SELECT * FROM {table} WHERE family='fitness' AND key=? ORDER BY ts DESC LIMIT 1", (key,)).fetchone()
                if item:
                    rows.append(dict(item, time=item["ts"]))
        else:
            rows = [dict(it, time=it["ts"]) for it in db.execute(f"SELECT * FROM {table} WHERE family=? AND ts BETWEEN ? AND ? ORDER BY ts DESC LIMIT 51", (section, start_ms//1000, end_ms//1000))]
    return rows


def query_feature(client, section, params=None, *, mirror=None, now_ms=None):
    if section not in SECTIONS:
        raise ValueError("unknown health feature")
    params = params or {}
    days = int(params.get("days", 7))
    if not 1 <= days <= 90:
        raise ValueError("days must be between 1 and 90")
    now_ms = int(now_ms or time.time()*1000)
    start_ms = now_ms-days*86400000
    fetched = dt.datetime.now(dt.timezone.utc).isoformat()
    rows = mirror_records(mirror, section, start_ms, now_ms) if params.get("refresh") != "1" else None
    source = "mirror" if rows is not None else "cloud"
    more = False
    empty_reason = ""
    if rows is None:
        api = MiHealthCloudAPI(client)
        if section == "latest":
            response = client.get_latest_fitness_data([(key, 1) for key in KEYS])
        elif section == "diet":
            response = client.get_diet_records_by_time(start_ms//1000, now_ms//1000, limit=50, max_pages=1)
        elif section == "training":
            # week_plan returns -8 when the account has never created a plan.
            # The entrance API explicitly distinguishes templates from user plans.
            state = api.request("TrainingPlanApiService.getPlanTypeList")
            state = state.get("result") if isinstance(state, dict) else None
            if isinstance(state, dict) and state.get("plan_exist") is False:
                response = {"result": []}
                empty_reason = "当前账号尚未创建训练计划，请先在小米运动健康中创建并同步。"
            else:
                response = api.get_current_week_training_plan()
        elif section == "routes":
            response = client.get_routes_list(limit=10, max_pages=1)
        elif section == "food":
            word = str(params.get("q", "")).strip()
            if not 1 <= len(word) <= 60:
                raise ValueError("请输入1至60字的食物名称")
            response = api.search_food(word)
        elif section in ("medical", "project"):
            key = str(params.get("key", "")).strip() or None
            if key and len(key) > 60:
                raise ValueError("数据类型过长")
            endpoint = "getMedicalDataByTime" if section == "medical" else "getProjectDataByTime"
            response = api.request("FitnessApiService."+endpoint, {"key": key, "start_time": start_ms//1000,
                "end_time": now_ms//1000, "reverse": True, "limit": 50})
        elif section == "weight_plan":
            response = api.get_weight_loss_user()
        else:
            route_id = str(params.get("id", "")).strip()
            if not route_id or len(route_id) > 160:
                raise ValueError("请选择有效路线")
            response = client.get_routes_info([route_id])
        rows, more = unpack(response)
    if section == "latest":
        # Latest responses can contain many device sources for the same metric.
        # Preserve all metric kinds rather than truncating the first 50 sources.
        newest = {}
        for row in rows:
            if not isinstance(row, dict) or not row.get("key"):
                continue
            key = row["key"]
            def stamp(item):
                try:
                    return float(item.get("time") or item.get("_t") or item.get("ts") or 0)
                except (TypeError, ValueError):
                    return 0
            if key not in newest or stamp(row) > stamp(newest[key]):
                newest[key] = row
        rows = [newest[key] for key in KEYS if key in newest]
    note = "本地已同步记录；不代表云端最新状态" if source == "mirror" else "小米云端查询结果"
    if section == "latest":
        note += "；每项取各设备来源中最近的一条记录，步数/热量为单条上报值，今日合计请看概览"
    items = [record(row, index, section) for index, row in enumerate(rows[:50])]
    # Seven snapshots share a 512KiB sync domain with the core telemetry.
    # Bound user-facing packs independently; never upload raw waveform files.
    limited, size = [], 0
    for item in items:
        length = len(json.dumps(item, ensure_ascii=False).encode("utf-8"))
        if size + length > 56000:
            more = True
            break
        limited.append(item)
        size += length
    return {"ok": True, "section": section, "title": TITLES[section], "items": limited,
            "source": source, "fetchedAt": fetched, "hasMore": bool(more or len(rows)>50 or any(item["truncated"] for item in limited)),
            "rangeDays": days if section in ("diet", "medical", "project") else None, "note": note, "emptyReason": empty_reason}


def failed(section, error):
    return {"ok": False, "section": section, "title": TITLES.get(section, "小米健康"),
            "error": "小米登录已过期，请更新账号会话" if isinstance(error, AuthError) else "暂时无法查询小米云端，请检查连接或账号会话后重试",
            "code": "XIAOMI_AUTH" if isinstance(error, AuthError) else "XIAOMI_UNAVAILABLE",
            "checkedAt": dt.datetime.now(dt.timezone.utc).isoformat()}


def collect_feature_snapshots(factory):
    sections = ("latest", "diet", "training", "routes", "weight_plan", "medical", "project")
    def one(section):
        client = factory()
        try:
            return query_feature(client, section)
        except Exception as error:
            return failed(section, error)
        finally:
            client.http.close()
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(sections, pool.map(one, sections)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("section", choices=SECTIONS)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--mirror", default="")
    args = parser.parse_args()
    client = None
    try:
        params = json.loads(sys.stdin.read(4096) or "{}")
        client = client_from_config(load_config(str(args.config)), timeout=(4, 8), max_retries=0)
        result = query_feature(client, args.section, params, mirror=args.mirror)
    except ValueError as error:
        result = {"ok": False, "error": str(error), "code": "INVALID_INPUT"}
    except Exception as error:
        result = failed(args.section, error)
    finally:
        if client is not None:
            client.http.close()
    json.dump(result, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
