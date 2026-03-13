from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import router
from app.config import ROOT_DIR, get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.mount('/static', StaticFiles(directory=str(ROOT_DIR / 'static')), name='static')
app.include_router(router)
