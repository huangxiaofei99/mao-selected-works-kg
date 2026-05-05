#!/usr/bin/env python3
"""
Build data.js for the Mao Zedong Selected Works Knowledge Graph website.
Preprocesses all data into a single JS file loaded as window.__KG_DATA__.
"""
import json, re, yaml
from pathlib import Path
from collections import defaultdict

BASE = Path("/Users/mcfly/WorkBuddy/毛泽东选集_md")
META = BASE / "00_meta"
OUT = Path("/Users/mcfly/WorkBuddy/毛泽东选集_md/site/data.js")

CHINESE_NUM = "零一二三四五六七八九十"

def chinese_to_arabic(s):
    result = ""
    for ch in s:
        if ch in CHINESE_NUM:
            idx = CHINESE_NUM.index(ch)
            result += str(idx) if idx > 0 else "0"
        else:
            result += ch
    return result

def parse_date(date_str):
    """Convert any date format to ISO-like string"""
    if not date_str or not date_str.strip():
        return ""
    d = date_str.strip()
    if re.match(r'^\d{4}-\d{2}-\d{2}$', d):
        return d
    if re.match(r'^\d{4}-\d{2}$', d):
        return d + "-00"
    if re.match(r'^\d{4}$', d):
        return d + "-00-00"

    m = re.match(r'^(.*?)年(.*?)月(.*?)日$', d)
    if m:
        y = chinese_to_arabic(m.group(1))
        mo = chinese_to_arabic(m.group(2)).zfill(2)
        day = chinese_to_arabic(m.group(3)).zfill(2)
        return f"{y}-{mo}-{day}"

    m = re.match(r'^(.*?)年(.*?)月$', d)
    if m:
        y = chinese_to_arabic(m.group(1))
        mo = chinese_to_arabic(m.group(2)).zfill(2)
        return f"{y}-{mo}-00"

    m = re.match(r'^[一二三四五六七八九零〇]+$', d)
    if m:
        return chinese_to_arabic(d) + "-00-00"

    return d

def parse_year_from_date(iso_str):
    """Extract year as int from ISO date string"""
    if not iso_str:
        return 0
    m = re.match(r'^(\d{4})', iso_str)
    return int(m.group(1)) if m else 0

# ── Load data ─────────────────────
with open(META / "data" / "graph.json") as f:
    graph = json.load(f)

with open(BASE / "index.json") as f:
    index = json.load(f)

with open(META / "data" / "entity_thesaurus.json") as f:
    entities = json.load(f)

timeline_text = (META / "timeline.md").read_text()
quotes_text = (META / "indexes" / "golden_quotes.md").read_text()

# ── Entity co-occurrence network from graph.json ──────────
# First pass: collect canonical entity nodes (from thesaurus-backed types)
entity_nodes_by_id = {}
article_ids = set()

for n in graph["nodes"]:
    ntype = n.get("type", "")
    nid = n["id"]
    if ntype in ("concept", "person", "event", "organization", "place"):
        entity_nodes_by_id[nid] = {
            "id": nid,
            "label": n.get("label", ""),
            "type": ntype,
            "aliases": n.get("aliases", []),
            "description": n.get("description", ""),
            "themes": n.get("themes", []),
        }
    elif ntype == "article":
        article_ids.add(nid)

# Second pass: add derived concept nodes from co-occurrence edges
# (these are concepts from article annotations not in the entity thesaurus)
for e in graph["edges"]:
    if e.get("type") == "co_occurrence":
        for end in ("source", "target"):
            eid = e[end]
            if eid not in entity_nodes_by_id and eid.startswith("concept/"):
                label = eid.split("/", 1)[1]
                entity_nodes_by_id[eid] = {
                    "id": eid,
                    "label": label,
                    "type": "concept",
                    "aliases": [],
                    "description": "",
                    "themes": [],
                }

entity_nodes = list(entity_nodes_by_id.values())
entity_node_ids = set(entity_nodes_by_id.keys())

