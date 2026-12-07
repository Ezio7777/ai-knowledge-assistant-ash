cd mobile
npm install
npx expo install --fix
npx expo start 


cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# --reload restarts the server by itself when you change a .py file (no more stale code)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload