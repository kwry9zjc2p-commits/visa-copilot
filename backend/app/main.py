from fastapi import FastAPI,Request,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .database import Base,engine
from . import models
from .routes import visas, documents, auth, admin, mfa, dashboard, review, payments, registry, rules_admin, questionnaire, freshness, draft, refusal, appointments, sharing
import os,time
Base.metadata.create_all(bind=engine)
app=FastAPI(title="Visa Copilot API")
ALLOWED_ORIGINS=os.getenv("ALLOWED_ORIGINS","http://localhost:3000").split(",")
app.add_middleware(CORSMiddleware,allow_origins=ALLOWED_ORIGINS,allow_credentials=True,allow_methods=["GET","POST","OPTIONS"],allow_headers=["Content-Type","Authorization"])
_rate={}
def rate_limit(request:Request):
    if request.method=="OPTIONS" or request.url.path=="/": return
    ip=request.client.host if request.client else "unknown"
    now=time.time()
    window=60
    limit=int(os.getenv("RATE_LIMIT_PER_MIN","60"))
    key=f"{ip}:{request.url.path}"
    if key not in _rate: _rate[key]=[]
    _rate[key]=[t for t in _rate[key] if now-t<window]
    if len(_rate[key])>=limit:
        raise HTTPException(status_code=429,detail="Too many requests")
    _rate[key].append(now)
@app.middleware("http")
async def security_middleware(request:Request,call_next):
    rate_limit(request)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'self'"
    return response
app.include_router(auth.router)
app.include_router(mfa.router)
app.include_router(visas.router)
app.include_router(documents.router)
app.include_router(admin.router)
app.include_router(dashboard.router)
app.include_router(review.router)
app.include_router(payments.router)
app.include_router(registry.router)
app.include_router(rules_admin.router)
app.include_router(questionnaire.router)
app.include_router(freshness.router)
app.include_router(draft.router)
app.include_router(refusal.router)
app.include_router(appointments.router)
app.include_router(sharing.router)
@app.get("/")
def root(): return {"status":"ok"}