# Entity edges (co-occurrence only)
entity_edges = []
for e in graph["edges"]:
    if e.get("type") == "co_occurrence":
        src = e["source"]
        tgt = e["target"]
        if src in entity_node_ids and tgt in entity_node_ids:
            entity_edges.append({
                "srcId": src,
                "tgtId": tgt,
                "weight": round(e.get("weight", 1.0), 1)
            })

# Mentions edges → entity → articles reverse index (article titles only, top 30)
entity_to_articles = defaultdict(list)
for e in graph["edges"]:
    if e.get("type") == "mentions":
        src = e["source"]
        tgt = e["target"]
        if tgt in entity_node_ids and src in article_ids:
            entity_to_articles[tgt].append(src)

# Convert to plain dict, limit to top 30 articles per entity
entity_to_articles = {
    k: list(dict.fromkeys(v))[:30]  # deduplicate, keep first 30
    for k, v in entity_to_articles.items()
}

# ── Degree centrality ──────────
degree = defaultdict(int)
for e in entity_edges:
    degree[e["srcId"]] += e["weight"]
    degree[e["tgtId"]] += e["weight"]
for n in entity_nodes:
    n["degree"] = round(degree[n["id"]], 1)

# ── Article index from index.json (minimal fields) ──────────
articles = []
for entry in index:
    iso_date = parse_date(entry.get("date", ""))
    articles.append({
        "title": entry.get("title", ""),
        "volume": entry.get("volume", 1),
        "date": iso_date,
        "year": parse_year_from_date(iso_date),
        "type": entry.get("type", "article"),
        "themes": entry.get("themes", []),
    })

# ── Parse golden_quotes.md ──────────
quotes = []
current_category = ""
for line in quotes_text.split("\n"):
    line = line.strip()
    if line.startswith("## "):
        current_category = line[3:].strip()
    elif line.startswith("> —") or line.startswith(">—"):
        # Source/citation line (check BEFORE generic > line)
        src = line[2:].strip().lstrip("—").strip()
        if quotes:
            quotes[-1]["source"] = src
    elif line.startswith("> "):
        text = line[2:].strip().strip('"').strip('"').strip("'").strip("'")
        # Skip intro/description lines (not actual quotes)
        if text and not text.startswith("—") and not text.startswith("从全部选集") and not text.startswith("标注"):
            quotes.append({"text": text, "source": "", "category": current_category})

# Clean and fix citations
for q in quotes:
    src = q.get("source", "")
    # Extract article title from [[...]] if present
    m = re.search(r'\[\[(.+?)\]\]', src)
    if m:
        q["source_article"] = m.group(1)
    else:
        clean = re.sub(r'^[—\-]\s*', '', src)
        q["source_article"] = clean.split("（")[0].split("(")[0].strip()
    # Extract year
    m = re.search(r'(\d{4})', src)
    if m:
        q["year"] = int(m.group(1))

# ── Parse timeline.md ──────────
periods_raw = re.split(r'\n## 第.+?阶段：', timeline_text)
# First split is header, rest are periods
periods = []
period_names = [
    "第一次国内革命战争时期",
    "土地革命时期",
    "抗日战争时期",
    "解放战争时期",
    "社会主义革命和建设时期",
    "全面建设社会主义时期",
    "文化大革命时期",
]
period_dates = [
    [1925, 1927], [1927, 1937], [1937, 1945], [1945, 1949],
    [1949, 1957], [1958, 1966], [1966, 1976]
]

