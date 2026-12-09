from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import Base, SessionLocal, engine

import app.models 
from app.routers import auth, interactions, posts, topics  
from app.seed import seed_topics


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create any missing table from models.py. Existing tables are untouched.
    Base.metadata.create_all(bind=engine)
    # Insert Politics, Health, Sport and Tech if they are missing.
    with SessionLocal() as db:
        seed_topics(db)
    yield


app = FastAPI(
    title="Piazza",
    description="A discussion platform: registered users publish posts by topic, react and comment. "
                "Expired posts stay readable but accept no further interactions.", 
    lifespan=lifespan,
)

# The "/auth", "/posts" and "/topics" prefixes are set inside each router file.
app.include_router(auth.router)
app.include_router(topics.router) 
app.include_router(posts.router) 
app.include_router(interactions.router)


# Public liveness check, also used later by Docker and GKE.
@app.get("/health", summary="Check application health") 
def health():
    """Public. Returns {"status": "ok"} while the app is running."""
    return {"status": "ok"}