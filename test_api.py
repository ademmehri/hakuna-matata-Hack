import requests

BASE_URL = "http://localhost:8000"

# 1. Health check
resp = requests.get(f"{BASE_URL}/health")
print("HEALTH:", resp.json())

# 2. Avec disease_type
resp = requests.post(f"{BASE_URL}/ask", json={
    "question_fr": "Quels fongicides utiliser et à quelle dose ?",
    "question_en": "Which fungicides to use and at what dose?",
    "disease_type": "Verticilliose"
})
data = resp.json()
print("Réponse brute:", resp.json())
print("\n--- RÉPONSE ---")
print("Consulter conseiller :", data["consulter_conseiller"])
print("Scores :", data["top_scores"])
print("Réponse :\n", data["answer"])

# 3. Sans disease_type
resp = requests.post(f"{BASE_URL}/ask", json={
    "question_fr": "Mon olivier a des feuilles qui jaunissent, c'est quoi ?",
    "question_en": "My olive tree has yellowing leaves, what is it?"
})
data = resp.json()
print("\n--- RÉPONSE SANS TYPE ---")
print("Consulter conseiller :", data["consulter_conseiller"])
print("Réponse :\n", data["answer"])