# Parse periods from markdown using ## headers
sections = re.split(r'\n## ', timeline_text)
for i, section in enumerate(sections[2:]):  # skip frontmatter and title
    lines = section.strip().split("\n")
    name = lines[0].strip() if lines else ""
    # Clean name
    name = re.sub(r'第.+?阶段[：:]?\s*', '', name)
    name = name.split("（")[0].strip()

    background = ""
    core_issues = ""
    articles_in_period = []
    thought_feature = ""

    for line in lines[1:]:
        line = line.strip()
        if line.startswith("**历史背景**"):
            background = line.replace("**历史背景**：", "").strip()
        elif line.startswith("**核心议题**"):
            core_issues = line.replace("**核心议题**：", "").strip()
        elif line.startswith("**思想特征**") or line.startswith("**思想转折**"):
            thought_feature = line.replace("**思想特征**：", "").replace("**思想转折**：", "").strip()
        elif line.startswith("| ") and "日期" not in line and "---" not in line:
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) >= 4:
                article_date = parts[0]
                # Extract article title from wikilink
                m = re.search(r'\[\[(.+?)\]\]', parts[1])
                article_title = m.group(1) if m else parts[1]
                core_idea = parts[3] if len(parts) > 3 else ""
                articles_in_period.append({
                    "date": article_date,
                    "title": article_title,
                    "insight": core_idea
                })

    if i < len(period_dates):
        period = {
            "name": period_names[i] if i < len(period_names) else name,
            "startYear": period_dates[i][0],
            "endYear": period_dates[i][1],
            "background": background,
            "coreIssues": core_issues,
            "articles": articles_in_period,
            "thoughtFeature": thought_feature,
        }
        periods.append(period)

# ── Parse index MD tables (concepts, persons, events, orgs, places) ──────────
def parse_md_tables(md_text):
    """Parse all markdown tables from a markdown document.
    Returns: [{section, headers: [], rows: [[...]]}]
    """
    tables = []
    current_section = ""
    in_table = False
    table_headers = []
    table_rows = []

    for line in md_text.split("\n"):
        line_stripped = line.strip()

        # Section headers
        if line_stripped.startswith("## "):
            # Save previous table if any
            if in_table and table_rows:
                tables.append({
                    "section": current_section,
                    "headers": table_headers,
                    "rows": table_rows,
                })
            current_section = line_stripped[3:].strip()
            in_table = False
            table_headers = []
            table_rows = []
            continue

        # Table separator line (|---|---|)
        if line_stripped.startswith("|") and re.match(r'^\|[\s\-:|]+\|$', line_stripped):
            in_table = True
            continue

        # Table header or data row
        if line_stripped.startswith("|"):
            cells = [c.strip() for c in line_stripped.split("|")[1:-1]]
            if not in_table:
                table_headers = cells
                in_table = True
            else:
                if cells and any(c for c in cells):
                    table_rows.append(cells)

        # Empty line ends table
        elif in_table and not line_stripped:
            if table_rows:
                tables.append({
                    "section": current_section,
                    "headers": table_headers,
                    "rows": table_rows,
                })
            in_table = False
            table_headers = []
            table_rows = []

    # Don't forget last table
    if in_table and table_rows:
        tables.append({
            "section": current_section,
            "headers": table_headers,
            "rows": table_rows,
        })

    return tables

def clean_wikilink(text):
    """Extract text from [[...]] wikilinks"""
    return re.sub(r'\[\[(.+?)\]\]', r'\1', text)

# Load and parse each index file
index_files = {
    "concepts": META / "indexes" / "concepts.md",
    "persons": META / "indexes" / "persons.md",
    "events": META / "indexes" / "events.md",
    "organizations": META / "indexes" / "organizations.md",
    "places": META / "indexes" / "places.md",
}

index_tables = {}
for key, fp in index_files.items():
    if fp.exists():
        text = fp.read_text()
        tables = parse_md_tables(text)
        # Clean wikilinks from cells
        for t in tables:
            t["rows"] = [[clean_wikilink(c) for c in row] for row in t["rows"]]
        index_tables[key] = tables

# ── Parse insights.md ──────────
insights = []
insights_text = ""
insights_fp = META / "insights.md"
if insights_fp.exists():
    insights_text = insights_fp.read_text()

