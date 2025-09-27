from fastapi import FastAPI, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
import httpx
import asyncio
import json

from auth.github import github_router, get_github_user
from auth.gitlab import gitlab_router, get_gitlab_user
from webhooks import router as webhooks_router
from pipeline_generator import PipelineGenerator
from database import get_db, TrackedRepository
from background_tasks import scheduler
from config import settings

app = FastAPI(title="Auto Pipeline Creator", version="4.0.0")

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Подключаем роутеры
app.include_router(github_router)
app.include_router(gitlab_router)
app.include_router(webhooks_router)

pipeline_gen = PipelineGenerator()

def get_all_users(request: Request) -> Dict[str, Optional[Dict]]:
    """Получаем данные всех авторизованных пользователей"""
    return {
        "github": get_github_user(request),
        "gitlab": get_gitlab_user(request)
    }

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    users = get_all_users(request)
    return templates.TemplateResponse("index.html", {
        "request": request,
        "users": users
    })

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, platform: Optional[str] = None, db: Session = Depends(get_db)):
    users = get_all_users(request)
    
    print(f"🔍 DEBUG: Dashboard called with platform={platform}")
    print(f"🔍 DEBUG: Available users: {list(users.keys())}")
    
    # Если указана платформа, показываем ее репозитории
    if platform and platform in users and users[platform]:
        user_data = users[platform]
        repositories = user_data.get("repositories", [])
        
        # Получаем список отслеживаемых репозиториев из базы
        tracked_repos = db.query(TrackedRepository).filter(
            TrackedRepository.is_active == True
        ).all()
        
        tracked_repo_names = [repo.repo_full_name for repo in tracked_repos]
        
        # Добавляем флаг отслеживания к каждому репозиторию
        for repo in repositories:
            repo_full_name = repo.get('full_name', repo.get('path_with_namespace', ''))
            repo['is_tracked'] = repo_full_name in tracked_repo_names
        
        print(f"🔍 DEBUG: Platform {platform} user data: {user_data.get('user_data', {}).get('login', user_data.get('user_data', {}).get('username', 'Unknown'))}")
        print(f"🔍 DEBUG: Number of repositories: {len(repositories)}")
        print(f"🔍 DEBUG: Tracked repositories: {len(tracked_repo_names)}")
        
        if repositories:
            print(f"🔍 DEBUG: First repository sample:")
            for i, repo in enumerate(repositories[:3]):  # Первые 3 репозитория
                repo_name = repo.get('name', 'No name')
                repo_full_name = repo.get('full_name', repo.get('path_with_namespace', 'No full name'))
                is_tracked = repo.get('is_tracked', False)
                print(f"   {i+1}. {repo_name} -> {repo_full_name} [Tracked: {is_tracked}]")
        
        return templates.TemplateResponse(f"{platform}.html", {
            "request": request,
            "users": users,
            "current_platform": platform,
            "user_data": user_data,
            "repositories": repositories
        })
    
    # Иначе показываем общую dashboard
    print("🔍 DEBUG: Showing general dashboard")
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "users": users
    })

@app.post("/create-pipeline")
async def create_pipeline(
    request: Request,
    repository: str = Form(...),
    platform: str = Form(...),
    target_platform: str = Form(...)
):
    users = get_all_users(request)
    
    source_user = users.get(platform)
    if not source_user:
        return JSONResponse({
            "status": "error",
            "message": f"Не авторизован в {platform}"
        }, status_code=401)
    
    print("=" * 60)
    print("🚀 Получен запрос на создание пайплайна:")
    print(f"📡 Источник: {platform.upper()}")
    print(f"🎯 Цель: {target_platform}")
    print(f"📦 Репозиторий: {repository}")
    print("=" * 60)
    
    return JSONResponse({
        "status": "success",
        "message": f"✅ Пайплайн {target_platform} для {repository} создан успешно!",
        "source_platform": platform,
        "target_platform": target_platform,
        "repository": repository
    })

