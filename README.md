# Visa Copilot
Backend: FastAPI. Frontend: Next.js.
## Lancer le backend
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
## Lancer le frontend
cd frontend
npm install
npm run dev


## Avertissement

Visa Copilot aide à organiser et vérifier les pièces d'un dossier. Il ne décide pas de l'admissibilité, ne prédit pas l'approbation d'un visa, ne donne aucune garantie et ne remplace pas un professionnel qualifié. Toute règle affichée doit être reliée à une source, un pays, un type de visa, une date de validité et une date de vérification.