# Split into sections by ## headers
insight_sections = re.split(r'\n## ', insights_text)
for section in insight_sections[1:]:  # skip frontmatter
    lines = section.strip().split("\n")
    title = lines[0].strip() if lines else ""

    # Check for subtitle: first non-empty line after title starting with "> "
    subtitle = ""
    body_start = 1
    for i in range(1, len(lines)):
        stripped = lines[i].strip()
        if not stripped:
            body_start = i + 1
            continue
        if stripped.startswith("> "):
            subtitle = stripped[2:].strip()
            body_start = i + 1
            break
        break  # first non-empty line is not a subtitle, proceed

    body_lines = []
    in_code_block = False
    for line in lines[body_start:]:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if stripped:
            body_lines.append(stripped)
    # Only keep substantial sections
    if len(body_lines) >= 3:
        insights.append({
            "title": title,
            "subtitle": subtitle,
            "body": "\n".join(body_lines),
        })

# ── Theme statistics ──────────
theme_counts = defaultdict(int)
for a in articles:
    for t in a.get("themes", []):
        if t:
            theme_counts[t] += 1
theme_stats = sorted(theme_counts.items(), key=lambda x: x[1], reverse=True)

# ── Volume statistics ──────────
vol_counts = defaultdict(int)
for a in articles:
    vol_counts[a["volume"]] += 1

vol_names = {
    1: "第一卷 (1925-1937)",
    2: "第二卷 (1937-1941)",
    3: "第三卷 (1941-1945)",
    4: "第四卷 (1945-1949)",
    5: "第五卷 (1949-1957)",
    6: "第六卷 (1958-1966)",
    7: "第七卷 (1966-1976)",
}

vol_stats = []
for v in range(1, 8):
    vol_stats.append({
        "volume": v,
        "name": vol_names.get(v, f"第{v}卷"),
        "count": vol_counts.get(v, 0),
    })

# ── Top entities by degree ──────────
top_entities = sorted(entity_nodes, key=lambda n: n["degree"], reverse=True)[:20]

# ── Entity category counts ──────────
category_counts = defaultdict(int)
for n in entity_nodes:
    category_counts[n["type"]] += 1

# ── Build output ──────────
data = {
    "stats": {
        "totalArticles": len(articles),
        "totalEntities": len(entity_nodes),
        "totalEdges_cooccurrence": len(entity_edges),
        "totalEdges_mentions": sum(len(v) for v in entity_to_articles.values()),
        "totalVolumes": 7,
    },
    "entityNodes": entity_nodes,
    "entityEdges": entity_edges,
    "entityToArticles": entity_to_articles,
    "articles": articles,
    "volStats": vol_stats,
    "categoryCounts": [
        {"name": "概念", "value": category_counts.get("concept", 0)},
        {"name": "人物", "value": category_counts.get("person", 0)},
        {"name": "事件", "value": category_counts.get("event", 0)},
        {"name": "地点", "value": category_counts.get("place", 0)},
        {"name": "组织", "value": category_counts.get("organization", 0)},
    ],
    "themeStats": [{"name": k, "value": v} for k, v in theme_stats[:20]],
    "topEntities": [{"label": n["label"], "type": n["type"], "degree": n["degree"]} for n in top_entities],
    "goldenQuotes": quotes,
    "periods": periods,
    "indexTables": index_tables,
    "insights": insights,
}

# Write data.js
js_content = "window.__KG_DATA__ = " + json.dumps(data, ensure_ascii=False, indent=2) + ";"

with open(OUT, "w", encoding="utf-8") as f:
    f.write(js_content)

# Print stats
import os
size_kb = os.path.getsize(OUT) / 1024
print(f"Generated data.js: {size_kb:.0f} KB")
print(f"  Entities: {len(entity_nodes)}")
print(f"  Co-occurrence edges: {len(entity_edges)}")
print(f"  Articles: {len(articles)}")
print(f"  Golden quotes: {len(quotes)}")
print(f"  Periods: {len(periods)}")
print(f"  Themes: {len(theme_stats)}")
