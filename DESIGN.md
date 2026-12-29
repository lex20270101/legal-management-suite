# 法务双系统（8001 / 8002）UI 设计契约 · Apple 浅色极简工作台规范（V36 定稿）

> 本文件为「诉讼案件管理系统（8001）」与「知识产权管理系统（8002）」的唯一视觉与交互契约。所有后续界面改动必须严格遵守本规范，严禁退回暗黑侧栏、紫蓝渐变或工程后台模板样式。

## 1. Visual Theme & Atmosphere
- **整体气质**：Apple macOS 浅色桌面工作台，安静、通透、高可读、适合长时间阅卷与办案。
- **量化刻度**：`Density = 6/10`（信息紧凑但不压迫） · `Variance = 3/10`（稳定统一的桌面秩序） · `Motion = 4/10`（仅保留弹簧按压、抽屉滑出与柔和过渡，零炫技装饰动效）。
- **外观锁定**：仅保留**纯浅色模式**，禁止深空/深色模式切换。

## 2. Color Palette & Roles（60-30-10 中性主导）
- **画布与表面（90%）**：
  - 画布背景：`#F6F7F8`
  - 浮岛卡片与阅读区：`#FFFFFF`（`1px solid rgba(228, 228, 231, 0.85)`，柔和投影 `0 1px 2px rgba(0, 0, 0, 0.03)`）
  - 次级输入/表头底色：`#F9FAFB` / `#F5F5F7`
- **文本阶梯**：
  - 主正文/标题：`#18181B`（对比度 `≥ 14:1`）
  - 次级正文：`#424245`（对比度 `≥ 8.5:1`）
  - 辅助说明底线：`#6E6E73`（对比度 `≥ 4.6:1`，可读文字与标签严禁使用更浅的 `#8E8E93` / `#9CA3AF` / `zinc-400`）
- **双系统专属主强调色（10%，占屏 < 5%）**：
  - **8001 诉讼案件系统**：司法蓝 `--accent-primary: #2563EB`（Hover `#1D4ED8`，聚焦环 `rgba(37, 99, 235, 0.16)`）
  - **8002 知识产权系统**：知产靛蓝 `--accent-primary: #4F46E5`（Hover `#4338CA`，聚焦环 `rgba(79, 70, 229, 0.16)`）
  - 主强调色仅用于主操作按钮、选中态、可点击链接与聚焦环；禁止在单系统内混用 `#007AFF` 与系统主色。
- **低饱和语义状态色**：
  - 成功 `#1B7A34` / `#10B981` · 预警 `#A85B00` / `#F59E0B` · 风险 `#B42318` / `#EF4444`。

## 3. Typography Rules
- **主字体栈**：`'Inter', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Segoe UI', sans-serif` + `font-variant-numeric: tabular-nums`
- **整数字号阶梯（6 档，禁止 `.5px` 半像素字号）**：`11px / 12px / 13px / 14px / 20px / 26px`（局部强调统计值可用 `18px / 22px / 24px` 整数）。
- **字重阶梯**：正文 `400`、导航/标签/次标题 `500`、核心标题与大数字 `600`（禁止 `700` 及以上过重粗体导致的 Windows 发黑发坨）。
- **禁用字体**：严禁退回宋体/等线作界面正文，严禁使用任意不可控外网 Web 字体 CDN。

## 4. Hero & Composition Architecture
- 左侧固定侧栏（`224px` 展开 / `72px` 折叠，折叠态居中对齐并带 `:title` 悬停提示），右侧无硬框主工作区（`max-w-[1440px]`）。
- **极简吸顶顶栏（`48px / h-12`）**：左侧放置 `Ctrl K` Spotlight 快捷搜索（`h-8`），右侧放置在线状态指示；**严禁在顶栏重复显示当前模块标题**，模块 `<h1>`、实时统计数量与主操作工具栏收敛在页面内容第一行。
- 核心列表支持「列表 + 侧滑抽屉」与「左右双屏分栏（可拖动分隔条调宽）」。

## 5. Component Stylings
- **控件高度严格两档**：工具栏按钮、筛选下拉与筛选搜索框统一 `32px (h-8)`；弹窗/页面内表单输入框与提交按钮统一 `36px (h-9)`；登录主按钮 `44px (h-11)`。严禁出现 `h-8.5` 等半格尺寸。
- **圆角收敛 4 档**：小标签/代码角标 `6px (rounded-md/lg)` · 表单输入/下拉 `10px (rounded-[10px])` · 卡片/品牌图标 `16px (rounded-2xl)` · 弹窗/抽屉 `20px (rounded-[20px])` · 按钮/分段器 `9999px (rounded-full)`。
- **卡片内边距 2 档**：筛选栏与紧凑信息卡 `16px (p-4)` · 主内容卡与 KPI 卡 `20px (p-5)`。
- **全局聚焦环**：`tokens.css` 在 `@layer base` 中为所有非透明 `input / select / textarea` 统一注入 `border-color: var(--accent-primary)` 与 `box-shadow: 0 0 0 3px var(--accent-primary-ring)`，杜绝浏览器原生黑框。
- **图标体系**：全站 Lucide 图标统一 `:stroke-width="1.75"`，**严禁出现任何彩色 Emoji**。

## 6. Layout & Responsive Principles
- `8px` 基准间距网格，页面纵向主节奏 `space-y-5`；独立控件间距 `≥ 8px` 防粘连。
- 筛选栏保持紧凑双行，禁止折行悬空留白；严禁出现数量为 `0` 的冗余筛选胶囊。

## 7. Motion & Interaction Philosophy
- 遵守「一组件一动词」与克制物理反馈：阻尼弹簧 `--spring-ease: cubic-bezier(0.22, 1, 0.36, 1)`，按钮按压回弹 `.press-detent:active { transform: scale(0.97) }`，全局支持 `Ctrl+K` Spotlight 极速直达与 `Esc` 退出。

## 8. Anti-Patterns (Strictly Banned)
- **严禁**深色/深空模式与暗黑重渐变侧栏；
- **严禁**紫蓝渐变按钮与深色渐变 Hero 横幅；
- **严禁**KPI 卡片顶部或左侧粗彩条边框；
- **严禁**任何彩色 Emoji；
- **严禁**PPT 式宣传副标题、上下双标题重复占位、`.5px` 野生字号与写死数量词/互联网口水词。

## 9. Ready-to-Use Tokens
```css
:root {
  --bg-canvas: #F6F7F8;
  --bg-surface: #FFFFFF;
  --bg-subtle: #F9FAFB;
  --ink-primary: #18181B;
  --ink-secondary: #6E6E73;
  --ink-muted: #6E6E73;
  --border-hairline: #E5E7EB;
  /* 8001: #2563EB / #1D4ED8 | 8002: #4F46E5 / #4338CA */
  --accent-primary: #2563EB;
  --accent-primary-hover: #1D4ED8;
  --accent-primary-ring: rgba(37, 99, 235, 0.16);
}
```
