# Customized Paper Daily

🧭 面向科研迭代的项目化论文发现工作台。
[English README](./README.md)

## ✨ 项目简介

这个应用可以帮助你：

- 定义一个科研项目及其主题边界
- 持续刷新与项目相关的论文
- 在推荐工作区中审阅新论文
- 在 `Paper Library` 中管理已经处理过的论文
- 查看论文的日期、作者、venue、CCF 等元数据
- 通过右侧项目助手围绕当前项目和当前论文集进行对话

整体技术栈保持轻量：

- 后端：FastAPI
- 数据库：SQLite
- 检索源：arXiv、OpenAlex
- 助手模型层：兼容 OpenAI API 的模型服务

## 🧩 核心能力

- 面向项目的论文检索与重排序
- `Recommendations / Paper Library` 双视图工作流
- 论文日期、venue、CCF 等信息补全
- 支持 Markdown / LaTeX 的项目助手侧边栏

## 🚀 快速开始

### 1. 创建并激活虚拟环境

```bash
cd /Users/lixudong/github/customized-paper-daily
python3 -m venv .venv
source .venv/bin/activate
```

### 2. 安装依赖

```bash
pip install .[dev]
```

### 3. 配置环境变量

```bash
cp .env.example .env
```

智谱配置示例：

```env
LLM_PROVIDER=zhipu
LLM_API_KEY=your_zhipu_key
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_MODEL=glm-5.1
DATABASE_URL=sqlite:///./data/app.db
```

### 4. 启动应用

```bash
uvicorn app.main:app --reload
```

然后打开：

- 应用页面：`http://127.0.0.1:8000/`
- API 文档：`http://127.0.0.1:8000/docs`

## 🔄 主要使用流程

### 1. 创建项目

填写：

- 项目名称
- 主目标
- 备注（可选）

### 2. 添加 topics

使用以下三类 topic：

- `main`：主线方向
- `side`：周边值得关注的方向
- `negative`：不希望推荐到的方向

### 3. 刷新推荐

系统会：

- 生成或扩展查询
- 请求外部论文源
- 去重
- 将候选论文重排序为当前项目的推荐结果

### 4. 审阅论文

在 `Recommendations` 中你可以：

- 给论文加星
- 标记为已读
- 标记为拒绝

处理过的论文会出现在 `Paper Library` 中。

### 5. 使用项目助手

你可以直接问：

- “这些论文应该先读哪几篇？”
- “当前推荐集还缺什么？”
- “这个项目应该补哪些 side topic？”

也可以使用 slash 命令：

- `/profile`
- `/refresh 5`
- `/list`
- `/add-topic side "synthetic data"`
- `/help`

## 🗂️ 项目结构

```text
app/
  agents/          助手运行时
  api/             FastAPI 路由
  db/              数据模型与 SQLite 初始化
  services/        检索、重排序、元数据、回填逻辑
  web/             单页前端
tests/             回归测试与 smoke 测试
```

## 📄 License / Usage

当前仓库还没有单独的 License 文件。如果要更公开地分发，建议先补充许可证。
