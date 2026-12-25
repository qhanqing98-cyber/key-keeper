# -*- coding: utf-8 -*-
"""KeyKeeper 启动入口。

真正的代码按层拆在 kk/ 目录里：
    kk/config.py    常量
    kk/storage.py   数据结构
    kk/crypto.py    加解密
    kk/theme.py     配色/样式
    kk/mdview.py    Markdown 渲染
    kk/dialogs.py   弹窗
    kk/pages/       登录页、账号页、文档页
    kk/app.py       主窗口 + main()
"""
from kk.app import main

if __name__ == "__main__":
    main()
