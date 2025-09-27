from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import json

Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String(20))  # github, gitlab
    platform_user_id = Column(String(100))
    username = Column(String(100))
    access_token = Column(String(500))
    email = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)

class TrackedRepository(Base):
    __tablename__ = "tracked_repositories"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)
    platform = Column(String(20))
    repo_name = Column(String(200))
    repo_full_name = Column(String(300))
    repo_url = Column(String(500))
    repo_id = Column(String(100))
    webhook_id = Column(String(100))  # ID вебхука на платформе
    is_active = Column(Boolean, default=True)
    target_pipeline = Column(String(50))  # github-actions, gitlab-ci, etc.
    pipeline_config = Column(JSON)  # Конфигурация пайплайна
    last_commit_hash = Column(String(100))
    last_processed = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

class PipelineRun(Base):
    __tablename__ = "pipeline_runs"
    
    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, index=True)
    commit_hash = Column(String(100))
    commit_message = Column(Text)
    commit_author = Column(String(100))
    pipeline_type = Column(String(50))
    status = Column(String(20))  # pending, success, failure
    logs = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)