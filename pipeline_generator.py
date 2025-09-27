import httpx
from datetime import datetime
import base64
import json
import asyncio
from database import SessionLocal, TrackedRepository
from ai_response_parser import AIResponseParser

class PipelineGenerator:
    def __init__(self):
        self.pipeline_templates = {
            "github-actions": self.generate_github_actions,
            "gitlab-ci": self.generate_gitlab_ci,
            "jenkins": self.generate_jenkinsfile,
            "azure-devops": self.generate_azure_pipelines,
            "circleci": self.generate_circleci,
            "travis-ci": self.generate_travis_ci,
            "gitlab-ci-advanced": self.generate_gitlab_ci_advanced,
            "github-actions-matrix": self.generate_github_actions_matrix
        }
        self.ollama_base_url = "http://localhost:11434"  # URL по умолчанию для Ollama
        self.ai_parser = AIResponseParser() 

    async def generate_with_ollama_streaming(self, prompt: str, context: dict):
        """Streaming генерация через Ollama с автоматическим извлечением блоков кода"""
        try:
            full_prompt = f"""
            Ты эксперт по CI/CD пайплайнам. {prompt}
            
            Контекст:
            - Репозиторий: {context.get('repository', 'unknown')}
            - Платформа: {context.get('targetPlatform', 'unknown')}
            - Язык: {context.get('language', 'Python')}
            - Шаблон: {context.get('template', 'basic')}
            
            ВАЖНО: Возвращай ТОЛЬКО код конфигурационного файла внутри ``` ``` блоков.
            Не добавляй пояснения, мысли или другие тексты вне блоков кода.
            
            Пример правильного формата:
            ```yaml
            name: CI Pipeline
            on: [push]
            jobs:
              test:
                runs-on: ubuntu-latest
            ```
            """
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.ollama_base_url}/api/generate",
                    json={
                        "model": "deepseek-r1:1.5b",
                        "prompt": full_prompt,
                        "stream": True,
                        "options": {
                            "temperature": 0.3,
                            "top_p": 0.9,
                            "max_tokens": 2000
                        }
                    },
                    timeout=30.0
                )
                
                full_response = ""
                
                async for line in response.aiter_lines():
                    if line.strip():
                        try:
                            data = json.loads(line)
                            if 'response' in data:
                                chunk_content = data['response']
                                full_response += chunk_content
                                
                                # Отправляем chunk как есть для streaming
                                yield f"data: {json.dumps({'content': chunk_content})}\n\n"
                                
                        except json.JSONDecodeError:
                            continue
                
                # После завершения streaming извлекаем и отправляем чистый код
                clean_code = self.ai_parser.extract_code_blocks(full_response)
                if clean_code and clean_code != full_response:
                    yield f"data: {json.dumps({'content': '\n\n# 🔧 ОЧИЩЕННЫЙ КОД:\n' + clean_code})}\n\n"
                            
        except Exception as e:
            error_content = f"# Ошибка подключения к AI: {str(e)}\n# Используется базовый шаблон...\n"
            yield f"data: {json.dumps({'content': error_content})}\n\n"
            
            fallback_steps = self._get_fallback_pipeline_steps(context)
            for step in fallback_steps:
                yield f"data: {json.dumps({'content': step})}\n\n"
                await asyncio.sleep(0.05)

    async def generate_with_ollama(self, prompt: str, context: dict) -> str:
        """Генерация контента с помощью Ollama с автоматическим извлечением кода"""
        try:
            async with httpx.AsyncClient() as client:
                full_prompt = f"""
                Ты эксперт по CI/CD пайплайнам. Сгенерируй рабочий конфигурационный файл на основе следующего запроса:
                
                Контекст:
                - Репозиторий: {context.get('repo_name', 'unknown')}
                - Платформа: {context.get('platform', 'unknown')}
                - Язык программирования: {context.get('language', 'Python')}
                - Фреймворки: {context.get('frameworks', [])}
                
                Запрос: {prompt}
                
                ВАЖНО: Верни ТОЛЬКО код конфигурационного файла внутри ``` ``` блоков.
                Не добавляй пояснения, мысли <think> или другие тексты вне блоков кода.
                """
                
                response = await client.post(
                    f"{self.ollama_base_url}/api/generate",
                    json={
                        "model": "deepseek-r1:1.5b",
                        "prompt": full_prompt,
                        "stream": False,
                        "options": {
                            "temperature": 0.3,
                            "top_p": 0.9,
                            "max_tokens": 2000
                        }
                    },
                    timeout=1000.0
                )
                
                if response.status_code == 200:
                    result = response.json()
                    ai_response = result.get("response", "").strip()
                    
                    # Извлекаем только код из блоков ```
                    clean_code = self.ai_parser.extract_code_blocks(ai_response)
                    return clean_code if clean_code else ai_response
                else:
                    print(f"❌ Ошибка Ollama API: {response.status_code}")
                    return await self.get_fallback_pipeline(context)
                    
        except Exception as e:
            print(f"❌ Ошибка генерации через Ollama: {e}")
            return await self.get_fallback_pipeline(context)
    
    async def get_fallback_pipeline(self, context: dict) -> str:
        """Резервный пайплайн при ошибке генерации"""
        repo_name = context.get('repo_name', 'repository')
        platform = context.get('platform', 'github-actions')
        
        fallbacks = {
            "github-actions": f"""name: CI Pipeline
on: [push, pull_request]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.9'
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Run tests
        run: pytest""",
            
            "gitlab-ci": f"""image: python:3.9
stages:
  - test
test:
  stage: test
  script:
    - pip install -r requirements.txt
    - pytest""",
            
            "jenkins": f"""pipeline {{
    agent any
    stages {{
        stage('Build') {{
            steps {{
                echo 'Building {repo_name}'
            }}
        }}
    }}
}}""",
            
            "azure-devops": f"""trigger:
- main
pool:
  vmImage: 'ubuntu-latest'
steps:
- script: echo 'Building {repo_name}'"""
        }
        
        return fallbacks.get(platform, fallbacks["github-actions"])

    async def generate_github_actions(self, repo_info: dict) -> str:
        """Генерация GitHub Actions workflow с помощью Ollama"""
        prompt = f"""
        Сгенерируй GitHub Actions workflow для проекта {repo_info.get('repo_name', 'unknown')}.
        Основные требования:
        - Автоматический запуск на push и pull request в ветки main/master
        - Кэширование зависимостей для ускорения сборки
        - Многоступенчатый пайплайн (тестирование, сборка, деплой)
        - Обработка ошибок и артефакты
        - Используй актуальные версии actions/setup-python@v4 и actions/checkout@v3
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "github-actions",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_gitlab_ci(self, repo_info: dict) -> str:
        """Генерация GitLab CI configuration с помощью Ollama"""
        prompt = f"""
        Сгенерируй .gitlab-ci.yml для проекта {repo_info.get('repo_name', 'unknown')}.
        Основные требования:
        - Многостадийный пайплайн (test, build, deploy)
        - Кэширование для ускорения сборок
        - Артефакты для тестовых отчетов
        - Раздельные окружения для staging и production
        - Автоматический деплой при мердж реквесте в main
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "gitlab-ci",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_jenkinsfile(self, repo_info: dict) -> str:
        """Генерация Jenkinsfile с помощью Ollama"""
        prompt = f"""
        Сгенерируй Jenkinsfile для проекта {repo_info.get('repo_name', 'unknown')} используя Declarative Pipeline syntax.
        Основные требования:
        - Пайплайн с этапами Build, Test, Deploy
        - Параллельное выполнение тестов где возможно
        - Обработка ошибок и уведомления
        - Параметры для ручного запуска деплоя
        - Интеграция с системой контроля версий
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "jenkins",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_azure_pipelines(self, repo_info: dict) -> str:
        """Генерация Azure Pipelines configuration с помощью Ollama"""
        prompt = f"""
        Сгенерируй azure-pipelines.yml для проекта {repo_info.get('repo_name', 'unknown')}.
        Основные требования:
        - Триггер на изменения в main ветке
        - Многоступенчатый пайплайн с этапами сборки, тестирования, деплоя
        - Переменные окружения для разных стадий
        - Кэширование NuGet/pip пакетов
        - Условное выполнение этапов
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "azure-devops",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_circleci(self, repo_info: dict) -> str:
        """Генерация CircleCI configuration с помощью Ollama"""
        prompt = f"""
        Сгенерируй .circleci/config.yml для проекта {repo_info.get('repo_name', 'unknown')} версии 2.1.
        Основные требования:
        - Workflow с несколькими jobs
        - Кэширование зависимостей
        - Артефакты сборки
        - Мatrix сборки для разных версий Python
        - Автоматический деплой после успешной сборки
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "circleci",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_travis_ci(self, repo_info: dict) -> str:
        """Генерация Travis CI configuration с помощью Ollama"""
        prompt = f"""
        Сгенерируй .travis.yml для проекта {repo_info.get('repo_name', 'unknown')}.
        Основные требования:
        - Поддержка Python проекта
        - Кэширование pip пакетов
        - Уведомления о статусе сборки
        - Развертывание после успешной сборки
        - Тестирование на нескольких версиях Python
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "travis-ci",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_gitlab_ci_advanced(self, repo_info: dict) -> str:
        """Генерация расширенного GitLab CI с помощью Ollama"""
        prompt = f"""
        Сгенерируй продвинутый .gitlab-ci.yml для проекта {repo_info.get('repo_name', 'unknown')}.
        Расширенные возможности:
        - Многостадийный пайплайн с код ревью, security scanning, performance testing
        - Динамические окружения для feature веток
        - Правила для ручного подтверждения деплоя
        - Интеграция с контейнерами Docker
        - Мониторинг и метрики качества кода
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "gitlab-ci-advanced",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_github_actions_matrix(self, repo_info: dict) -> str:
        """Генерация GitHub Actions с матрицей тестирования с помощью Ollama"""
        prompt = f"""
        Сгенерируй GitHub Actions workflow с матрицей тестирования для проекта {repo_info.get('repo_name', 'unknown')}.
        Особенности:
        - Матрица для тестирования на разных версиях Python (3.8, 3.9, 3.10)
        - Матрица для разных ОС (ubuntu-latest, windows-latest, macos-latest)
        - Параллельное выполнение тестов
        - Кэширование зависимостей для каждой конфигурации
        - Объединение результатов тестирования
        """
        
        context = {
            "repo_name": repo_info.get('repo_name', 'unknown'),
            "platform": "github-actions-matrix",
            "language": repo_info.get('language', 'Python'),
            "frameworks": repo_info.get('frameworks', [])
        }
        
        return await self.generate_with_ollama(prompt, context)

    async def generate_pipeline(self, pipeline_type: str, repo_info: dict) -> str:
        """Генерация пайплайна по типу с помощью Ollama"""
        if pipeline_type in self.pipeline_templates:
            return await self.pipeline_templates[pipeline_type](repo_info)
        else:
            # Fallback - базовый пайплайн через Ollama
            prompt = f"""
            Сгенерируй базовый CI/CD пайплайн типа {pipeline_type} для проекта {repo_info.get('repo_name', 'unknown')}.
            Основные этапы: установка зависимостей, тестирование, сборка.
            """
            
            context = {
                "repo_name": repo_info.get('repo_name', 'unknown'),
                "platform": pipeline_type,
                "language": repo_info.get('language', 'Python'),
                "frameworks": repo_info.get('frameworks', [])
            }
            
            return await self.generate_with_ollama(prompt, context)

    async def generate_and_validate_pipeline(self, pipeline_type: str, repo_info: dict) -> str:
        """Генерация и валидация пайплайна"""
        pipeline_content = await self.generate_pipeline(pipeline_type, repo_info)
        
        print("🔍 Проверка сгенерированного пайплайна:")
        print("=" * 50)
        print(pipeline_content)
        print("=" * 50)
        print(f"📏 Длина контента: {len(pipeline_content)} символов")
        
        # Проверяем кодировку и базовую валидность
        try:
            pipeline_content.encode('utf-8')
            print("✅ Кодировка UTF-8 валидна")
            
            # Базовая проверка содержания
            if len(pipeline_content.strip()) < 50:
                print("⚠️  Пайплайн слишком короткий, используем fallback")
                pipeline_content = await self.get_fallback_pipeline({
                    "repo_name": repo_info.get('repo_name', 'project'),
                    "platform": pipeline_type
                })
                
        except UnicodeEncodeError as e:
            print(f"❌ Ошибка кодировки: {e}")
            pipeline_content = await self.get_fallback_pipeline({
                "repo_name": repo_info.get('repo_name', 'project'),
                "platform": pipeline_type
            })
        
        return pipeline_content

    def create_simple_pipeline(self, repo_info: dict) -> str:
        """Создание простого валидного пайплайна (синхронная версия для обратной совместимости)"""
        repo_name = repo_info.get('repo_name', 'project')
        return f"""name: CI Pipeline