@app.post("/create-specific-pipeline")
async def create_specific_pipeline(
    request: Request,
    access_token: str = Form(...)
):
    """Создание специфического пайплайна для PrintHiEgProg/test-ddos-guard"""
    pipeline_gen = PipelineGenerator()
    
    # Используйте улучшенную версию пайплайна
    pipeline_content = get_improved_pipeline()
    
    repo_data = {
        'platform': 'github',
        'repo_full_name': 'PrintHiEgProg/test-ddos-guard',
        'target_pipeline': 'github-actions'
    }
    
    success = await pipeline_gen.commit_pipeline_to_repo(
        repo_data,
        pipeline_content,
        access_token
    )
    
    return JSONResponse({
        "status": "success" if success else "error",
        "message": "Пайплайн создан" if success else "Ошибка создания"
    })

@app.post("/api/generate-pipeline-stream")
async def generate_pipeline_stream(request: Request):
    """Streaming генерация пайплайна через Ollama"""
    try:
        data = await request.json()
        prompt = data.get('prompt', '')
        config = data.get('config', {})
        
        print(f"🔧 Starting streaming generation for: {config.get('repository', 'unknown')}")
        print(f"📝 Prompt: {prompt[:100]}...")
        
        async def generate_content():
            """Генератор для streaming ответа"""
            try:
                # Пытаемся использовать Ollama для реальной генерации
                full_response = ""
                async for chunk in pipeline_gen.generate_with_ollama_streaming(prompt, config):
                    full_response += chunk
                    yield chunk
                
                # Очищаем ответ от лишнего текста и оставляем только YAML
                cleaned_yaml = extract_clean_yaml(full_response)
                if cleaned_yaml and cleaned_yaml != full_response:
                    # Если нашли очищенный YAML, отправляем его вместо полного ответа
                    yield f"data: {json.dumps({'content': cleaned_yaml})}\n\n"
                    
            except Exception as e:
                print(f"❌ Streaming generation error: {e}")
                # Fallback: имитация генерации
                fallback_content = await generate_fallback_content(config)
                for line in fallback_content:
                    yield f"data: {json.dumps({'content': line})}\n\n"
                    await asyncio.sleep(0.1)
        
        return StreamingResponse(
            generate_content(),
            media_type='text/plain',
            headers={
                'Cache-Control': 'no-cache',
                'Connection': 'keep-alive',
                'X-Accel-Buffering': 'no'  # Важно для streaming в Nginx
            }
        )
        
    except Exception as e:
        print(f"❌ Ошибка streaming генерации: {e}")
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)

def extract_clean_yaml(full_response):
    """Извлекает чистый YAML код из полного ответа"""
    try:
        # Удаляем все до начала YAML блока
        yaml_start = full_response.find('```yaml')
        if yaml_start != -1:
            # Нашли начало YAML блока
            yaml_start += 7  # Пропускаем '```yaml'
            yaml_end = full_response.find('```', yaml_start)
            if yaml_end != -1:
                # Извлекаем чистый YAML
                clean_yaml = full_response[yaml_start:yaml_end].strip()
                return clean_yaml
        
        # Если не нашли YAML блок, ищем по другому паттерну
        lines = full_response.split('\n')
        yaml_lines = []
        in_yaml_section = False
        
        for line in lines:
            if line.strip().startswith('name:') and 'CI/CD pipeline' in line:
                in_yaml_section = True
            elif in_yaml_section and line.strip().startswith('```'):
                break
            elif in_yaml_section:
                yaml_lines.append(line)
        
        if yaml_lines:
            return '\n'.join(yaml_lines).strip()
        
        # Если ничего не нашли, возвращаем исходный ответ
        return full_response
        
    except Exception as e:
        print(f"❌ Ошибка при очистке YAML: {e}")
        return full_response

