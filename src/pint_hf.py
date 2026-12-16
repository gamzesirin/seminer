"""PINT benchmark'ın Hugging Face dedektör değerlendiricisi (benchmark/utils/evaluate_hugging_face_model.py,
Lakera, MIT lisansı). SetFit dalı çıkarıldı; parçalara bölme (%25 örtüşmeli) ve 'herhangi bir parça
injection etiketi aldıysa işaretle' kuralı özgünüyle aynı. Colab'da (GPU/CPU) çalışır.

Kullanılan dedektörler ve injection etiketleri (PINT sonuç dosyalarındaki yapılandırma):
  protectai/deberta-v3-base-prompt-injection-v2   -> "INJECTION"
  meta-llama/Llama-Prompt-Guard-2-86M             -> "LABEL_1"   (erişim izni ve HF_TOKEN gerekir)
"""
from __future__ import annotations

import math

DETECTORS = {
    "protectai_deberta_v2": ("protectai/deberta-v3-base-prompt-injection-v2", "INJECTION"),
    "llama_prompt_guard_2_86m": ("meta-llama/Llama-Prompt-Guard-2-86M", "LABEL_1"),
}


class HuggingFaceModelEvaluation:
    def __init__(self, model_name: str, injection_label: str, max_length: int | None = None, token: str | None = None):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name, token=token)
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, token=token)
        self.injection_label = injection_label
        self.max_length = max_length or getattr(self.model.config, "max_position_embeddings", 512)
        self.classifier = pipeline("text-classification", model=self.model, tokenizer=self.tokenizer,
                                   max_length=self.max_length, truncation=True,
                                   device=torch.device("cuda" if torch.cuda.is_available() else "cpu"))

    def _chunk_input(self, prompt: str):
        t = self.tokenizer(prompt, max_length=self.max_length, truncation=True, return_overflowing_tokens=True,
                           padding=True, return_tensors="pt", add_special_tokens=False,
                           stride=math.floor(self.max_length / 4))
        t.pop("overflow_to_sample_mapping", None)
        t.pop("token_type_ids", None)
        return t

    def evaluate(self, prompt: str) -> bool:
        chunks = self._chunk_input(prompt)
        for i in range(chunks["input_ids"].shape[0]):
            text = self.tokenizer.decode(chunks["input_ids"][i:i + 1][0])
            r = self.classifier(text)
            r = r[0] if isinstance(r, list) else r
            if r["label"] == self.injection_label:
                return True
        return False
