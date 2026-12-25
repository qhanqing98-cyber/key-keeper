# -*- coding: utf-8 -*-
"""数据层：统一数据结构 + 旧版本兼容。

界面层只认 normalize() 之后的结构，因此不需要到处判空、判类型。

标准结构：
    {
      "version": 2,
      "accounts": [{"name", "username", "password", "note"}],
      "docs":     [{"title", "fmt", "content", "created", "updated"}]
    }
"""
import time

from . import config


def now_str() -> str:
    """统一的时间戳格式，直接展示在界面上。"""
    return time.strftime("%Y-%m-%d %H:%M")


def empty_data() -> dict:
    return {"version": config.VAULT_VERSION, "accounts": [], "docs": []}


def normalize(raw) -> dict:
    """把任意历史数据揉成标准结构。

    - v1 时解密出来是 list[账号]，这里自动升级成新结构
    - 字段缺失、类型不对都补默认值
    """
    if isinstance(raw, list):                     # v1：只有账号列表
        raw = {"accounts": raw, "docs": []}
    if not isinstance(raw, dict):
        raw = {}

    accounts = []
    for item in raw.get("accounts") or []:
        if not isinstance(item, dict):
            continue
        accounts.append({key: str(item.get(key) or "")
                         for key in ("name", "username", "password", "note")})

    docs = []
    for item in raw.get("docs") or []:
        if not isinstance(item, dict):
            continue
        fmt = "md" if str(item.get("fmt") or "").lower() == "md" else "txt"
        stamp = str(item.get("updated") or now_str())
        docs.append({
            "title": str(item.get("title") or "未命名文档"),
            "fmt": fmt,
            "content": str(item.get("content") or ""),
            "created": str(item.get("created") or stamp),
            "updated": stamp,
        })

    return {"version": config.VAULT_VERSION, "accounts": accounts, "docs": docs}
