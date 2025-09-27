from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
import httpx
from config import settings

router = APIRouter()
sessions = {}

async def get_all_gitlab_projects(access_token: str, instance_url: str):
    """Получение всех проектов GitLab с пагинацией"""
    all_projects = []
    page = 1
    per_page = 100
    
    async with httpx.AsyncClient() as client:
        while True:
            response = await client.get(
                f"{instance_url}/api/v4/projects",
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "per_page": per_page,
                    "page": page,
                    "membership": "true",
                    "order_by": "last_activity_at",
                    "sort": "desc",
                    "simple": "true"
                }
            )
            
            if response.status_code != 200:
                break
                
            projects = response.json()
            if not projects:
                break
                
            all_projects.extend(projects)
            
            if len(projects) < per_page:
                break
                
            page += 1
    
    return all_projects

@router.get("/auth/gitlab/login")
async def gitlab_login():
    """Перенаправление на GitLab OAuth"""
    gitlab_auth_url = (
        f"{settings.GITLAB_INSTANCE_URL}/oauth/authorize"
        f"?client_id={settings.GITLAB_CLIENT_ID}"
        f"&redirect_uri={settings.BASE_URL}/auth/gitlab/callback"
        f"&response_type=code"
        f"&scope=read_api+read_repository+api"
    )
    print(f"🔗 GitLab OAuth URL: {gitlab_auth_url}")
    return RedirectResponse(gitlab_auth_url)

@router.get("/auth/gitlab/callback")
async def gitlab_callback(request: Request, code: str):
    """Обработка callback от GitLab"""
    try:
        print(f"🔧 Получен callback от GitLab с кодом: {code[:10]}...")
        
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                f"{settings.GITLAB_INSTANCE_URL}/oauth/token",
                data={
                    "client_id": settings.GITLAB_CLIENT_ID,
                    "client_secret": settings.GITLAB_CLIENT_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": f"{settings.BASE_URL}/auth/gitlab/callback"
                }
            )
            
        token_data = token_response.json()
        access_token = token_data.get("access_token")
        
        if not access_token:
            raise HTTPException(status_code=400, detail="Failed to get access token")
        
        print("✅ Access token получен успешно")
        
        async with httpx.AsyncClient() as client:
            user_response = await client.get(
                f"{settings.GITLAB_INSTANCE_URL}/api/v4/user",
                headers={"Authorization": f"Bearer {access_token}"}
            )
        
        user_data = user_response.json()
        
        # Получаем ВСЕ проекты с пагинацией
        projects_data = await get_all_gitlab_projects(access_token, settings.GITLAB_INSTANCE_URL)
        
        print(f"📊 Получено {len(projects_data)} проектов GitLab для пользователя {user_data['username']}")
        
        # Логируем названия проектов для отладки
        for project in projects_data[:5]:
            print(f"   - {project['name']} (ID: {project['id']})")
        
        if len(projects_data) > 5:
            print(f"   ... и еще {len(projects_data) - 5} проектов")
        
        session_id = f"gitlab_{user_data['id']}"
        sessions[session_id] = {
            "platform": "gitlab",
            "access_token": access_token,
            "user_data": user_data,
            "repositories": projects_data
        }
        
        response = RedirectResponse(url="/dashboard?platform=gitlab")
        response.set_cookie(key="gitlab_session", value=session_id, httponly=True)
        return response
        
    except Exception as e:
        print(f"❌ GitLab authentication failed: {str(e)}")
        raise HTTPException(status_code=400, detail=f"GitLab authentication failed: {str(e)}")

def get_gitlab_user(request: Request):
    session_id = request.cookies.get("gitlab_session")
    return sessions.get(session_id) if session_id else None

gitlab_router = router