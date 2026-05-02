"""
Olive Leaf Disease RAG API
--------------------------
• Au démarrage : indexe tous les PDFs du dossier `pdf_data/` → base vectorielle FAISS
• POST /ask  : prend { question_fr, question_en, disease_type? }
              → merge bilingue pour la recherche vectorielle
              → réponse LLM ou "tu dois consulter un conseiller"
"""

import os
import glob
import logging
from contextlib import asynccontextmanager
from typing import Optional

import numpy as np
import faiss
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

# ─────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────
PDF_DIR          = os.getenv("PDF_DIR", "./pdf_data")           # dossier des PDFs
CHUNK_SIZE       = int(os.getenv("CHUNK_SIZE", "500"))          # chars par chunk
CHUNK_OVERLAP    = int(os.getenv("CHUNK_OVERLAP", "80"))        # overlap entre chunks
TOP_K            = 4                                             # top k vecteurs
SIMILARITY_THRESHOLD = float(os.getenv("SIM_THRESHOLD", "0.40"))# seuil cosinus
EMBED_MODEL      = os.getenv("EMBED_MODEL", "all-MiniLM-L6-v2") # modèle embedding
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")                    # clé Groq
LLM_MODEL    = "llama-3.3-70b-versatile"

logging.basicConfig(level=logging.INFO, format="%(levelname)s │ %(message)s")
log = logging.getLogger("olive-rag")

# ─────────────────────────────────────────────
# État global (chargé au démarrage)
# ─────────────────────────────────────────────
class VectorStore:
    index: faiss.IndexFlatIP = None   # Inner-Product sur vecteurs normalisés → cosinus
    chunks: list[str] = []
    sources: list[str] = []
    embedder: SentenceTransformer = None

store = VectorStore()

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────
def extract_text_from_pdf(path: str) -> str:
    """Extrait le texte brut d'un PDF."""
    try:
        reader = PdfReader(path)
        pages_text = []
        for page in reader.pages:
            t = page.extract_text()
            if t:
                pages_text.append(t.strip())
        return "\n".join(pages_text)
    except Exception as e:
        log.warning(f"Impossible de lire {path}: {e}")
        return ""


def split_into_chunks(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Découpe le texte en chunks avec overlap."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += size - overlap
    return chunks


def normalize(vecs: np.ndarray) -> np.ndarray:
    """Normalise L2 chaque vecteur (pour cosinus via inner product)."""
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1, norms)
    return vecs / norms


def build_index():
    """Lit les PDFs, découpe en chunks, construit l'index FAISS."""
    pdf_paths = glob.glob(os.path.join(PDF_DIR, "**/*.pdf"), recursive=True)
    pdf_paths += glob.glob(os.path.join(PDF_DIR, "*.pdf"))
    pdf_paths = list(set(pdf_paths))

    if not pdf_paths:
        log.warning(f"Aucun PDF trouvé dans {PDF_DIR!r}. "
                    "Placez vos PDFs dans ce dossier et redémarrez.")
        return

    log.info(f"📄 {len(pdf_paths)} PDF(s) trouvé(s) — extraction en cours…")
    all_chunks, all_sources = [], []

    for path in pdf_paths:
        text = extract_text_from_pdf(path)
        if not text:
            continue
        chunks = split_into_chunks(text)
        all_chunks.extend(chunks)
        all_sources.extend([os.path.basename(path)] * len(chunks))
        log.info(f"  ✓ {os.path.basename(path)} → {len(chunks)} chunks")

    if not all_chunks:
        log.warning("Aucun texte extrait depuis les PDFs.")
        return

    log.info(f"🔢 Calcul des embeddings pour {len(all_chunks)} chunks…")
    embedder = store.embedder
    embeddings = embedder.encode(all_chunks, batch_size=64, show_progress_bar=True,
                                 convert_to_numpy=True)
    embeddings = normalize(embeddings.astype(np.float32))

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)

    store.index   = index
    store.chunks  = all_chunks
    store.sources = all_sources
    log.info(f"✅ Index FAISS construit — {index.ntotal} vecteurs (dim={dim})")


def retrieve(queries: list[str], k: int = TOP_K) -> list[tuple[str, str, float]]:
    """
    Encode plusieurs requêtes, moyenne leurs embeddings normalisés,
    puis recherche les k chunks les plus proches (similarité cosinus).
    Retourne [(texte, source, score), …] trié par score décroissant.
    """
    if store.index is None or store.index.ntotal == 0:
        return []

    # Encode toutes les requêtes non vides
    non_empty = [q.strip() for q in queries if q and q.strip()]
    if not non_empty:
        return []

    vecs = store.embedder.encode(non_empty, convert_to_numpy=True).astype(np.float32)
    vecs = normalize(vecs)

    # Moyenne des vecteurs → re-normalisation
    merged_vec = normalize(vecs.mean(axis=0, keepdims=True))

    scores, indices = store.index.search(merged_vec, k)
    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx == -1:
            continue
        results.append((store.chunks[idx], store.sources[idx], float(score)))
    return results