on: [push, pull_request]

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3
    - name: Run build
      run: |
        echo "Building {repo_name}"
        echo "This is a simple CI pipeline"
"""

    async def commit_pipeline_to_repo(self, repo: dict, pipeline_content: str, access_token: str):
        """Коммит пайплайна в репозиторий"""
        try:
            if repo['platform'] == 'github':
                return await self.commit_to_github(repo, pipeline_content, access_token)
            elif repo['platform'] == 'gitlab':
                return await self.commit_to_gitlab(repo, pipeline_content, access_token)
            else:
                print(f"Platform {repo['platform']} not supported for auto-commit")
                return False
        except Exception as e:
            print(f"Error committing pipeline: {e}")
            return False

    async def commit_to_github(self, repo: dict, content: str, access_token: str):
        """Коммит в GitHub репозиторий"""
        try:
            async with httpx.AsyncClient() as client:
                # Сначала проверяем, существует ли ветка main/master
                branches_response = await client.get(
                    f"https://api.github.com/repos/{repo['repo_full_name']}/branches",
                    headers={"Authorization": f"token {access_token}"}
                )
                
                if branches_response.status_code != 200:
                    print(f"❌ Не удалось получить ветки: {branches_response.status_code}")
                    return False
                
                branches = branches_response.json()
                default_branch = "main"
                
                # Ищем основную ветку
                for branch in branches:
                    if branch['name'] in ['main', 'master']:
                        default_branch = branch['name']
                        break
                
                filename = ".github/workflows/pipeline.yml"
                
                # Проверяем существование файла
                check_response = await client.get(
                    f"https://api.github.com/repos/{repo['repo_full_name']}/contents/{filename}",
                    headers={"Authorization": f"token {access_token}"},
                    params={"ref": default_branch}
                )
                
                # Правильное base64 кодирование
                content_bytes = content.encode('utf-8')
                content_base64 = base64.b64encode(content_bytes).decode('utf-8')
                
                data = {
                    "message": f"🤖 Auto-generated CI/CD pipeline by Pipeline Creator",
                    "content": content_base64,
                    "branch": default_branch
                }
                
                if check_response.status_code == 200:
                    # Файл существует, обновляем
                    existing_file = check_response.json()
                    data["sha"] = existing_file["sha"]
                    print("📝 Обновляем существующий файл пайплайна")
                else:
                    print("📝 Создаем новый файл пайплайна")
                
                response = await client.put(
                    f"https://api.github.com/repos/{repo['repo_full_name']}/contents/{filename}",
                    headers={
                        "Authorization": f"token {access_token}",
                        "Accept": "application/vnd.github.v3+json",
                        "X-GitHub-Api-Version": "2022-11-28"
                    },
                    json=data
                )
                
                print(f"📤 Ответ GitHub API: {response.status_code}")
                
                if response.status_code in [200, 201]:
                    result = response.json()
                    print(f"✅ Пайплайн успешно создан: {result.get('content', {}).get('html_url', 'URL не доступен')}")
                    return True
                else:
                    error_data = response.json()
                    print(f"❌ Ошибка GitHub API: {error_data}")
                    return False
                    
        except Exception as e:
            print(f"❌ Ошибка коммита в GitHub: {e}")
            return False

    async def commit_to_gitlab(self, repo: dict, content: str, access_token: str):
        """Коммит в GitLab репозиторий"""
        try:
            async with httpx.AsyncClient() as client:
                files = {
                    "github-actions": ".github/workflows/pipeline.yml",
                    "gitlab-ci": ".gitlab-ci.yml",
                    "jenkins": "Jenkinsfile", 
                    "azure-devops": "azure-pipelines.yml",
                    "circleci": ".circleci/config.yml",
                    "travis-ci": ".travis.yml",
                    "gitlab-ci-advanced": ".gitlab-ci.yml",
                    "github-actions-matrix": ".github/workflows/ci.yml"
                }
                
                filename = files.get(repo['target_pipeline'], "pipeline.yml")
                
                # GitLab использует plain text
                response = await client.post(
                    f"https://gitlab.com/api/v4/projects/{repo['repo_id']}/repository/files/{filename}",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={
                        "branch": "main",
                        "content": content,
                        "commit_message": f"🤖 Auto-generated CI/CD pipeline by Pipeline Creator"
                    }
                )
                
                return response.status_code in [200, 201]
        except Exception as e:
            print(f"GitLab commit error: {e}")
            return False

    async def auto_update_pipeline(self, repo_full_name: str):
      """Автоматическое обновление пайплайна для репозитория"""
      try:
          db = SessionLocal()
          repo = db.query(TrackedRepository).filter(
              TrackedRepository.repo_full_name == repo_full_name,
              TrackedRepository.is_active == True
          ).first()
          
          if not repo:
              print(f"❌ Репозиторий {repo_full_name} не найден в базе")
              db.close()
              return False
          
          # Получаем последний коммит
          latest_commit = await self.get_latest_commit(repo.platform, repo.repo_full_name, repo.access_token)
          if not latest_commit:
              db.close()
              return False
          
          # Проверяем, не обновляли ли мы уже этот коммит
          if repo.last_commit_hash == latest_commit['sha']:
              print(f"✅ Коммит {latest_commit['sha'][:8]} уже обработан")
              db.close()
              return True
          
          print(f"🔄 Обнаружен новый коммит: {latest_commit['sha'][:8]} - {latest_commit['message']}")
          
          # Генерируем обновленный пайплайн с помощью Ollama
          # Безопасно получаем значения полей с fallback значениями
          try:
              language = repo.language if hasattr(repo, 'language') and repo.language else 'Python'
          except:
              language = 'Python'
              
          try:
              # Пытаемся распарсить JSON или используем пустой список
              if hasattr(repo, 'frameworks') and repo.frameworks:
                  frameworks = json.loads(repo.frameworks)
              else:
                  frameworks = []
          except:
              frameworks = []
          
          repo_info = {
              'repo_name': repo.repo_name,
              'repo_full_name': repo.repo_full_name,
              'language': getattr(repo, 'language', ''),
              'frameworks': getattr(repo, 'frameworks', [])
          }
          
          pipeline_content = await self.generate_pipeline(repo.target_pipeline, repo_info)
          
          # Коммитим обновление
          success = await self.commit_pipeline_to_repo(
              {
                  'platform': repo.platform,
                  'repo_full_name': repo.repo_full_name,
                  'target_pipeline': repo.target_pipeline
              },
              pipeline_content,
              repo.access_token
          )
          
          if success:
              # Обновляем запись в базе
              repo.last_commit_hash = latest_commit['sha']
              repo.last_updated = datetime.utcnow()
              db.commit()
              print(f"✅ Пайплайн автоматически обновлен для {repo.repo_full_name}")
          else:
              print(f"❌ Не удалось обновить пайплайн для {repo.repo_full_name}")
          
          db.close()
          return success
          
      except Exception as e:
          print(f"❌ Ошибка автоматического обновления: {e}")
          import traceback
          traceback.print_exc()
          return False
    
    async def get_latest_commit(self, platform: str, repo_full_name: str, access_token: str):
        """Получение последнего коммита репозитория"""
        try:
            if platform == 'github':
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        f"https://api.github.com/repos/{repo_full_name}/commits",
                        headers={"Authorization": f"token {access_token}"},
                        params={"per_page": 1}
                    )
                    
                    if response.status_code == 200:
                        commits = response.json()
                        if commits:
                            latest_commit = commits[0]
                            return {
                                'sha': latest_commit['sha'],
                                'message': latest_commit['commit']['message'],
                                'author': latest_commit['commit']['author']['name'],
                                'date': latest_commit['commit']['author']['date']
                            }
            return None
        except Exception as e:
            print(f"❌ Ошибка получения коммитов: {e}")
            return None

    async def setup_webhook(self, repo: dict, access_token: str) -> bool:
        """Настройка вебхука для автоматического обновления пайплайна"""
        try:
            if repo['platform'] == 'github':
                return await self.setup_github_webhook(repo, access_token)
            elif repo['platform'] == 'gitlab':
                return await self.setup_gitlab_webhook(repo, access_token)
            return False
        except Exception as e:
            print(f"❌ Ошибка настройки вебхука: {e}")
            return False

    async def setup_github_webhook(self, repo: dict, access_token: str) -> bool:
      """Настройка вебхука GitHub"""
      try:
          async with httpx.AsyncClient() as client:
              # Правильный формат: owner_repo-name
              repo_slug = repo['repo_full_name'].replace('/', '_')
              webhook_url = f"https://8e275c228103c754da5dd3e4c8dc258e.serveo.net/webhook/github/{repo_slug}"
              
              print(f"🔗 Настраиваю вебхук: {webhook_url}")
              
              # Проверяем существующие вебхуки
              response = await client.get(
                  f"https://api.github.com/repos/{repo['repo_full_name']}/hooks",
                  headers={"Authorization": f"token {access_token}"}
              )
              
              if response.status_code == 200:
                  hooks = response.json()
                  for hook in hooks:
                      if 'serveo.net' in hook.get('config', {}).get('url', ''):
                          print("✅ Вебхук уже существует")
                          return True
              
              # Создаем новый вебхук
              webhook_response = await client.post(
                  f"https://api.github.com/repos/{repo['repo_full_name']}/hooks",
                  headers={"Authorization": f"token {access_token}"},
                  json={
                      "name": "web",
                      "active": True,
                      "events": ["push", "pull_request"],
                      "config": {
                          "url": webhook_url,
                          "content_type": "json"
                      }
                  }
              )
              
              if webhook_response.status_code in [200, 201]:
                  hook_data = webhook_response.json()
                  print(f"✅ Вебхук успешно создан! ID: {hook_data.get('id')}")
                  return True
              else:
                  print(f"❌ Ошибка создания вебхука: {webhook_response.status_code}")
                  print(f"❌ Ответ: {webhook_response.text}")
                  return False
                  
      except Exception as e:
          print(f"❌ Ошибка настройки GitHub вебхука: {e}")
          return False

    async def setup_gitlab_webhook(self, repo: dict, access_token: str) -> bool:
        """Настройка вебхука GitLab"""
        try:
            async with httpx.AsyncClient() as client:
                webhook_url = f"https://8e275c228103c754da5dd3e4c8dc258e.serveo.net/webhook/gitlab/{repo['repo_id']}"
                
                response = await client.post(
                    f"https://gitlab.com/api/v4/projects/{repo['repo_id']}/hooks",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={
                        "url": webhook_url,
                        "push_events": True,
                        "merge_requests_events": True
                    }
                )
                
                return response.status_code in [200, 201]
        except Exception as e:
            print(f"❌ Ошибка настройки GitLab вебхука: {e}")
            return False