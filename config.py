import os
import secrets
from dotenv import load_dotenv

load_dotenv()

class Settings:
    # GitHub
    GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID")
    GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET")
    
    # GitLab
    GITLAB_CLIENT_ID = os.getenv("GITLAB_CLIENT_ID")
    GITLAB_CLIENT_SECRET = os.getenv("GITLAB_CLIENT_SECRET")
    GITLAB_INSTANCE_URL = os.getenv("GITLAB_INSTANCE_URL", "https://gitlab.com")
    
    # App
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)
    BASE_URL = "http://localhost:8000"
    
settings = Settings()