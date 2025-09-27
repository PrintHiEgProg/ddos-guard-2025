from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os

# SQLite база
DATABASE_URL = "sqlite:///./tracked_repos.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class TrackedRepository(Base):
    __tablename__ = "tracked_repositories"
    
    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String(20))  # github, gitlab
    repo_full_name = Column(String(300), unique=True, index=True)
    repo_name = Column(String(200))
    target_pipeline = Column(String(50))
    access_token = Column(Text)  # Токен пользователя
    webhook_configured = Column(Boolean, default=False)
    last_commit_hash = Column(String(100))
    last_updated = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

# Создаем таблицы
Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
    
def __repr__(self):
    return f"<TrackedRepository {self.repo_full_name}>"