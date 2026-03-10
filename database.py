from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, scoped_session, sessionmaker

from config import DATABASE_URL

Base = declarative_base()

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)

SessionLocal = scoped_session(sessionmaker(autocommit=False, autoflush=False, bind=engine))


@contextmanager
def get_session():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


import os

def init_db():
    import models  # Ensure SQLAlchemy models are imported before create_all
    
    # Si on utilise SQLite, on s'assure que le dossier parent existe
    if "sqlite" in engine.url.drivername:
        # Récupère le chemin du fichier à partir de l'URL (ex: instance/sga.db)
        db_path = engine.url.database
        if db_path:
            db_dir = os.path.dirname(db_path)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir, exist_ok=True)
                print(f"Dossier {db_dir} créé.")

    Base.metadata.create_all(bind=engine)