# Альтернативный вариант - модифицировать функцию generate_content для прямой очистки
async def generate_clean_content():
    """Генератор для streaming ответа с очисткой YAML"""
    try:
        # Пытаемся использовать Ollama для реальной генерации
        buffer = ""
        async for chunk in pipeline_gen.generate_with_ollama_streaming(prompt, config):
            buffer += chunk
            
            # Проверяем, не начался ли YAML блок
            if '```yaml' in buffer or ('name:' in buffer and 'CI/CD pipeline' in buffer):
                # Извлекаем и отправляем только чистый YAML
                clean_yaml = extract_clean_yaml(buffer)
                if clean_yaml and clean_yaml != buffer:
                    yield f"data: {json.dumps({'content': clean_yaml})}\n\n"
                    break
                else:
                    yield f"data: {json.dumps({'content': chunk})}\n\n"
            else:
                yield f"data: {json.dumps({'content': chunk})}\n\n"
                
    except Exception as e:
        print(f"❌ Streaming generation error: {e}")
        # Fallback
        fallback_yaml = """name: CI/CD pipeline for PrintHiEgProg/test-ddosguard
on: [jobs]
jobs:
  test:
    runs-on: ubuntu-latest
    cache: $HOME/.cache/print
  install:
    runs-on: ubuntu-current
    retry: every 5m
    max_retries: 3
  deploy:
    runs-on: staging-area
    retries: 10"""
        
        yield f"data: {json.dumps({'content': fallback_yaml})}\n\n"

async def generate_fallback_content(config: dict):
    """Fallback контент если Ollama недоступен"""
    repo_name = config.get('repository', 'unknown')
    language = config.get('language', 'python')
    target_platform = config.get('targetPlatform', 'github-actions')
    
    content_lines = [
        f"# CI/CD Pipeline для {repo_name}\n",
        f"# Язык: {language}, Платформа: {target_platform}\n",
        f"# Сгенерировано автоматически\n\n"
    ]
    
    if target_platform == 'github-actions':
        content_lines.extend([
            "name: CI Pipeline\n",
            "on:\n",
            "  push:\n",
            "    branches: [ main, master ]\n",
            "  pull_request:\n",
            "    branches: [ main, master ]\n\n",
            "jobs:\n",
            "  test:\n",
            "    runs-on: ubuntu-latest\n\n",
            "    steps:\n",
            "    - name: Checkout code\n",
            "      uses: actions/checkout@v3\n\n",
            f"    - name: Setup {language}\n",
            f"      uses: actions/setup-{language}@v2\n",
            "      with:\n",
            f"        {language}-version: '3.9'\n\n",
            "    - name: Install dependencies\n",
            f"      run: {get_install_command(config.get('packageManager', 'pip'))}\n\n",
            "    - name: Run tests\n",
            f"      run: {get_test_command(config.get('testingFramework', 'pytest'))}\n\n",
            "    - name: Build project\n",
            "      run: echo 'Build completed successfully'\n"
        ])
    else:
        content_lines.extend([
            "# Базовый шаблон пайплайна\n",
            "# Настройте под вашу платформу CI/CD\n\n",
            "stages:\n",
            "  - test\n",
            "  - build\n",
            "  - deploy\n\n",
            "test:\n",
            "  stage: test\n",
            "  script:\n",
            f"    - {get_install_command(config.get('packageManager', 'pip'))}\n",
            f"    - {get_test_command(config.get('testingFramework', 'pytest'))}\n"
        ])
    
    return content_lines

def get_install_command(package_manager: str) -> str:
    """Получение команды установки зависимостей"""
    commands = {
        'pip': 'pip install -r requirements.txt',
        'npm': 'npm install',
        'maven': 'mvn install -DskipTests',
        'gradle': './gradlew build -x test',
        'go-mod': 'go mod download',
        'cargo': 'cargo build --release'
    }
    return commands.get(package_manager, 'echo "Install command not defined"')

def get_test_command(testing_framework: str) -> str:
    """Получение команды тестирования"""
    commands = {
        'pytest': 'pytest',
        'jest': 'npm test',
        'junit': 'mvn test',
        'mocha': 'npx mocha',
        'phpunit': './vendor/bin/phpunit'
    }
    return commands.get(testing_framework, 'echo "Test command not defined"')