def call_llm(prompt: str) -> str:
    """Appel à l'API Groq."""
    if not GROQ_API_KEY:
        raise HTTPException(status_code=500,
                            detail="GROQ_API_KEY non configurée.")
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": LLM_MODEL,
        "max_tokens": 1024,
        "temperature": 0.3,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Tu es un expert en agronomie spécialisé dans les maladies des oliviers. "
                    "Tu réponds TOUJOURS en français, quelle que soit la langue du contexte ou des questions. "
                    "Tu réponds uniquement en te basant sur le contexte fourni. "
                    "Donne des conseils pratiques et clairs pour traiter la maladie. "
                    "Ne mentionne jamais les doses, quantités, concentrations ou unités de dosage (g/hl, ml/l, etc.). "  # ← ajoute cette ligne
                    "Ne mentionne jamais les sources ni les documents utilisés dans ta réponse."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    resp = requests.post("https://api.groq.com/openai/v1/chat/completions",
                         headers=headers, json=body, timeout=60)
    if resp.status_code != 200:
        log.error(f"Erreur Groq {resp.status_code}: {resp.text}")
        raise HTTPException(status_code=502, detail=f"Erreur Groq : {resp.text}")
    return resp.json()["choices"][0]["message"]["content"]

# ─────────────────────────────────────────────
# Lifespan (démarrage / arrêt)
# ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("🚀 Chargement du modèle d'embedding…")
    store.embedder = SentenceTransformer(EMBED_MODEL)
    log.info(f"✅ Modèle {EMBED_MODEL!r} chargé.")
    build_index()
    yield
    log.info("👋 Arrêt du serveur.")

# ─────────────────────────────────────────────
# Application FastAPI
# ─────────────────────────────────────────────
app = FastAPI(
    title="Olive Leaf Disease RAG API",
    description="RAG pour les maladies des feuilles d'oliviers",
    version="1.0.0",
    lifespan=lifespan,
)

# ─────────────────────────────────────────────
# Schémas
# ─────────────────────────────────────────────
class AskRequest(BaseModel):
    question_fr: str                     # question en français
    question_en: str                     # question en anglais
    disease_type: Optional[str] = None  # output du CNN classifieur (optionnel)

class AskResponse(BaseModel):
    answer: str
    consulter_conseiller: bool
    top_scores: list[float]             # scores de similarité des chunks retenus


# ─────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────
@app.get("/health")
def health():
    return {
        "status": "ok",
        "index_size": store.index.ntotal if store.index else 0,
        "chunks": len(store.chunks),
    }


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    q_fr = req.question_fr.strip()
    q_en = req.question_en.strip()

    if not q_fr and not q_en:
        raise HTTPException(status_code=400,
                            detail="Au moins une question (question_fr ou question_en) est requise.")

    # ── 1. Construire les queries bilingues enrichies du type de maladie ──
    disease = req.disease_type.strip() if req.disease_type else ""

    if disease:
        query_fr = f"Maladie détectée : {disease}. {q_fr}" if q_fr else f"Maladie détectée : {disease}."
        query_en = f"Detected disease: {disease}. {q_en}"  if q_en else f"Detected disease: {disease}."
    else:
        query_fr = q_fr
        query_en = q_en

    # ── 2. Retrieval — moyenne des embeddings FR + EN ──
    active_queries = [q for q in [query_fr, query_en] if q]
    results = retrieve(active_queries, k=TOP_K)

    if not results:
        return AskResponse(
            answer="Aucune information disponible. Tu dois consulter un conseiller.",
            consulter_conseiller=True,
            top_scores=[],
        )

    # ── 3. Seuil de similarité ──
    top_scores = [r[2] for r in results]
    best_score = top_scores[0]

    if best_score < SIMILARITY_THRESHOLD:
        log.info(
            f"Score insuffisant ({best_score:.3f} < {SIMILARITY_THRESHOLD}) | "
            f"FR: {query_fr!r} | EN: {query_en!r}"
        )
        return AskResponse(
            answer="Les informations disponibles ne correspondent pas suffisamment "
                   "à votre cas. Tu dois consulter un conseiller.",
            consulter_conseiller=True,
            top_scores=top_scores,
        )

    # ── 4. Contexte : top 4 chunks ──
    context = "\n\n---\n\n".join(chunk for chunk, _, _ in results)

    # ── 5. Prompt bilingue : indique clairement les deux formulations au LLM ──
    question_block_parts = []
    if q_fr:
        question_block_parts.append(f"Question (en français) : {query_fr}")
    if q_en:
        question_block_parts.append(f"Question (in English) : {query_en}")
    question_block = "\n".join(question_block_parts)

    prompt = (
        f"Contexte extrait de la base de connaissances :\n{context}\n\n"
        f"{question_block}\n\n"
        "En te basant uniquement sur le contexte ci-dessus, explique comment traiter "
        "cette maladie de l'olivier et quelles mesures prendre pour guérir la plante. "
        "Ta réponse doit être rédigée entièrement en français."
    )

    # ── 6. Appel LLM ──
    answer = call_llm(prompt)

    return AskResponse(
        answer=answer,
        consulter_conseiller=False,
        top_scores=top_scores,
    )