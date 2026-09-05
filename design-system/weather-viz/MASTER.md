# Design System MASTER — 全国天气数据可视化

> 状态：DRAFT（待用户在 design-preview.html 视觉确认后定稿）
> 生成：ui-ux-pro-max skill（`--design-system` + `--domain color/style`）
> 产品：数据可视化展示站（Django 模板页 + ECharts 5），登录后可浏览
> 约束来源：用户原话「简洁，背景以米色为主，页面适当留白，元素不能太拥挤，整体走线边框要柔和」+ 答辩离线环境（禁外部 CDN/网络字体）

## 1. 风格（Style）

- **骨架**：Minimalism & Swiss Style —— 网格布局、充足留白、无装饰、克制的单一强调（库匹配）
- **用户 override**：将 Swiss 的硬朗（直角、无圆角）软化 —— 柔和圆角、浅暖边框、低饱和色板，避免高对比冷色

## 2. 色板（Color Tokens）

> v2 修订（用户反馈「背景与元素对比强一些」）：背景从近白 `#FFFBEB` 加深为明显燕麦米 `#F2E7D0`，卡片保持纯白，拉开卡片与底色的层次；强调色压深保证米底可读。

| Token | Hex | 用途 |
|---|---|---|
| `--bg` | `#F2E7D0` | 页面主背景（燕麦米，明显区别于白卡） |
| `--bg-soft` | `#EAE0C8` | 区块次级背景（导航条、页脚）略深于主背景 |
| `--card` | `#FFFFFF` | 卡片背景（纯白，与米底形成清晰对比） |
| `--ink` | `#3E3A34` | 主文字（深暖褐；on `#F2E7D0` 对比 ≈ 11:1 ✓） |
| `--ink-soft` | `#6F675C` | 次级文字 / 图例说明（on 米白 ≥ 4.5:1 ✓） |
| `--primary` | `#6B6257` | 主色（按钮、激活态、链接，深石褐） |
| `--accent` | `#B45309` | 强调（温度高值、AQI 警示、关键数据）——压深后米底对比 ≥ 4:1，克制使用 |
| `--border-soft` | `#E0D2B4` | 卡片/分区描边（暖色，比 v1 深一档，帮助卡片在米底上成形） |
| `--danger` | `#A16207` 黄褐系 | 严重污染等警示（不用纯红，保持暖调） |

卡片阴影统一 `0 2px 6px rgba(96,78,48,.07)`（暖色微投影，增强浮起感，配合加深底色）。

图表色板（ECharts 柔和低饱和，暖色系为主，勿用高饱和蓝绿紫乱跳）：
`#D97706`(amber) `#A8A29E`(stone) `#B45309`(brown) `#78716C`(warm gray) `#CA8A04`(yellow) `#9CA3AF` 降饱和补充。温度高低用渐变 `#D97706→#78716C→#A8A29E`（暖→灰）。AQI 分级保持国标色但降饱和一档。

## 3. 字体（Typography）

**中文系统栈（答辩离线，禁 CDN 字体下载）**：
```css
--font-sans: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, -apple-system, sans-serif;
```
- 正文 15-16px，行高 1.6-1.7（留白呼吸感来源之一）
- 数字/温度用 `font-variant-numeric: tabular-nums`（对齐）
- 标题 20-28px，字重 500-600，不超粗

**Logo / 站名字体（用户指定可用花体）**：
```css
--font-script: "Brush Script MT", "Segoe Script", "Snell Roundhand", "Lucida Handwriting", cursive;  /* 英文花体 */
--font-kai: "KaiTi", "STKaiti", "华文楷体", serif;  /* 中文装饰体 */
```
- 站点字标示范：英文副标（如 *Atlas Weather*）用花体 `--font-script`（琥珀色、略大、字距松），中文主标用楷体 `--font-kai`（字距 4px、次级色）——即「花体英文 + 楷体中文明」两层叠放，见 design-preview.html 导航区
- 花体仅用于字标/装饰大标题，正文与数据一律走 `--font-sans`（保证可读性）

## 4. 间距与圆角（Spacing & Radius）

- `--radius-card: 14px`（大卡片柔和圆角）`--radius-sm: 8px`（按钮/输入）
- 页面主容器 `max-width: 1200px`，section 纵向 padding 48-64px
- 卡片内 padding 24-32px，卡片网格 gap 24-32px（density 3 = spacious，防拥挤）
- 导航与内容间距 ≥ 24px

## 5. 边框与阴影

- 卡片统一 `1px solid var(--border-soft)` + `border-radius: var(--radius-card)`
- 阴影极浅暖：`0 1px 4px rgba(68,64,60,0.05)`（如无必要可不加）
- 点击元素 hover 过渡 150-250ms；全部可点元素 cursor:pointer

## 6. 布局准则

- 内容不贴边：容器留白大；单行元素过多时换卡片分组
- 每个卡片一件事（地图卡 / 折线卡 / 排行卡…），标题简短
- 表格行高舒适、筛选控件与分页留白充足

## 7. 反模式（Avoid）

- 无高饱和蓝/紫大面积使用；不用 emoji 当图标（用 SVG 内联，如 Lucide/Heroicons 风格描线图标）
- 不把卡片堆成信息墙；正文不用 <12px
- 不引入外部 CDN（echarts.min.js、字体均本地化，答辩无网）
- 图例/颜色不能是唯一信息载体（加文字标注）

## 8. 验证方式

- `design-preview.html` 浏览器打开人工视觉确认
- 对比度抽查（ink/bg、ink-soft/bg 已在上面标注比值）
- 页面实现后按 visual-acceptance skill 做截图复验