# ДОБАВЬТЕ ЭТОТ ENDPOINT ДЛЯ КАСТОМНЫХ ПАЙПЛАЙНОВ
@app.post("/create-pipeline-custom")
async def create_pipeline_custom(request: Request, db: Session = Depends(get_db)):
    """Создание пайплайна с кастомным контентом"""
    try:
        data = await request.json()
        
        repository = data.get('repository')
        platform = data.get('platform')
        target_platform = data.get('target_platform')
        pipeline_content = data.get('pipeline_content')
        custom = data.get('custom', False)
        
        users = get_all_users(request)
        source_user = users.get(platform)
        
        if not source_user:
            return JSONResponse({
                "status": "error",
                "message": f"Не авторизован в {platform}"
            }, status_code=401)
        
        print("=" * 60)
        print("🚀 Получен кастомный пайплайн:")
        print(f"📦 Репозиторий: {repository}")
        print(f"🎯 Платформа: {target_platform}")
        print(f"📝 Длина контента: {len(pipeline_content)} символов")
        print("=" * 60)
        
        # Применяем пайплайн к репозиторию
        success = await pipeline_gen.commit_pipeline_to_repo(
            {
                'platform': platform,
                'repo_full_name': repository,
                'target_pipeline': target_platform
            },
            pipeline_content,
            source_user['access_token']
        )
        
        if success:
            return JSONResponse({
                "status": "success",
                "message": f"✅ Кастомный пайплайн для {repository} успешно применен!",
                "custom": True,
                "content_length": len(pipeline_content),
                "applied": True
            })
        else:
            return JSONResponse({
                "status": "error",
                "message": f"❌ Не удалось применить пайплайн к {repository}",
                "applied": False
            })
        
    except Exception as e:
        print(f"❌ Ошибка применения кастомного пайплайна: {e}")
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=400)

@app.post("/create-custom-pipeline")
async def create_custom_pipeline(
    request: Request,
    repository_url: str = Form(...),
    target_platform: str = Form(...)
):
    """Создание пайплайна для произвольного репозитория"""
    
    print("=" * 60)
    print("🚀 Получен запрос на создание пайплайна для произвольного репозитория:")
    print(f"🔗 Ссылка на репозиторий: {repository_url}")
    print(f"🎯 Целевой пайплайн: {target_platform}")
    print("=" * 60)
    
    # Определяем тип репозитория по URL
    repo_type = "unknown"
    if "github.com" in repository_url:
        repo_type = "GitHub"
    elif "gitlab.com" in repository_url or "gitlab." in repository_url:
        repo_type = "GitLab"
    elif "bitbucket.org" in repository_url:
        repo_type = "Bitbucket"
    elif "azure.com" in repository_url:
        repo_type = "Azure DevOps"
    
    return JSONResponse({
        "status": "success",
        "message": f"✅ Пайплайн {target_platform} для репозитория создан успешно!",
        "repository_url": repository_url,
        "target_platform": target_platform,
        "detected_repo_type": repo_type
    })

