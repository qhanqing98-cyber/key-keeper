# 🔐 KeyKeeper — 本地密码保管箱

一个单文件的本地账号密码管理工具（Python + Tkinter），**必须输入主密码才能进入**，所有数据加密存储在本机，不上传任何服务器。

## 特性

- 🔑 主密码解锁：PBKDF2-HMAC-SHA256（60 万次迭代）派生密钥，主密码不落盘、不可找回
- 🔒 Fernet 加密（AES-128-CBC + HMAC-SHA256）：密文存于 `vault.dat`，输错密码直接拒绝
- 📋 账号管理：添加 / 编辑 / 删除 / 搜索，复制账号或密码后 **30 秒自动清空剪贴板**
- 💾 单文件数据库，备份 = 拷走 `vault.dat`
- ⚛️ 原子写入：先写临时文件再替换，断电不损坏数据

## 运行环境

- Python 3.10+（需带 tkinter，Windows 官方安装包默认自带）
- cryptography

```bash
pip install cryptography
```

## 使用

```bash
python keykeeper.py
```

或 Windows 下双击 `启动密码保管箱.bat`。

1. 首次启动 → 设置主密码（生成 `vault.dat`）
2. 之后每次启动 → 输入主密码解锁
3. 在表格中管理账号，顶部搜索框实时过滤

## 加密原理

```
主密码 ──PBKDF2-SHA256(随机盐, 60万次迭代)──▶ 256位密钥
账号列表 ──JSON──▶ Fernet(AES+HMAC)加密──▶ vault.dat
```

- `vault.dat` 结构：`前 16 字节随机盐 + Fernet 密文`
- 主密码不存储在任何地方；安全完全取决于主密码强度（建议 12 位以上混合字符）

## ⚠️ 注意

- **主密码没有任何找回手段**，忘记 = 删除 `vault.dat` 重新开始
- `vault.dat` 已在 `.gitignore` 中排除，**切勿手动提交到 Git 或公开网盘**（会给攻击者留下离线爆破目标）
- 换电脑迁移：拉取代码 + 用安全渠道（加密 U 盘 / 私人网盘）拷贝 `vault.dat`

## License

MIT
