import os
import secrets
import string
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl
from sqlalchemy import DateTime, Integer, String, Text, create_engine, func, text, update
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6


def build_db_url():
    """Use DATABASE_URL if set (handy locally), otherwise build from DB_* variables.

    URL.create() escapes special characters, which matters because
    RDS-generated passwords often contain them.
    """
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit
    return URL.create(
        "postgresql+psycopg2",
        username=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "urlshortener"),
    )


engine = create_engine(build_db_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Link(Base):
    __tablename__ = "links"

    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def init_db(retries: int = 10, delay: float = 3.0):
    """Create tables, retrying while the database is still starting up."""
    for attempt in range(1, retries + 1):
        try:
            Base.metadata.create_all(engine)
            return
        except OperationalError:
            if attempt == retries:
                raise
            time.sleep(delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="URL Shortener", lifespan=lifespan)


def get_db():
    with SessionLocal() as session:
        yield session


class ShortenRequest(BaseModel):
    url: HttpUrl


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


# Liveness check for the load balancer: deliberately does NOT touch the
# database, so a short DB hiccup doesn't make the ALB kill healthy tasks.
@app.get("/health")
def health():
    return {"status": "ok"}


# Readiness check: confirms the app can actually reach the database.
@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ok"}


@app.post("/shorten", status_code=201)
def shorten(body: ShortenRequest, request: Request, db: Session = Depends(get_db)):
    url = str(body.url)
    for _ in range(5):  # retry on the (unlikely) code collision
        code = new_code()
        db.add(Link(code=code, url=url))
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
    else:
        raise HTTPException(status_code=500, detail="could not generate a unique code")
    return {
        "code": code,
        "short_url": f"{str(request.base_url).rstrip('/')}/{code}",
        "url": url,
    }


# Defined last so it never shadows /health, /shorten or the docs routes.
@app.get("/{code}")
def redirect(code: str, db: Session = Depends(get_db)):
    link = db.get(Link, code)
    if link is None:
        raise HTTPException(status_code=404, detail="short code not found")
    db.execute(update(Link).where(Link.code == code).values(clicks=Link.clicks + 1))
    db.commit()
    return RedirectResponse(link.url, status_code=302)