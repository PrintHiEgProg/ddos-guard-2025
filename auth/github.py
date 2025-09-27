from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
import httpx
from config import settings

router = APIRouter()
sessions = {}

async def get_all_github_repos(access_token: str):
    """Получение всех репозиториев GitHub с пагинацией"""
    all_repos = []
    page = 1
    per_page = 100
    
    async with httpx.AsyncClient() as client:
        while True:
            response = await client.get(
                "https://api.github.com/user/repos",
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "per_page": per_page,
                    "page": page,
                    "sort": "updated",
                    "direction": "desc",
                    "affiliation": "owner,collaborator,organization_member"
                }
            )
            
            if response.status_code != 200:
                break
                
            repos = response.json()
            if not repos:
                break
                
            all_repos.extend(repos)
            
            if len(repos) < per_page:
                break
                
            page += 1
    
    return all_repos

@router.get("/auth/github/login")
async def github_login():
    """Перенаправление на GitHub OAuth"""
    github_auth_url = (
        f"https://github.com/login/oauth/authorize"
        f"?client_id={settings.GITHUB_CLIENT_ID}"
        f"&redirect_uri={settings.BASE_URL}/auth/github/callback"  # Используем BASE_URL из config
        f"&scope=repo,user,workflow"
    )
    print(f"🔗 GitHub OAuth URL: {github_auth_url}")
    return RedirectResponse(github_auth_url)

@router.get("/auth/github/callback")
async def github_callback(request: Request, code: str):
    """Обработка callback от GitHub"""
    try:
        print(f"🔧 Получен callback от GitHub с кодом: {code[:10]}...")
        
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                "https://github.com/login/oauth/access_token",
                data={
                    "client_id": settings.GITHUB_CLIENT_ID,
                    "client_secret": settings.GITHUB_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": f"{settings.BASE_URL}/auth/github/callback"  # Тот же URL что и в запросе
                },
                headers={"Accept": "application/json"}
            )
            
        print(f"📤 Token response status: {token_response.status_code}")
        token_data = token_response.json()
        access_token = token_data.get("access_token")
        
        if not access_token:
            error = token_data.get('error_description', 'Unknown error')
            print(f"❌ Failed to get access token: {error}")
            raise HTTPException(status_code=400, detail=f"Failed to get access token: {error}")
        
        print("✅ Access token получен успешно")
        
        async with httpx.AsyncClient() as client:
            user_response = await client.get(
                "https://api.github.com/user",
                headers={"Authorization": f"Bearer {access_token}"}
            )
        
        user_data = user_response.json()
        
        # Получаем ВСЕ репозитории с пагинацией
        repos_data = await get_all_github_repos(access_token)
        
        print(f"📊 Получено {len(repos_data)} репозиториев GitHub для пользователя {user_data['login']}")
        
        session_id = f"github_{user_data['id']}"
        sessions[session_id] = {
            "platform": "github",
            "access_token": access_token,
            "user_data": user_data,
            "repositories": repos_data
        }
        
        response = RedirectResponse(url="/dashboard?platform=github")
        response.set_cookie(key="github_session", value=session_id, httponly=True)
        print("✅ Аутентификация завершена, перенаправляю в dashboard")
        return response
        
    except Exception as e:
        print(f"❌ GitHub authentication failed: {str(e)}")
        raise HTTPException(status_code=400, detail=f"GitHub authentication failed: {str(e)}")

def get_github_user(request: Request):
    session_id = request.cookies.get("github_session")
    return sessions.get(session_id) if session_id else None

github_router = router