# 法务双系统（8001 / 8002）UI 设计契约 · Apple 浅色液态玻璃规范

> 本文件为「诉讼案件管理系统（8001）」与「知识产权管理系统（8002）」的唯一视觉与交互契约。所有后续界面改动必须严格遵守本规范，严禁退回暗黑侧栏、紫蓝渐变或工程后台模板样式。

## 1. Visual Theme & Atmosphere
- **整体气质**：Apple macOS 浅色液态玻璃（Light Liquid Glass）桌面工作台，安静、通透、高可读、适合长时间阅卷与办案。
- **量化刻度**：`Density = 6/10`（信息紧凑但不压迫） · `Variance = 3/10`（稳定统一的桌面秩序） · `Motion = 4/10`（仅保留弹簧按压、滑块位移与柔和过渡，零炫技装饰动效）。
- **外观锁定**：仅保留**纯浅色模式**，禁止深空/深色模式切换。

## 2. Color Palette & Roles（60-30-10 中性主导）
- **画布背景（60%）**：`#EFEFF4` 配极克制环境微光（`rgba(0,122,255,0.05)` / `rgba(48,176,199,0.04)`）。
- **表面层级（30%）**：
  - 悬浮液态玻璃侧栏：`rgba(255, 255, 255, 0.76)` + `backdrop-filter: blur(28px) saturate(185%)`
  - 浮岛卡片与阅读区：`#FFFFFF`（次级表面 `#F5F5F7`），采用柔和环境投影替代生硬边框。
- **文本阶梯**：
  - 主正文/标题：`#1D1D1F`（对比度 `≥ 12:1`）
  - 次级正文：`#424245`（对比度 `≥ 8.5:1`）
  - 辅助说明：`#6E6E73`（对比度 `≥ 4.6:1`）
- **可点击主强调色（10%，占屏 < 5%）**：
  - Apple 系统蓝：`#007AFF`（Hover `#0062CC`），仅用于主操作按钮、链接与聚焦环；静态标题与非交互图标严禁共用蓝色。
- **低饱和语义状态色**：
  - 成功 `#1B7A34` / `rgba(52,199,89,0.14)` · 预警 `#A85B00` / `rgba(255,149,0,0.14)` · 风险 `#C92A22` / `rgba(255,59,48,0.13)` · 进行 `#005BBF` / `rgba(0,122,255,0.12)`。

## 3. Typography Rules
- **主字体栈**：`"Segoe UI Variable", "Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei UI", sans-serif`
- **大数字与标题字体**：`"Segoe UI Variable Display", "Segoe UI Variable", "Noto Sans SC", "PingFang SC", sans-serif` + `font-variant-numeric: tabular-nums`
- **字重阶梯**：正文 `400`、导航/标签/次标题 `500`、核心标题与大数字 `600`（禁止 `700` 及以上过重粗体导致的 Windows 发黑发坨）。
- **禁用字体**：严禁退回宋体/等线作界面正文，严禁使用任意不可控外网 Web 字体 CDN。

## 4. Hero & Composition Architecture
- 左侧悬浮液态玻璃侧栏（`236px` 展开 / `68px` 折叠，`20px` 圆角），右侧无硬框主工作区。
- 顶部极简顶栏仅放置当前模块标题、快捷搜索/Spotlight 入口与改密；主新建操作收敛至业务页工具栏右侧。
- 核心列表支持「列表 + 侧滑抽屉」与「左右双屏分栏（可拖动分隔条调宽）」。

## 5. Component Stylings
- **控件高度严格三档**：紧凑工具栏 `32px` / 标准表单 `40px` / 登录主操作 `48px`。
- **全胶囊与柔和圆角**：按钮与分段控制器采用 `9999px` 胶囊或 `10px` 柔和圆角；卡片 `18px`；抽屉与弹窗 `20px`。
- **五态齐备**：所有按钮与输入框明确覆盖 `Default / Hover / Pressed(scale 0.965) / Focused(3px #007AFF 柔和环) / Disabled(opacity 0.45)`。
- **图标体系**：全站统一 `1.75px` 圆润线性 SVG 与 Apple Squircle 彩色徽章，**严禁出现任何彩色 Emoji**。

## 6. Layout & Responsive Principles
- `8px` 基准间距网格；独立玻璃控件间距 `≥ 8px` 防粘连。
- 筛选栏保持紧凑双行，禁止折行悬空留白；严禁出现数量为 `0` 的冗余筛选胶囊。

## 7. Motion & Interaction Philosophy
- 遵守「一组件一动词」与克制物理反馈：分段控制器滑块位移 `240ms cubic-bezier(0.28, 1.18, 0.42, 1)`，按钮按压回弹 `180ms cubic-bezier(0.34, 1.56, 0.64, 1)`，全局支持 `Ctrl+K` Spotlight 极速直达、`↑/↓` 键盘阅卷与 `Esc` 退出。

## 8. Anti-Patterns (Strictly Banned)
- **严禁**深色/深空模式与暗黑重渐变侧栏；
- **严禁**紫蓝渐变按钮与深色渐变 Hero 横幅；
- **严禁**KPI 卡片顶部或左侧粗彩条边框；
- **严禁**任何彩色 Emoji；
- **严禁**PPT 式宣传副标题、无意义大块留白及写死数量词/互联网口水词。

## 9. Ready-to-Use Tokens
```css
:root {
  --v20-canvas: #EFEFF4;
  --v20-glass: rgba(255, 255, 255, 0.76);
  --v20-card: #FFFFFF;
  --v20-ink-1: #1D1D1F;
  --v20-ink-2: #424245;
  --v20-ink-3: #6E6E73;
  --v20-blue: #007AFF;
  --v20-blue-hover: #0062CC;
  --v20-font: "Segoe UI Variable", "Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei UI", sans-serif;
}
```
