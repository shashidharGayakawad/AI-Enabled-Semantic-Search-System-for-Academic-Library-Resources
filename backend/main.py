from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .routers import ai, auth, bookmarks, history, loans, notifications, resources, search, users

config.validate_for_production()

app = FastAPI(title="Academic Library Semantic Search")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(resources.router)
app.include_router(search.router)
app.include_router(bookmarks.router)
app.include_router(history.router)
app.include_router(ai.router)
app.include_router(loans.router)
app.include_router(notifications.router)


@app.get("/")
def root():
    return {"message": "Academic Library Semantic Search API"}