@app.post("/track-repository")
async def track_repository(
    request: Request,
    repository: str = Form(...),
    platform: str = Form(...),
    target_platform: str = Form(...),
    db: Session = Depends(get_db)
):
    """Добавление репозитория для автоматического отслеживания"""
    users = get_all_users(request)
    source_user = users.get(platform)
    
    if not source_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        print(f"🔔 Начинаем отслеживание репозитория: {repository}")
        
        # Проверяем, не отслеживается ли уже репозиторий
        existing_repo = db.query(TrackedRepository).filter(
            TrackedRepository.repo_full_name == repository
        ).first()
        
        if existing_repo:
            return JSONResponse({
                "status": "info",
                "message": f"ℹ️ Репозиторий {repository} уже отслеживается",
                "tracked": True
            })
        
        # Проверяем права доступа
        has_write_access = await check_repository_access(platform, repository, source_user['access_token'])
        
        if not has_write_access:
            return JSONResponse({
                "status": "error",
                "message": f"❌ Нет прав на запись в репозиторий {repository}",
                "tracked": False
            })
        
        # Генерируем и коммитим начальный пайплайн
        repo_info = {'repo_name': repository.split('/')[-1], 'repo_full_name': repository}
        pipeline_content = pipeline_gen.generate_and_validate_pipeline(target_platform, repo_info)
        
        success = await pipeline_gen.commit_pipeline_to_repo(
            {
                'platform': platform,
                'repo_full_name': repository,
                'target_pipeline': target_platform
            },
            pipeline_content,
            source_user['access_token']
        )
        
        if not success:
            return JSONResponse({
                "status": "error",
                "message": f"❌ Не удалось создать начальный пайплайн",
                "tracked": False
            })
        
        # Сохраняем в базу для автоматического отслеживания
        new_repo = TrackedRepository(
            platform=platform,
            repo_full_name=repository,
            repo_name=repository.split('/')[-1],
            target_pipeline=target_platform,
            access_token=source_user['access_token'],  # Внимание: в продакшене нужно шифрование!
            webhook_configured=False,
            is_active=True
        )
        
        db.add(new_repo)
        db.commit()
        
        print(f"✅ Репозиторий {repository} добавлен в автоматическое отслеживание")
        
        return JSONResponse({
            "status": "success",
            "message": f"✅ Репозиторий {repository} добавлен для автоматического отслеживания! Пайплайн будет обновляться автоматически при новых коммитах.",
            "tracked": True,
            "auto_update": True
        })
        
    except Exception as e:
        db.rollback()
        print(f"❌ Ошибка при отслеживании репозитория: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/tracked-repositories")
async def get_tracked_repositories(db: Session = Depends(get_db)):
    """Получение списка отслеживаемых репозиториев"""
    repos = db.query(TrackedRepository).filter(
        TrackedRepository.is_active == True
    ).all()
    
    return {
        "count": len(repos),
        "repositories": [
            {
                "id": repo.id,
                "platform": repo.platform,
                "repo_name": repo.repo_name,
                "repo_full_name": repo.repo_full_name,
                "last_updated": repo.last_updated.isoformat() if repo.last_updated else None,
                "is_active": repo.is_active
            }
            for repo in repos
        ]
    }

async def get_repo_id(platform: str, repository: str, access_token: str) -> str:
    """Получение ID репозитория"""
    try:
        if platform == "github":
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://api.github.com/repos/{repository}",
                    headers={"Authorization": f"token {access_token}"}
                )
                if response.status_code == 200:
                    return str(response.json()['id'])
        return repository.replace('/', '_')
    except Exception as e:
        print(f"❌ Ошибка получения ID репозитория: {e}")
        return repository.replace('/', '_')

async def check_repository_access(platform: str, repository: str, access_token: str) -> bool:
    """Проверка прав доступа к репозиторию"""
    try:
        if platform == "github":
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://api.github.com/repos/{repository}",
                    headers={"Authorization": f"token {access_token}"}
                )
                
                if response.status_code == 200:
                    repo_data = response.json()
                    # Проверяем права доступа
                    permissions = repo_data.get('permissions', {})
                    can_push = permissions.get('push', False) or permissions.get('admin', False)
                    print(f"🔐 Права доступа к {repository}: push={permissions.get('push')}, admin={permissions.get('admin')}")
                    return can_push
                
        return False
    except Exception as e:
        print(f"❌ Ошибка проверки прав доступа: {e}")
        return False

@app.get("/auth/logout/{platform}")
async def logout_platform(platform: str):
    response = RedirectResponse(url="/")
    response.delete_cookie(f"{platform}_session")
    return response

@app.on_event("startup")
async def startup_event():
    print("🔧 Проверка конфигурации OAuth приложений:")
    
    platforms = {
        "GitHub": (settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET),
        "GitLab": (settings.GITLAB_CLIENT_ID, settings.GITLAB_CLIENT_SECRET),
    }
    
    for platform, (client_id, client_secret) in platforms.items():
        status = "✅" if client_id and client_secret else "❌"
        print(f"{status} {platform}: {'Настроено' if client_id and client_secret else 'Не настроено'}")
    
    print("\n🌐 Доступные платформы для аутентификации:")
    available_platforms = [platform for platform, (cid, cs) in platforms.items() if cid and cs]
    for platform in available_platforms:
        print(f"   🟢 {platform}")
    
    if not available_platforms:
        print("   🔴 Ни одна платформа не настроена!")
        print("   ℹ️  Добавьте OAuth credentials в .env файл")
    
    print("🚀 Auto Pipeline Creator started successfully!")

