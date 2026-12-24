# Legal Management Suite

一套面向企业法务与知识产权团队的轻量化全栈管理系统，包含 **诉讼案件管理**（`legal-cases`）与 **知识产权管理**（`legal-ip`）两个独立子系统。

前端基于 Vue 3 + Vite + Tailwind CSS + ECharts 构建，后端采用 FastAPI + SQLite，支持开箱即用、独立部署或通过反向代理嵌入现有门户。

## 项目结构

```text
legal-management-suite/
├── DESIGN.md                  # 视觉与交互设计规范
├── legal-cases/               # 诉讼案件管理系统（默认端口 8001）
│   ├── backend/               # FastAPI + SQLite 后端
│   └── frontend/              # Vue 3 + Vite 前端
└── legal-ip/                  # 知识产权管理系统（默认端口 8002）
    ├── backend/               # FastAPI + SQLite 后端
    └── frontend/              # Vue 3 + Vite 前端
```

## 主要功能

### 诉讼案件管理 (`legal-cases`)
- 案件全生命周期台账（收案、审级程序串联、开庭日历、结案与判裁比统计）
- 待办事项管理、字段词典维护与多维度筛选检索（支持 `Ctrl+K` 全局快捷搜索）
- 内置办案工具：诉讼费用测算、逾期/迟延履行利息计算、法定期限与保全续封推算
- 统计分析看板（支持 PDF / PPT 报告导出）与 Excel 台账导出

### 知识产权管理 (`legal-ip`)
- 商标、专利、著作权、软件著作权、域名统一资产池与档案管理
- 官期监控预警（续展、宽展、撤三满三年风险、专利年费等）
- 争议与维权程序跟踪、许可备案与权属变动台账、费用与代理机构管理
- 外部平台账号凭据加密托管（打印与导出自动脱敏）
- 多维度统计分析（支持 PDF / PPT 报告导出）与 Excel 台账导出

### 通用与安全能力
- RBAC 三级权限控制（`admin` / `editor` / `viewer`）
- `SHA-256` 防篡改审计日志哈希链
- 服务端静态资源内存预缓存（预 GZip + `ETag` + `immutable`）、`<KeepAlive>` 无感切换、Excel 导出缓存与异步审计落盘
- 全模块 A4 打印支持（内置矢量平铺保密水印与操作人溯源）

## 快速启动

### 1. 启动后端

以 `legal-cases` 为例（`legal-ip` 操作相同，默认端口 `8002`）：

```bash
cd legal-cases/backend
pip install -r requirements.txt
cp deploy.env.example deploy.env
export DEFAULT_ADMIN_PASSWORD="YourStrongPassword!"
python server.py
```

### 2. 开发与构建前端

```bash
cd legal-cases/frontend
npm install
npm run dev      # 本地开发联调
npm run build    # 生成 dist/，部署至后端 web/ 目录即可
```

## 反向代理与单点登录集成

- 两个子系统使用独立的会话 Cookie（`sid` 与 `ipsid`），可挂载在同一域名下并行运行：
  - `/legal-cases/` → `http://127.0.0.1:8001/`
  - `/legal-ip/` → `http://127.0.0.1:8002/`
- 如需接入 SSO，可在各子系统 `backend/server.py` 的 `current_user` 与 `require_user` 函数中对接网关信任头或 OAuth2 回调。

## 许可证

本项目基于 [MIT License](./LICENSE) 开源。
