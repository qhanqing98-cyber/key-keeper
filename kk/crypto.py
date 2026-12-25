# -*- coding: utf-8 -*-
"""加密层：与界面完全无关，只负责「密码 ↔ 密文文件」。

原理：
    主密码 + 随机盐 --PBKDF2-SHA256(60 万次)--> 256 位密钥
    数据(dict) --JSON--> 字节 --Fernet(AES-128-CBC + HMAC)--> vault.dat

文件结构：
    [0:16]  16 字节随机盐（明文，用于派生密钥）
    [16:]   Fernet 密文
"""
import base64
import json
import os

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from . import config
from .storage import empty_data, normalize


def derive_key(password: str, salt: bytes) -> bytes:
    """把「主密码 + 盐」揉成一把 32 字节密钥（Fernet 要求 base64 格式）。

    PBKDF2 反复混合 60 万次，让暴力猜测变得极慢；盐随机，所以同一密码在不同保管箱里密钥不同。
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,                 # 32 字节 = 256 位
        salt=salt,
        iterations=config.PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def create_vault(password: str) -> None:
    """首次使用：生成随机盐，把空数据结构加密写入 vault.dat。"""
    salt = os.urandom(16)
    payload = json.dumps(empty_data(), ensure_ascii=False).encode("utf-8")
    token = Fernet(derive_key(password, salt)).encrypt(payload)
    with open(config.VAULT_PATH, "wb") as f:
        f.write(salt + token)


def load_vault(password: str) -> dict:
    """解密 vault.dat；密码错会抛 InvalidToken，文件坏了会抛 ValueError。

    返回的一定是 normalize() 之后的新结构。
    """
    with open(config.VAULT_PATH, "rb") as f:
        blob = f.read()
    if len(blob) <= 16:
        raise ValueError("vault.dat 已损坏（长度不足）")
    salt, token = blob[:16], blob[16:]
    key = derive_key(password, salt)          # 同样的方式重新派生密钥
    data = Fernet(key).decrypt(token)         # 密码错 → 这里抛 InvalidToken
    return normalize(json.loads(data.decode("utf-8")))


def save_vault(password: str, data: dict) -> None:
    """整份数据重新加密写回（全量覆盖，简单可靠）。"""
    with open(config.VAULT_PATH, "rb") as f:
        salt = f.read(16)                     # 盐保持不变，只换密文
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    token = Fernet(derive_key(password, salt)).encrypt(payload)
    # 先写临时文件再原子替换：写到一半断电也不会毁掉原数据
    tmp = config.VAULT_PATH + ".tmp"
    with open(tmp, "wb") as f:
        f.write(salt + token)
    os.replace(tmp, config.VAULT_PATH)
