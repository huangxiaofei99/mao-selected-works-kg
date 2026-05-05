# 毛泽东选集 · 知识图谱 网站

交互式知识图谱展示网站，覆盖毛泽东选集1-7卷全部408篇文献。

## 文件结构

```
site/
  index.html      # 主站点（自包含 HTML+CSS+JS）
  data.js          # 预处理知识图谱数据
  build_data.py    # 数据预处理脚本（从源文件生成 data.js）
  README.md
```

## 部署

### GitHub Pages

1. 将 `site/` 目录内容推送至 GitHub 仓库的 `main` 分支
2. 在仓库 Settings → Pages 中设置 Source 为 `main` 分支，目录选择 `/ (root)` 或 `/docs`
3. 如果使用 `/docs`，将 `site/` 中的文件移至 `docs/` 目录

### Pages.dev (Cloudflare)

1. 将仓库连接至 Cloudflare Pages
2. 构建命令留空（纯静态文件）
3. 输出目录设置为 `site/`（或文件所在目录）

### 本地预览

```bash
cd site/
python3 -m http.server 8000
# 访问 http://localhost:8000
```

## 数据更新

当知识图谱源数据变化时，重新运行预处理脚本：

```bash
cd site/
python3 build_data.py
```

## 技术栈

- **ECharts 5** — 交互式可视化（力导向图、时间线、统计图表）
- **Vanilla JS** — 零框架依赖
- **Noto Serif/Sans SC** — 中文排版字体
- 数据来源：`00_meta/data/graph.json` + `index.json` + entity thesaurus

## 功能

- 数据概览仪表板（卷分布、实体类型、主题统计）
- 交互式时间线（408篇文章按时间排列）
- 知识图谱浏览器（268个实体 + 544条共现边）
- 金句选粹（41条，9个主题分类）
- 实体索引（按类型浏览和搜索）
