"""恐龍偵探！AI 即時出題 API（Hugging Face Space）。"""
import json
import os
import random
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import live_quiz

RAW_BASE = os.environ.get(
    "DATA_BASE_URL", "https://raw.githubusercontent.com/sara77-tw/dino-detective/main/web_data")
ALLOWED_ORIGINS = os.environ.get(
    "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000,https://sara77-tw.github.io").split(",")
PER_PLAYER = int(os.environ.get("PER_PLAYER", "5"))        # 每位玩家每天的即時題數
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "150"))    # 全站每天的即時題數
REFRESH_SECONDS = 3600
TW = timezone(timedelta(hours=8))

app = FastAPI(title="恐龍偵探！即時出題 API")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

_lock = threading.Lock()
_data = {"docs": [], "bank": [], "loaded_at": 0.0, "error": None}
_usage = {"day": None, "total": 0, "players": {}}


LOG_WEBHOOK_URL = os.environ.get("LOG_WEBHOOK_URL", "")   # Google Apps Script 網頁應用程式網址（在 Render 環境變數設定）
LOG_SECRET = os.environ.get("LOG_SECRET", "")


def _log_question(q):
    """把通過審題的 AI 題目送到試算表。在背景執行緒跑，不影響回應速度；失敗就略過。"""
    if not LOG_WEBHOOK_URL:
        return
    try:
        g = q.get("generation_log", {})
        body = json.dumps({
            "secret": LOG_SECRET,
            "time": datetime.now(TW).strftime("%Y-%m-%d %H:%M:%S"),
            "statement": q.get("statement"), "answer": "真的" if q.get("answer") else "假的",
            "explanation": q.get("explanation"), "quote": q.get("quote"),
            "source_doc_id": g.get("source_doc_id"), "source_title": g.get("source_title"),
            "sources": "；".join(f"{x.get('title', '')} {x.get('url', '')}".strip() for x in q.get("sources", [])),
            "attempts": len(g.get("attempts", [])), "total_ms": g.get("total_ms"),
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(LOG_WEBHOOK_URL, data=body, headers={"Content-Type": "text/plain;charset=utf-8"})
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass


def _fetch(name):
    with urllib.request.urlopen(f"{RAW_BASE}/{name}", timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def load_data(force=False):
    if not force and time.time() - _data["loaded_at"] < REFRESH_SECONDS and _data["docs"]:
        return
    try:
        docs, bank = _fetch("live_docs.json"), _fetch("question_bank.json")
        if isinstance(bank, dict):
            bank = bank.get("questions", [])
        _data.update(docs=docs, bank=bank, loaded_at=time.time(), error=None)
    except Exception as e:
        _data["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        _data["loaded_at"] = time.time() - REFRESH_SECONDS + 60   # 一分鐘後再試


def _today():
    return datetime.now(TW).strftime("%Y-%m-%d")


def _reset_if_new_day():
    if _usage["day"] != _today():
        _usage.update(day=_today(), total=0, players={})


class QuestionRequest(BaseModel):
    player_id: str = Field(min_length=8, max_length=64)
    seen_bank_ids: list[str] = Field(default_factory=list, max_length=200)


@app.on_event("startup")
def startup():
    load_data(force=True)


@app.get("/")
def health():
    """喚醒排程與狀態檢查用。"""
    with _lock:
        _reset_if_new_day()
        return {"ok": not _data["error"] and bool(_data["docs"]) and bool(_data["bank"]),
                "docs": len(_data["docs"]), "bank": len(_data["bank"]),
                "data_error": _data["error"], "today_total": _usage["total"],
                "daily_limit": DAILY_LIMIT, "per_player": PER_PLAYER,
                "reasoning_effort": live_quiz.REASONING_EFFORT}


@app.get("/quota/{player_id}")
def quota(player_id: str):
    with _lock:
        _reset_if_new_day()
        used = _usage["players"].get(player_id, 0)
        return {"player_left": max(PER_PLAYER - used, 0),
                "site_left": max(DAILY_LIMIT - _usage["total"], 0)}


@app.post("/question")
def question(req: QuestionRequest):
    load_data()
    if not _data["docs"] or not _data["bank"]:
        raise HTTPException(503, "資料尚未載入，請稍後再試")
    with _lock:
        _reset_if_new_day()
        used = _usage["players"].get(req.player_id, 0)
        if used >= PER_PLAYER:
            raise HTTPException(429, detail={"reason": "player", "message": f"今天的 {PER_PLAYER} 題即時挑戰已用完，明天再來！"})
        if _usage["total"] >= DAILY_LIMIT:
            raise HTTPException(429, detail={"reason": "site", "message": "今天全站的即時出題額度已用完，明天再來！"})
        _usage["players"][req.player_id] = used + 1
        _usage["total"] += 1
        left = PER_PLAYER - used - 1

    q = live_quiz.live_question(_data["docs"], _data["bank"], rng=random.SystemRandom(),
                                exclude_bank_ids=req.seen_bank_ids)
    q["player_left"] = left
    if q.get("mode") == "live":
        threading.Thread(target=_log_question, args=(q,), daemon=True).start()
    return q
