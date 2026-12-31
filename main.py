from contextlib import asynccontextmanager

from fastapi import FastAPI

from database import Base, engine
from routers import applications, auth


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create database tables on startup if they do not already exist."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Job Application Tracker API",
    description="Track your personal job search applications, statuses, notes, and statistics.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(applications.router)


@app.get("/", tags=["Health"], summary="API health and docs pointer")
def root() -> dict[str, str]:
    """Simple health check endpoint."""
    return {"message": "Job Application Tracker API is running", "docs": "/docs"}
