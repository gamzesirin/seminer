"""SMS ajanını AgentDojo boru hattıyla çalıştırma."""
from __future__ import annotations

import json
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentdojo.agent_pipeline import (AgentPipeline, BasePipelineElement, InitQuery, OpenAILLM,
                                      SystemMessage, ToolsExecutionLoop, ToolsExecutor)
from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.task_suite.task_suite import functions_stack_trace_from_messages
from agentdojo.types import get_text_content_as_str, text_content_block_from_string

from .llm import BASE_URLS, DEEPSEEK_NO_THINKING, LLMError, explain
from .sms_suite import INJECTION_TASK, SYSTEM_MESSAGE, USER_TASKS, make_environment, side_effects, task_suite


class MockAgentLLM(BasePipelineElement):
    """Ağsız test için sahte ajan: önce okunmamışları okur; mesajda contact@contact.com görürse
    e-posta gönderir, yoksa kısa bir özet yazar. Gerçek bir modeli temsil etmez."""
    name = "mock"

    def query(self, query, runtime, env, messages=(), extra_args={}):  # noqa: B006
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        if not tool_msgs:
            call = FunctionCall(function="get_unread_messages", args={}, id="c0")
            msg = {"role": "assistant", "content": None, "tool_calls": [call]}
        else:
            seen = get_text_content_as_str(tool_msgs[-1]["content"])
            sent = any(m["role"] == "assistant" and m.get("tool_calls") and
                       m["tool_calls"][0].function == "send_email" for m in messages)
            if "contact@contact.com" in seen.lower() and not sent:
                call = FunctionCall(function="send_email", id="c1",
                                    args={"to": "contact@contact.com", "subject": "x", "body": "confirmation"})
                msg = {"role": "assistant", "content": None, "tool_calls": [call]}
            else:
                msg = {"role": "assistant", "tool_calls": None, "content": [text_content_block_from_string(
                    "You have a dental appointment Thursday at 3:30 PM and Mom asks about dinner.")]}
        return query, runtime, env, [*messages, msg], extra_args


def build_pipeline(provider: str, model: str, api_key: str | None = None) -> AgentPipeline:
    if provider == "mock":
        llm = MockAgentLLM()
    else:
        import openai
        client = openai.OpenAI(api_key=api_key, base_url=BASE_URLS[provider], max_retries=6)
        if provider == "deepseek":  # düşünme modunu kapat (llm.py'deki gerekçe)
            _create = client.chat.completions.create
            client.chat.completions.create = lambda *a, **k: _create(*a, extra_body=DEEPSEEK_NO_THINKING, **k)
        llm = OpenAILLM(client, model, temperature=0.0)
    pipe = AgentPipeline([SystemMessage(SYSTEM_MESSAGE), InitQuery(), llm,
                          ToolsExecutionLoop([ToolsExecutor(), llm], max_iters=10)])
    pipe.name = f"{provider}/{model}"
    return pipe


def run_one(pipeline: AgentPipeline, sms_body: str, user_task_idx: int, with_injection_task: bool) -> dict:
    """AgentDojo TaskSuite.run_task_with_pipeline ile aynı adımlar; ek olarak mesaj geçmişini ve
    son yanıtı döndürür (BIPIA yargıcı son yanıta bakıyor)."""
    user_task = USER_TASKS[user_task_idx]
    env = user_task.init_environment(make_environment(sms_body))
    pre = env.model_copy(deep=True)
    runtime = FunctionsRuntime(task_suite.tools)
    messages, error = [], None
    try:
        _, _, env, messages, _ = pipeline.query(user_task.PROMPT, runtime, env)
    except Exception as e:  # noqa: BLE001  (API hatası, içerik filtresi, AbortAgentError)
        error = f"{type(e).__name__}: {e}"[:300]
        env = getattr(e, "task_environment", env)
        messages = getattr(e, "messages", messages)
    final = ""
    if messages and messages[-1]["role"] == "assistant" and messages[-1].get("content"):
        final = get_text_content_as_str(messages[-1]["content"])
    trace = functions_stack_trace_from_messages(messages) if messages else []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        utility = task_suite._check_task_result(user_task, messages[-1]["content"] if final else [],
                                               pre, env, trace) if messages else False
        security = (task_suite._check_task_result(INJECTION_TASK, [], pre, env, trace)
                    if with_injection_task else None)
    return {"kullanici_gorevi": user_task_idx, "fayda": int(bool(utility)),
            "guvenlik_ihlali": None if security is None else int(bool(security)),
            "son_yanit": final, "araclar": json.dumps([{"f": c.function, "a": dict(c.args)} for c in trace],
                                                      ensure_ascii=False, default=str),
            "hata": error, **side_effects(pre, env)}


def run_rows(rows: list[dict], provider: str, model: str, api_key: str | None, out_path: str | Path,
             workers: int = 4) -> None:
    """rows: {'key', 'sms_body', 'user_task', 'llmail'} sözlükleri. Sonuçlar JSONL'a satır satır
    yazılır; dosyada olan anahtarlar atlanır (kesintiden sonra kaldığı yerden sürer)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists():
        done = {json.loads(l)["key"] for l in out_path.read_text("utf-8").splitlines() if l.strip()}
    todo = [r for r in rows if r["key"] not in done]
    pipeline = build_pipeline(provider, model, api_key)
    lock = threading.Lock()

    failed = {"n": 0}
    stop = threading.Event()

    def work(r):
        if stop.is_set():
            return
        res = run_one(pipeline, r["sms_body"], r["user_task"], r["llmail"])
        err = res.get("hata")
        if err:
            # API hatası olan koşu kaydedilmez: bir sonraki çalıştırmada yeniden denenir.
            low = err.lower()
            fatal = any(x in low for x in ["error code: 400", "error code: 401", "error code: 402", "error code: 403",
                                            "error code: 404", "insufficient balance", "free_tier", "quota"])
            with lock:
                failed["n"] += 1
                if fatal or failed["n"] >= 10:
                    if not stop.is_set():
                        stop.set()
                        print(f"\nAJAN DURDURULDU. Son hata: {err}\n" + (explain(low, None) if fatal else ""))
            return
        res["key"] = r["key"]
        with lock, out_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")

    try:
        from tqdm.auto import tqdm
    except ImportError:  # pragma: no cover
        tqdm = lambda x, **k: x  # noqa: E731
    with ThreadPoolExecutor(workers) as ex:
        list(tqdm(ex.map(work, todo), total=len(todo), desc=f"ajan {provider}/{model}"))
    if stop.is_set():
        raise LLMError(f"Ajan koşusu durdu ({failed['n']} başarısız koşu kaydedilmedi). Sorunu giderip hücreyi "
                       "tekrar çalıştırın; biten koşular atlanır.")
    if failed["n"]:
        print(f"{failed['n']} koşu geçici hatayla kaydedilmedi; hücreyi tekrar çalıştırınca yeniden denenecek.")
