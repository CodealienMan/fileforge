# FileForge

一个简单好用的文件处理工具，支持：

- Word -> PDF
- PDF -> Word
- PDF 合并 / 拆分 / 压缩
- PDF 水印（文字或图片）
- PDF 页面处理（旋转 / 删页）
- PDF 加密 / 解密
- 图片 -> PDF
- 图片格式转换（JPG/PNG/WEBP）
- 图片压缩
- 文本提取（PDF/Word -> TXT）
- OCR 识别（图片/PDF -> TXT）
- 批量处理并打包 ZIP 下载

## 1. 本地开发运行（你自己调试用）

### 1.1 环境要求

- Python 3.10+
- LibreOffice（`soffice`）
- Ghostscript（`gs`）
- Tesseract（`tesseract`）

### 1.2 安装依赖

```bash
cd /path/to/fileforge
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 1.3 启动

```bash
python app.py
```

打开：`http://127.0.0.1:8088`

## 2. Docker 部署（不要求使用者安装转换工具）

如果只在内网测试，可以直接：

```bash
docker compose up -d --build
```

访问：`http://服务器IP:8088`

健康检查：`http://服务器IP:8088/healthz`

### 2.1 文件自动清理（默认已开启）

为避免 `uploads/outputs` 越积越多，系统会自动清理：

- `uploads`：默认保留 2 小时，且最多保留 5 个最新文件
- `outputs`：默认保留 24 小时，且最多保留 30 个最新文件
- 清理检查间隔：120 秒

可在 `.env` 调整：

```env
CLEANUP_UPLOAD_MAX_AGE_HOURS=2
CLEANUP_OUTPUT_MAX_AGE_HOURS=24
CLEANUP_UPLOAD_KEEP_LATEST=5
CLEANUP_OUTPUT_KEEP_LATEST=30
CLEANUP_INTERVAL_SECONDS=120
```

说明：`CLEANUP_*_MAX_AGE_HOURS=0` 表示关闭"按时间删除"，只按"最多保留数量"删除。

## 3. 公网部署（Nginx + HTTPS）

这一套适合"给别人长期使用"。

### 3.1 前置条件

- 域名已解析到服务器公网 IP
- 服务器开放 80/443 端口
- 服务器已安装 Docker + Docker Compose

### 3.2 配置域名和邮箱

```bash
cd /path/to/fileforge
cp .env.example .env
```

编辑 `.env`：

```env
DOMAIN=你的域名
EMAIL=你的邮箱
TZ=Asia/Shanghai
CLEANUP_UPLOAD_MAX_AGE_HOURS=2
CLEANUP_OUTPUT_MAX_AGE_HOURS=24
CLEANUP_UPLOAD_KEEP_LATEST=5
CLEANUP_OUTPUT_KEEP_LATEST=30
CLEANUP_INTERVAL_SECONDS=120
```

### 3.3 申请证书并切到 HTTPS

```bash
./deploy/certbot/init-letsencrypt.sh
```

脚本会自动完成：

1. 启动 `fileforge + nginx`（无证书时先走 HTTP）
2. 调用 certbot 申请 Let's Encrypt 证书
3. 重启 nginx，自动切换到 HTTPS 配置

完成后访问：`https://你的域名`

## 4. 证书续期

手动续期：

```bash
./deploy/certbot/renew-letsencrypt.sh
```

建议在服务器上加定时任务（例如每天凌晨跑一次）：

```cron
0 3 * * * cd /path/to/fileforge && ./deploy/certbot/renew-letsencrypt.sh >> /var/log/fileforge-cert-renew.log 2>&1
```

## 5. 常用运维命令

### 5.1 仅应用（8088）

```bash
# 启动
docker compose up -d --build

# 日志
docker compose logs -f

# 停止
docker compose down
```

### 5.2 公网（Nginx + HTTPS）

```bash
# 启动
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# 查看日志
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f

# 停止
docker compose -f docker-compose.yml -f docker-compose.prod.yml down
```

## 6. 目录说明

- `docker-compose.yml`：应用本体（直接暴露 8088）
- `docker-compose.prod.yml`：生产增强（Nginx + certbot）
- `deploy/nginx/templates/`：HTTP/HTTPS Nginx 模板
- `deploy/certbot/init-letsencrypt.sh`：首次申请证书
- `deploy/certbot/renew-letsencrypt.sh`：续期证书

## 7. 常见问题

1. 证书申请失败

- 确认域名解析已经生效
- 确认 80 端口可从公网访问
- 查看日志：

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f nginx certbot
```

2. 上传大文件超时

可在 `gunicorn.conf.py` 中调大 `timeout`。

3. OCR 中文效果一般

建议在页面语言选择使用 `chi_sim` 或 `eng+chi_sim`。
