# Text Turn-Based JRPG (Full-Stack Demo)

本项目是你旧项目（文档设定）的一版 **可直接跑起来** 的“现代化重制”骨架：
- Python 后端（Flask）跑在 `http://127.0.0.1:8888`
- 前端单页（HTML/CSS/JS），可直接在浏览器玩
- 集成 OpenAI API：用于 **NPC 动态对话** + **敌方战斗 AI** + （可选）**玩家自动选技能**
- 核心规则（剧情节点/战斗计算）仍由代码掌控，LLM 只做“智能/文案”，避免跑偏

## 1) 运行方式

### 依赖
- Python 3.10+

### 安装
```bash
cd rpg_fullstack
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
```

### 配置 OpenAI Key
复制 `.env.example` 为 `.env`，填入：
- `OPENAI_API_KEY=...`

可选参数：
- `OPENAI_MODEL=gpt-4.1-mini`
- `LLM_NPC=1` 开启 NPC 动态对话（默认 1）
- `LLM_BATTLE_AI=1` 开启敌方 LLM 战斗决策（默认 0，建议先不开）
- `LLM_PLAYER_AUTOPILOT=0/1` 开启玩家“自动选技能”按钮（默认 0）

### 启动
```bash
python app.py
```

浏览器打开：`http://127.0.0.1:8888`

## 2) 目录结构
- `app.py`：Flask 服务 + API 路由
- `engine/`：游戏引擎（状态、剧情、战斗、LLM）
- `engine/data/`：数据驱动（剧情节点、技能、敌人、物品）
- `web/`：前端页面与脚本

## 3) 你后续最该扩展的点
1. 把你 docx 里的剧情按章节拆成更多 `story_nodes.json` 节点
2. 把装备库/技能树补齐到 `items.json` / `skills.json`
3. 把地图系统接上（你文档里有地图编码，可先做“节点地图”）
4. 引入存档：把 session state 落盘到 `saves/`

以上。
