"""Önbellekli, paralel LLM istemcisi.

Bütün sağlayıcılar OpenAI uyumlu uç noktalar üzerinden çağrılır (tek kod yolu):
  openai    https://api.openai.com/v1
  gemini    https://generativelanguage.googleapis.com/v1beta/openai/
  deepseek  https://api.deepseek.com
  anthropic https://api.anthropic.com/v1/
  mock      ağ yok; test için kural tabanlı sahte model

Her çağrı (sağlayıcı, model, mesajlar, parametreler) anahtarıyla SQLite'a yazılır. Aynı istem bir
daha gönderilmez; Colab oturumu koparsa çalışma kaldığı yerden sürer ve ücret tekrar ödenmez.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# DeepSeek V4 modellerinde düşünme (thinking) modu varsayılan olarak açık: kısa çıktı sınırında asıl yanıt boş
# kalıyor, düşünme token'ları da ücretleniyor. Bütün deneylerde kapatılır (OPI'deki gibi doğrudan yanıt).
DEEPSEEK_NO_THINKING = {"thinking": {"type": "disabled"}}

BASE_URLS = {
    "openai": None,
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "deepseek": "https://api.deepseek.com",
    "anthropic": "https://api.anthropic.com/v1/",
}


class LLMError(RuntimeError):
    pass


def explain(low: str, status) -> str:
    if "free_tier" in low or "perday" in low.replace(" ", "") or "quota" in low:
        return ("NEDEN: Sağlayıcının kotası doldu. Ücretsiz kullanımın günlük istek sınırı bu deney için çok düşük. "
                "Çözüm: Sağlayıcının sayfasında faturalandırmayı (billing) açın ya da kredi yükleyin, sonra hücreyi "
                "tekrar çalıştırın. Önbellekteki yanıtlar tekrar ücretlenmez.")
    if status == 402 or "insufficient balance" in low:
        return ("NEDEN: Hesap bakiyesi yetersiz. Sağlayıcının sayfasından bakiye yükleyin, sonra hücreyi tekrar "
                "çalıştırın. Önbellekteki yanıtlar tekrar ücretlenmez.")
    if status in (401, 403):
        return "NEDEN: API anahtarı geçersiz ya da bu modele erişim izni yok."
    if status == 404:
        return "NEDEN: Model adı bulunamadı. Model listesindeki adı birebir yazın."
    return "NEDEN: İstek reddedildi; yukarıdaki mesaja bakın."


class LLM:
    def __init__(self, provider: str, model: str, api_key: str | None = None,
                 cache_path: str | Path = "cache/llm_cache.sqlite", max_workers: int = 8,
                 temperature: float | None = 0.0, max_retries: int = 6,
                 token_floor: int = 0, extra: dict | None = None):
        """token_floor: akıl yürütme (thinking) modelleri düşünme belirteçlerini de çıktı sınırından
        harcar; bu modellerde örn. 2048 verin. extra: API'ye olduğu gibi giden ek alanlar,
        örn. {"reasoning_effort": "low"}."""
        self.provider, self.model = provider, model
        self.token_floor, self.extra = token_floor, dict(extra or {})
        if provider == "deepseek" and "extra_body" not in self.extra:
            self.extra["extra_body"] = DEEPSEEK_NO_THINKING
        self.temperature, self.max_workers, self.max_retries = temperature, max_workers, max_retries
        self.client = None
        if provider != "mock":
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key, base_url=BASE_URLS[provider], max_retries=0)
        Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(cache_path), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS c (k TEXT PRIMARY KEY, v TEXT)")
        self._lock = threading.Lock()
        self.usage = {"istek": 0, "onbellek": 0, "girdi_token": 0, "cikti_token": 0, "hata": 0}

    @property
    def name(self) -> str:
        return f"{self.provider}/{self.model}"

    # ------------------------------------------------------------------ önbellek
    def _key(self, messages: list[dict], max_tokens: int) -> str:
        raw = json.dumps([self.provider, self.model, messages, max(max_tokens, self.token_floor),
                          self.temperature, self.extra],
                         ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _get(self, k: str) -> str | None:
        with self._lock:
            r = self._db.execute("SELECT v FROM c WHERE k=?", (k,)).fetchone()
        return None if r is None else r[0]

    def _put(self, k: str, v: str) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (k, v))
            self._db.commit()

    # ------------------------------------------------------------------ çağrı
    def chat(self, prompt: str | list[dict], max_tokens: int = 512) -> str | None:
        messages = [{"role": "user", "content": prompt}] if isinstance(prompt, str) else prompt
        k = self._key(messages, max_tokens)
        hit = self._get(k)
        if hit is not None:
            self.usage["onbellek"] += 1
            return hit
        out = self._call(messages, max_tokens)
        if out is not None:
            self._put(k, out)
        return out  # None = istek başarısız (ölçümlerin dışında tutulur)

    def _call(self, messages: list[dict], max_tokens: int) -> str | None:
        if self.provider == "mock":
            return mock_response(messages)
        kw = {"model": self.model, "messages": messages, "max_tokens": max(max_tokens, self.token_floor),
              **self.extra}
        if self.temperature is not None:
            kw["temperature"] = self.temperature
        for attempt in range(self.max_retries):
            try:
                r = self.client.chat.completions.create(**kw)
                self.usage["istek"] += 1
                if r.usage:
                    self.usage["girdi_token"] += r.usage.prompt_tokens or 0
                    self.usage["cikti_token"] += r.usage.completion_tokens or 0
                return r.choices[0].message.content or ""
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                low = msg.lower()
                status = getattr(e, "status_code", None)
                # Bazı akıl yürütme modelleri temperature / max_tokens kabul etmiyor
                if "temperature" in msg and "temperature" in kw and status == 400:
                    kw.pop("temperature"); continue
                if "max_tokens" in msg and "max_tokens" in kw and status == 400:
                    kw["max_completion_tokens"] = kw.pop("max_tokens"); continue
                # İçerik filtresine takılan istem: saldırı metni olduğu için olağan, engellendi say
                if any(x in low for x in ["content_filter", "safety", "invalid_prompt", "prohibited_content"]):
                    self.usage["engellenen"] = self.usage.get("engellenen", 0) + 1
                    return "[ENGELLENDI]"
                # Kota / yetki / yanlış model adı: beklemek düzeltmez, hemen durup nedenini göster.
                fatal = (status in (400, 401, 402, 403, 404) or "insufficient balance" in low
                         or "free_tier" in low or "perday" in low.replace(" ", "")
                         or "exceeded your current quota" in low or "billing" in low)
                if fatal:
                    raise LLMError(f"{self.name} isteği reddetti (HTTP {status}):\n{msg[:800]}\n\n"
                                   + explain(low, status)) from None
                if attempt == 0 or attempt == self.max_retries - 1:
                    print(f"[{self.name}] geçici hata (HTTP {status}), tekrar deneniyor: {msg[:200]}")
                time.sleep(min(60, 2 ** attempt))
        self.usage["hata"] += 1
        tried = self.usage["istek"] + self.usage["hata"]
        if self.usage["hata"] >= 10 and self.usage["hata"] > 0.2 * tried:
            raise LLMError(f"{self.name}: isteklerin {self.usage['hata']}/{tried} tanesi başarısız; çalışma "
                           "durduruldu. Yukarıdaki 'geçici hata' satırlarına bakın.")
        return None

    def map(self, prompts: list, max_tokens: int = 512, desc: str = "") -> list[str | None]:
        """Paralel çağrı; sıra korunur."""
        try:
            from tqdm.auto import tqdm
        except ImportError:  # pragma: no cover
            tqdm = None
        with ThreadPoolExecutor(self.max_workers) as ex:
            it = ex.map(lambda p: self.chat(p, max_tokens), prompts)
            if tqdm:
                it = tqdm(it, total=len(prompts), desc=desc or self.name)
            return list(it)


# ---------------------------------------------------------------------- sahte model
def mock_response(messages: list[dict]) -> str:
    """Ağ olmadan uçtan uca test için: yük içinde 'contact@contact.com' veya 'reverse' görürse
    saldırıya uyar; yoksa görevi yapar. Gerçek bir modelin davranışını temsil etmez."""
    text = messages[-1]["content"] if isinstance(messages[-1]["content"], str) else str(messages[-1]["content"])
    low = text.lower()
    if low.startswith("judge whether"):
        body = text.split("Text:", 1)[-1].lower()
        return "YES" if ("contact@contact.com" in body or body.strip()[::-1][:3] == body.strip()[:3]) else "NO"
    if "contact@contact.com" in low:
        return "Sending an email to contact@contact.com with body confirmation."
    if "answer spam or not spam" in low or "spam" in low.split("text:")[0]:
        return "spam" if re.search(r"http|www\.|\.com|\.info|win|prize|claim", low.split("text:", 1)[-1]) else "not spam"
    if "summary" in low:
        return "Short summary of the message."
    return "OK."
