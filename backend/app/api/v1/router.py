from fastapi import APIRouter

from app.api.v1 import auth, feedback, ingredients, me, meta, references, retrieval, scans

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(scans.router)
api_v1_router.include_router(ingredients.router)
api_v1_router.include_router(references.router)
api_v1_router.include_router(retrieval.router)
api_v1_router.include_router(meta.router)
api_v1_router.include_router(me.router)
api_v1_router.include_router(feedback.router)
