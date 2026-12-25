# -*- coding: utf-8 -*-
"""常量层：数据文件位置、加密参数、数据版本。

单独成一层的好处是「测试要换 vault 路径」只改一处：
crypto / pages 里一律写 config.VAULT_PATH，而不是 from config import VAULT_PATH，
否则 import 那一刻路径就被固化了，后面改 config 也不会生效。
"""
import os

# 本文件在 kk/ 目录里，再上一层才是项目根目录
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAULT_PATH = os.path.join(APP_DIR, "vault.dat")

PBKDF2_ITERATIONS = 600_000   # 迭代次数：越高越抗暴力破解，代价是每次解锁稍慢
VAULT_VERSION = 2             # 1 = 只有账号；2 = 账号 + 文档
