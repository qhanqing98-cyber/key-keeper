# -*- coding: utf-8 -*-
"""KeyKeeper 应用包。

分层约定（自下而上，上层可以引用下层，反之不行）：

    config.py   常量：数据文件位置、加密参数、数据版本
    storage.py  数据结构与版本兼容（normalize）
    crypto.py   加密/解密/落盘
    theme.py    配色、字体、按钮样式
    mdview.py   Markdown 渲染成 tkinter 文本样式
    dialogs.py  弹窗（账号表单、通用确认框）
    pages/      各页面：登录页、账号页、文档页
    app.py      主窗口组装 + 程序入口
"""