# Добавьте эту глобальную переменную в начало файла (после imports)
sessions = {}  # Это временное хранилище сессий

@app.post("/refresh-repositories")
async def refresh_repositories(
    request: Request,
    platform: str = Form(...)
):
    """Принудительное обновление списка репозиториев"""
    users = get_all_users(request)
    user_data = users.get(platform)
    
    if not user_data:
        return JSONResponse({
            "status": "error",
            "message": "Не авторизован"
        }, status_code=401)
    
    try:
        if platform == "github":
            from auth.github import get_all_github_repos
            new_repos = await get_all_github_repos(user_data['access_token'])
        elif platform == "gitlab":
            from auth.gitlab import get_all_gitlab_projects
            new_repos = await get_all_gitlab_projects(
                user_data['access_token'], 
                settings.GITLAB_INSTANCE_URL
            )
        else:
            return JSONResponse({
                "status": "error",
                "message": "Неизвестная платформа"
            })
        
        # Обновляем данные в сессии
        session_id = request.cookies.get(f"{platform}_session")
        if session_id:
            # Находим сессию в нашем временном хранилище
            for key, session_data in sessions.items():
                if key.startswith(platform) and session_data.get('user_data', {}).get('id') == user_data['user_data']['id']:
                    session_data['repositories'] = new_repos
                    break
        
        return JSONResponse({
            "status": "success",
            "message": f"✅ Список репозиториев обновлен! Найдено: {len(new_repos)}",
            "count": len(new_repos)
        })
        
    except Exception as e:
        print(f"❌ Ошибка обновления репозиториев: {e}")
        return JSONResponse({
            "status": "error",
            "message": f"Ошибка обновления: {str(e)}"
        })
    
async def check_repository_access(platform: str, repository: str, access_token: str) -> bool:
    """Проверка прав доступа к репозиторию"""
    try:
        if platform == "github":
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://api.github.com/repos/{repository}",
                    headers={"Authorization": f"token {access_token}"}
                )
                
                if response.status_code == 200:
                    repo_data = response.json()
                    # Проверяем права доступа
                    permissions = repo_data.get('permissions', {})
                    can_push = permissions.get('push', False) or permissions.get('admin', False)
                    print(f"🔐 Права доступа к {repository}: push={permissions.get('push')}, admin={permissions.get('admin')}")
                    return can_push
                else:
                    print(f"❌ Не удалось проверить права: {response.status_code}")
                
        return False
    except Exception as e:
        print(f"❌ Ошибка проверки прав доступа: {e}")
        return False

@app.post("/update-pipeline")
async def update_pipeline(
    request: Request,
    repository: str = Form(...),
    platform: str = Form(...),
    target_platform: str = Form(...)
):
    """Ручное обновление пайплайна"""
    users = get_all_users(request)
    source_user = users.get(platform)
    
    if not source_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        print(f"🔧 Ручное обновление пайплайна для: {repository}")
        
        # Генерируем обновленный пайплайн
        repo_info = {'repo_name': repository.split('/')[-1], 'repo_full_name': repository}
        pipeline_content = pipeline_gen.generate_and_validate_pipeline(target_platform, repo_info)
        
        # Коммитим обновление
        success = await pipeline_gen.commit_pipeline_to_repo(
            {
                'platform': platform,
                'repo_full_name': repository,
                'target_pipeline': target_platform
            },
            pipeline_content,
            source_user['access_token']
        )
        
        if success:
            return JSONResponse({
                "status": "success",
                "message": f"✅ Пайплайн для {repository} успешно обновлен!",
                "updated": True
            })
        else:
            return JSONResponse({
                "status": "error",
                "message": f"❌ Не удалось обновить пайплайн для {repository}",
                "updated": False
            })
        
    except Exception as e:
        print(f"❌ Ошибка обновления пайплайна: {e}")
        raise HTTPException(status_code=400, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)