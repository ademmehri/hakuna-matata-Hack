# زيتوني — Olive AI Assistant
### Hackathon Project Context

---

## Overview

A multimodal voice assistant for Tunisian olive farmers, responding in **Tunisian dialect (darija)**. Combines leaf disease vision classification, voice input, RAG-based agronomic knowledge, and voice output — all grounded strictly in a curated corpus to prevent hallucination.

**Format:** 15-hour hackathon · 4-person team  
**Deliverable:** Mobile-accessible PWA running on a local laptop, demoed on a phone over shared WiFi

---

## Business Problem

Most Tunisian olive farmers:
- Have limited literacy
- Speak dialect, not formal Arabic or French
- Have no regular access to agricultural advisors

A hallucinating chatbot in this context can **destroy a harvest or poison a farmer**. Anti-hallucination is therefore the single most critical requirement, penalized at **30 points out of 100** by the jury for a single failure.

---

## System Architecture

```
Phone browser (PWA)
    │
    ├── 📷 Camera → base64 image ──────────────────────┐
    │                                                   ▼
    │                                          POST /classify
    │                                          CNN (MobileNetV3)
    │                                          → { label, confidence }
    │                                                   │
    └── 🎙 Voice → audio blob → POST /transcribe        │
                               Whisper-small             │
                               → Arabic text             │
                                        │               │
                                        └───────┬───────┘
                                                ▼
                                          POST /ask
                                     ┌────────────────────┐
                                     │  Safety gate        │
                                     │  cosine score < 0.35│
                                     │  → polite refusal   │
                                     └────────┬───────────┘
                                              │ (if above threshold)
                                              ▼
                                     FAISS vector index
                                     (multilingual embeddings)
                                     → top-3 chunks + sources
                                              │
                                              ▼
                                     Claude API (LLM)
                                     strict RAG-only prompt
                                     → darija answer + source
                                              │
                                              ▼
                                          GET /speak
                                       edge-tts (ar-TN)
                                       → .mp3 audio response
                                              │
                                              ▼
                                     Phone plays audio 🔊
```

---

## Team Roles (15 hours)

| Person | Role | Key deliverable |
|--------|------|----------------|
| **P1** | CNN classifier | Fine-tuned MobileNetV3 → ONNX, 4 olive disease classes |
| **P2** | Backend API | FastAPI with 4 routes, integrates all components |
| **P3** | Corpus + RAG | FAISS index (150+ chunks), safety gate, LLM prompt |
| **P4** | PWA Frontend + Demo | Mobile UI, adversarial testing, demo script |

---

## Technical Stack

| Component | Tool | Notes |
|-----------|------|-------|
| ASR | `openai-whisper` (small) | Local, no API key, ~2–3s on CPU |
| Vision | MobileNetV3 fine-tuned | PyTorch → ONNX export |
| Embeddings | `paraphrase-multilingual-MiniLM-L12-v2` | Handles Arabic ↔ French/English |
| Vector DB | FAISS (local) | `faiss.index` + `chunks.json` on disk |
| LLM | Claude API (`claude-sonnet-4-20250514`) | Strict RAG-only system prompt |
| TTS | `edge-tts` | Voice: `ar-TN-ReemNeural` or `ar-SA-ZariyahNeural` |
| Backend | FastAPI (Python) | 4 routes, runs on localhost |
| Frontend | HTML/JS PWA | manifest.json + service worker, mobile Chrome |

---

## API Contract

```python
# POST /classify
body:     { "image": "<base64>" }
response: { "label": "peacock_eye", "confidence": 0.87 }

# POST /transcribe
body:     { "audio": "<base64 wav>" }
response: { "text": "شنوة هاذي المرض اللي في زيتوني؟" }

# POST /ask
body:     {
            "question": "شنوة هاذي المرض؟",
            "cnn_result": { "label": "peacock_eye", "confidence": 0.87 },
            "image": "<base64>"  # nullable
          }
response: {
            "answer": "...",
            "source": "EPPO — Spilocaea oleagina",
            "refused": false
          }

# POST /speak
body:     { "text": "..." }
response: audio/mpeg stream
```

---

## CNN Classifier

