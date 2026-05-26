from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter, Header, HTTPException, Request
from openai import OpenAI
from pydantic import BaseModel, Field

from app.qa.tools import get_user_info, search_knowledge_base

router = APIRouter(prefix="/api/v1/qa", tags=["qa"])


class QASource(BaseModel):
    file: str
    snippet: str


class QAAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    user_id: Optional[int] = None


class QAAskResponse(BaseModel):
    answer: str
    sources: List[QASource]
    used_tool: str


def _detect_lang(text: str) -> str:
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    en = len(re.findall(r"[A-Za-z]", text))
    return "zh" if zh >= en else "en"


def _extract_urls(text: str) -> List[str]:
    return re.findall(r"https?://[^\s\]\)\">]+", text)


async def _fetch_link_summary(url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(url)
        if r.status_code >= 400:
            return f"URL {url} 返回状态码 {r.status_code}"
        html = r.text[:600_000]
        soup = BeautifulSoup(html, "html.parser")
        for t in soup(["script", "style", "noscript"]):
            t.extract()
        text = " ".join(soup.get_text(separator=" ").split())
        if not text:
            return f"URL {url} 未提取到正文。"
        return f"来自 {url} 的内容摘要: {text[:700]}"
    except Exception as exc:
        return f"URL {url} 抓取失败: {exc}"


def _need_user_tool(question: str) -> bool:
    q = question.lower()
    keys = [
        "我的余额",
        "余额",
        "我的任务",
        "任务状态",
        "task status",
        "my balance",
        "my tasks",
        "current tasks",
    ]
    return any(k in q for k in keys)


def _resolve_user_id(request: Request, req_user_id: Optional[int], authorization: Optional[str]) -> Optional[int]:
    if req_user_id is not None:
        return req_user_id
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    auth = getattr(request.app.state, "auth", None)
    if not auth:
        return None
    try:
        user = auth.verify_token(token)
        return int(user.id)
    except Exception:
        return None


def _build_prompt(
    question: str,
    lang: str,
    kb_hits: List[Dict[str, str]],
    link_summaries: List[Tuple[str, str]],
    user_info: Optional[Dict[str, Any]],
) -> str:
    docs_text = "\n\n".join([f"[DOC:{h['file']}] {h['snippet']}" for h in kb_hits]) or "(none)"
    links_text = "\n\n".join([f"[LINK:{u}] {s}" for u, s in link_summaries]) or "(none)"
    user_text = str(user_info) if user_info else "(none)"

    language_rule = "中文" if lang == "zh" else "English"
    fallback_note = (
        "以下内容基于通用知识补充，未在文档中详细说明。"
        if lang == "zh"
        else "The following is supplemented from general knowledge and is not described in detail in the documents."
    )

    return f"""
你是企业平台智能助手。请严格遵守：
1) 信息优先级：文档 > 链接 > 通用知识。
2) 若必须使用通用知识，必须在回答中包含：{fallback_note}
3) 文档中的图片不能原样返回，仅用文字描述关键点；若为流程图，提炼步骤。
4) 语言必须使用：{language_rule}
5) 回答要专业、简洁、完整。

用户问题：
{question}

文档检索结果：
{docs_text}

链接补充内容：
{links_text}

用户业务信息（如有）：
{user_text}
""".strip()


def _call_llm(messages: List[Dict[str, str]]) -> str:
    base_url = os.getenv("LLM_BASE_URL", "https://www.oyy-ai.com").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    api_key = (os.getenv("OPENAI_API_KEY") or "").strip() or (os.getenv("ANTHROPIC_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY/ANTHROPIC_API_KEY 未配置")

    # Even when provider is anthropic, use OpenAI-compatible API.
    client = OpenAI(api_key=api_key, base_url=base_url)
    resp = client.chat.completions.create(
        model=model,
        temperature=0.2,
        messages=messages,
    )
    text = (resp.choices[0].message.content or "").strip()
    return text


@router.post("/ask", response_model=QAAskResponse)
async def qa_ask(
    payload: QAAskRequest,
    request: Request,
    authorization: Optional[str] = Header(default=None),
):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="question 不能为空")

    lang = _detect_lang(question)
    urls = _extract_urls(question)

    kb_hits = search_knowledge_base(question)
    link_summaries: List[Tuple[str, str]] = []
    for u in urls[:3]:
        link_summaries.append((u, await _fetch_link_summary(u)))

    used_tool = "none"
    user_info: Optional[Dict[str, Any]] = None
    if _need_user_tool(question):
        user_id = _resolve_user_id(request, payload.user_id, authorization)
        if user_id is None:
            msg = "该问题需要用户身份，请传入 user_id 或携带登录态。" if lang == "zh" else "This question needs user identity. Provide user_id or authorization."
            return QAAskResponse(answer=msg, sources=[QASource(file=h["file"], snippet=h["snippet"]) for h in kb_hits], used_tool="none")
        db = request.app.state.db
        store = request.app.state.store
        user_info = get_user_info(user_id=user_id, db=db, store=store)
        used_tool = "get_user_info"

    if used_tool == "none" and kb_hits:
        used_tool = "search_knowledge_base"

    prompt = _build_prompt(question=question, lang=lang, kb_hits=kb_hits, link_summaries=link_summaries, user_info=user_info)

    try:
        answer = _call_llm(
            [
                {"role": "system", "content": "You are a reliable enterprise assistant."},
                {"role": "user", "content": prompt},
            ]
        )
    except Exception as exc:
        # graceful fallback
        if lang == "zh":
            answer = f"智能回答暂时不可用，已返回检索信息。错误：{exc}"
        else:
            answer = f"LLM is temporarily unavailable. Returning retrieval context. Error: {exc}"

    sources: List[QASource] = [QASource(file=h["file"], snippet=h["snippet"]) for h in kb_hits[:3]]
    for u, s in link_summaries[:2]:
        sources.append(QASource(file=u, snippet=s[:260]))

    return QAAskResponse(answer=answer, sources=sources, used_tool=used_tool)