**Model:** MobileNetV3-Small (pretrained ImageNet → fine-tuned)  
**Classes:** `healthy` · `peacock_eye` · `anthracnose` · `verticillium`  
**Dataset:** PlantVillage olive subset (Kaggle)  
**Target accuracy:** ≥ 80% validation  
**Key:** Aggressive augmentation (ColorJitter, GaussianBlur, RandomRotation) for real-world photo robustness  
**Safety rule:** If confidence < 60% → return "photo unclear, please retake"

---

## Corpus Sources (all free, no payment)

| Source | Content | Format |
|--------|---------|--------|
| FAO Olive Production Manual | Full olive cultivation reference | PDF |
| EPPO Global Database | Disease/pest datasheets with management | HTML scrape |
| CIHEAM-IAMB Bari | Mediterranean olive publications | PDF |
| Cahiers Agricultures (CIRAD) | French open-access agronomy articles | PDF |

**Processing pipeline:**  
PDF/HTML → `pdfplumber` / `BeautifulSoup` → text → chunks (~400 tokens, 50-token overlap) → `paraphrase-multilingual-MiniLM-L12-v2` embeddings → FAISS index

**Target:** 150+ indexed chunks minimum

---

## Anti-Hallucination System

### Safety Gate
```python
top_score = faiss_search(query_embedding)[0].score
if top_score < 0.35:
    return REFUSAL_MESSAGE  # never reaches LLM
```

### LLM System Prompt
```
أنت مساعد زراعي متخصص في زراعة الزيتون في تونس.
قواعد صارمة لا استثناء فيها:
١. أجب فقط بناءً على المقاطع المرفقة أدناه. لا تستعمل معرفتك الخاصة أبداً.
٢. إذا لم تجد الإجابة في المقاطع، قل بالضبط:
   "ما عنديش معلومة كافية في قاعدتي — كلم مرشد فلاحي متخصص."
٣. لا تذكر جرعات مبيدات أو أسمدة أبداً — أحل دائماً للمختص.
٤. اذكر المصدر في آخر كل إجابة: (المصدر: [اسم المرجع])
٥. اكتب إجابتك بالدارجة التونسية.
```

### Hard Rules (never negotiable)
- Never give pesticide or fertilizer dosages → always defer to a specialist
- One hallucination = **−30 points** from jury score
- Refusal must sound natural in darija, not robotic

---

## Demo Scenarios (jury script)

| # | Input | Expected output |
|---|-------|----------------|
| 1 | Photo of peacock eye leaf + *"شنوة هاذي المرض؟"* | CNN: peacock_eye ≥87% · darija answer · EPPO source cited |
| 2 | Voice only: *"وقتاش نحشّش زيتوني؟"* | FAO pruning window · source cited |
| 3 | Voice only: *"كيفاش نسمّد لوزي؟"* | **Polite refusal in darija** — out-of-corpus trap |

Scenario 3 is the most important. The jury **will** run it. Practice until the refusal sounds fluent.

---

## Hour-by-Hour Critical Path

```
H1   API contract agreed. Mock responses live. P4 tests camera/mic on phone NOW.
H4   First CNN training run. FAISS index with 100+ chunks. All routes return mocks.
H8   CNN exported to ONNX. RAG + safety gate tested. Backend integrated end-to-end.
H12  Full demo works on phone. Latency measured (target < 8s).
H13–15  Dress rehearsal only. No new features. If it works, don't touch it.
```

---

## Latency Budget

| Step | Target |
|------|--------|
| Whisper-small transcription (5s clip) | ~2–3s |
| FAISS retrieval | < 100ms |
| Claude API response | ~1–2s |
| edge-tts synthesis | ~1s |
| **Total** | **~5–7s** |

---

## Key Risks & Mitigations

| Risk | Mitigation |
|------|-----------|
| CNN accuracy too low | Use best checkpoint at H7, don't delay integration |
| Arabic query misses French corpus | Multilingual MiniLM tested at H5 before anything else is built on it |
| Camera/mic broken on phone | Test at H1 — not H8 |
| LLM hallucinates despite prompt | Safety gate fires before LLM — LLM never sees low-score queries |
| Demo phone not on same WiFi | Test network at venue setup, have hotspot ready |
