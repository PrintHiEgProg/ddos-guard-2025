from fastapi import APIRouter, Request, Form
from datetime import datetime
from pipeline_generator import PipelineGenerator
import json
from urllib.parse import unquote
import os
import subprocess
import requests

router = APIRouter()
pipeline_gen = PipelineGenerator()

@router.post("/webhook/github/{repo_name}")
async def github_webhook(repo_name: str, request: Request):
    """Обработчик вебхуков от GitHub"""
    try:
        print(f"📡 Получен вебхук от GitHub для: {repo_name}")
        
        # Получаем raw body для отладки
        body_bytes = await request.body()
        body_str = body_bytes.decode('utf-8')
        
        print(f"📦 Длина тела запроса: {len(body_str)} байт")
        print(f"📦 Первые 500 символов тела: {body_str[:500]}")
        
        # Получаем заголовки для определения типа контента
        content_type = request.headers.get('content-type', '')
        print(f"📋 Content-Type: {content_type}")
        
        payload_data = None
        
        # Обрабатываем разные форматы данных
        if 'application/x-www-form-urlencoded' in content_type:
            print("🔄 Обрабатываю как form-urlencoded данные")
            
            try:
                form_data = await request.form()
                if 'payload' in form_data:
                    payload_str = form_data['payload']
                    print(f"📋 Найден payload в форме, длина: {len(payload_str)}")
                    
                    # Декодируем URL-encoded строку
                    decoded_payload = unquote(payload_str)
                    payload_data = json.loads(decoded_payload)
                    print("✅ JSON успешно распарсен из form-data")
                else:
                    print("❌ Поле 'payload' не найдено в форме")
                    return {"status": "error", "message": "No payload field in form data"}
                    
            except Exception as e:
                print(f"❌ Ошибка обработки формы: {e}")
                return {"status": "error", "message": f"Form processing error: {str(e)}"}
                
        elif 'application/json' in content_type:
            print("🔄 Обрабатываю как чистый JSON")
            try:
                payload_data = await request.json()
                print("✅ JSON успешно распарсен")
            except Exception as e:
                print(f"❌ Ошибка парсинга JSON: {e}")
                return {"status": "error", "message": f"JSON parse error: {str(e)}"}
        else:
            # Автоопределение формата
            if body_str.startswith('payload='):
                try:
                    payload_part = body_str.split('payload=', 1)[1]
                    decoded_payload = unquote(payload_part)
                    payload_data = json.loads(decoded_payload)
                    print("✅ JSON успешно распарсен (автоопределение)")
                except Exception as e:
                    print(f"❌ Ошибка автоопределения: {e}")
            else:
                try:
                    payload_data = json.loads(body_str)
                    print("✅ JSON успешно распарсен (автоопределение)")
                except:
                    print("❌ Не удалось распарсить данные")
                    return {"status": "error", "message": "Unable to parse request data"}
        
        if payload_data is None:
            return {"status": "error", "message": "No payload data found"}
        
        # Получаем заголовки вебхука
        signature = request.headers.get('x-hub-signature', '')
        event_type = request.headers.get('x-github-event', '')
        delivery_id = request.headers.get('x-github-delivery', '')
        
        print(f"📋 Заголовки вебхука:")
        print(f"   ID доставки: {delivery_id}")
        print(f"   Событие: {event_type}")
        print(f"   Сигнатура: {signature[:20]}...")
        
        # Логируем IP отправителя
        client_host = request.client.host
        print(f"   IP отправителя: {client_host}")
        
        if event_type == 'ping':
            print("🏓 Получен ping от GitHub - вебхук работает!")
            print(f"   Zen: {payload_data.get('zen', 'N/A')}")
            print(f"   Hook ID: {payload_data.get('hook_id', 'N/A')}")
            return {
                "status": "success", 
                "message": "Webhook is active and receiving events",
                "event": "ping"
            }
        
        elif event_type == 'push':
            return await handle_push_event(repo_name, payload_data, event_type)
        
        else:
            print(f"⚡ Получено неизвестное событие: {event_type}")
            return {"status": "processed", "event": event_type}
        
    except Exception as e:
        print(f"❌ Критическая ошибка обработки вебхука: {e}")
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}

async def handle_push_event(repo_name: str, payload_data: dict, event_type: str):
    """Обработчик push событий"""
    commit_hash = payload_data.get('after', '')
    ref = payload_data.get('ref', '')
    
    print(f"🔨 Push event detected:")
    print(f"   Ветка: {ref}")
    print(f"   Коммит: {commit_hash[:8] if commit_hash else 'N/A'}")
    
    # Проверяем, что это push в основную ветку
    if not ref.endswith('/main') and not ref.endswith('/master'):
        print(f"⚠️  Пуш не в основную ветку: {ref}, пропускаем обновление пайплайна")
        return {
            "status": "skipped", 
            "message": "Push to non-main branch, pipeline update skipped",
            "event": event_type,
            "branch": ref.split('/')[-1]
        }
    
    # Извлекаем информацию о коммите
    head_commit = payload_data.get('head_commit', {})
    if head_commit:
        commit_message = head_commit.get('message', 'No message')
        commit_author = head_commit.get('author', {}).get('name', 'Unknown')
        print(f"   Сообщение: {commit_message}")
        print(f"   Автор: {commit_author}")
        
        # ПРОВЕРКА: Если коммит от нашего бота - пропускаем
        if is_bot_commit(commit_author, commit_message):
            print(f"⏭️  Пропускаем коммит от бота: {commit_author}")
            return {
                "status": "skipped",
                "message": "Bot commit detected, skipping pipeline update",
                "event": event_type,
                "reason": "bot_commit"
            }
    else:
        print("   ❌ Нет информации о коммите в payload")
    
    # Дополнительная проверка: анализируем измененные файлы
    if not should_process_based_on_files(payload_data):
        print(f"⏭️  Пропускаем коммит с изменениями только в пайплайнах")
        return {
            "status": "skipped",
            "message": "Only pipeline files changed, skipping update",
            "event": event_type,
            "reason": "pipeline_files_only"
        }
    
    # Восстанавливаем оригинальное имя репозитория
    original_repo_name = repo_name.replace('_', '/')
    print(f"🔄 Запускаю автообновление для: {original_repo_name}")
    
    try:
        # Передаем payload для проверки автора коммита
        success = await pipeline_gen.auto_update_pipeline(original_repo_name, payload_data)
        
        if success:
            print("✅ Пайплайн успешно обновлен через вебхук!")
            return {
                "status": "success", 
                "message": "Pipeline updated successfully via webhook",
                "event": event_type,
                "repo": original_repo_name,
                "commit": commit_hash[:8] if commit_hash else 'unknown'
            }
        else:
            print("❌ Не удалось обновить пайплайн через вебхук")
            return {
                "status": "error",
                "message": "Failed to update pipeline via webhook",
                "event": event_type
            }
            
    except Exception as e:
        print(f"❌ Ошибка при обновлении пайплайна: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "message": f"Pipeline update error: {str(e)}",
            "event": event_type
        }

def is_bot_commit(author: str, message: str) -> bool:
    """Проверяет, является ли коммит сделанным ботом"""
    bot_indicators = [
        "Pipeline Creator",
        "🤖",
        "auto-generated",
        "auto-commit",
        "ci/cd",
        "pipeline",
        "github-actions",
        "[skip ci]",
        "[skip actions]"
    ]
    
    message_lower = message.lower()
    for indicator in bot_indicators:
        if indicator.lower() in message_lower:
            return True
    
    # Также проверяем автора
    author_lower = author.lower()
    bot_authors = ["bot", "action", "pipeline", "ci", "cd", "github"]
    for bot_author in bot_authors:
        if bot_author in author_lower:
            return True
    
    return False

def should_process_based_on_files(payload_data: dict) -> bool:
    """Определяет нужно ли обрабатывать вебхук на основе измененных файлов"""
    try:
        commits = payload_data.get('commits', [])
        if not commits:
            return True
            
        for commit in commits:
            modified = commit.get('modified', [])
            added = commit.get('added', [])
            removed = commit.get('removed', [])
            
            all_changed = set(modified + added + removed)
            if not all_changed:
                continue
                
            # Файлы пайплайнов которые могут изменяться нашим ботом
            pipeline_files = {
                '.github/workflows/', '.gitlab-ci.yml', 'Jenkinsfile',
                'azure-pipelines.yml', '.circleci/config.yml', '.travis.yml',
                'pipeline.yml', 'pipeline.yaml'
            }
            
            # Проверяем, являются ли все измененные файлы файлами пайплайнов
            all_are_pipeline_files = all(
                any(pipeline_file in changed_file for pipeline_file in pipeline_files)
                for changed_file in all_changed
            )
            
            if all_are_pipeline_files and len(all_changed) > 0:
                print(f"📁 Обнаружены изменения только в пайплайнах: {list(all_changed)}")
                return False
                
        return True
    except Exception as e:
        print(f"⚠️  Ошибка при анализе файлов: {e}")
        return True

async def verify_pipeline_update(repo_name: str, commit_hash: str):
    """Проверяем, что пайплайн действительно обновился"""
    try:
        # Получаем информацию о последних коммитах в репозитории
        repo_path = f"repos/{repo_name.replace('/', '_')}"
        
        if os.path.exists(repo_path):
            # Проверяем изменения в пайплайнах
            pipeline_files = [
                ".github/workflows/pipeline.yml",
                ".github/workflows/main.yml",
                "pipeline.yml",
                "pipeline.yaml",
                ".github/pipeline.yml"
            ]
            
            for pipeline_file in pipeline_files:
                file_path = os.path.join(repo_path, pipeline_file)
                if os.path.exists(file_path):
                    print(f"📁 Найден файл пайплайна: {file_path}")
                    file_size = os.path.getsize(file_path)
                    print(f"   Размер файла: {file_size} байт")
        
        print(f"🔍 Проверка обновления пайплайна для {repo_name} завершена")
        
    except Exception as e:
        print(f"⚠️  Ошибка при проверке обновления пайплайна: {e}")

@router.get("/webhook/test")
async def test_webhook():
    """Тестовый endpoint для проверки доступности вебхуков"""
    return {
        "status": "webhook_system_working", 
        "timestamp": datetime.now().isoformat(),
        "message": "Webhook endpoint is accessible from internet"
    }

@router.post("/webhook/test")
async def test_webhook_post(request: Request):
    """Тестовый POST endpoint"""
    try:
        body = await request.body()
        body_str = body.decode('utf-8')
        
        return {
            "status": "post_working",
            "body_length": len(body_str),
            "content_type": request.headers.get('content-type', 'unknown'),
            "first_100_chars": body_str[:100]
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

# Добавляем endpoint для принудительного обновления пайплайна
@router.post("/webhook/force-update/{repo_name}")
async def force_update_pipeline(repo_name: str):
    """Принудительное обновление пайплайна для отладки"""
    try:
        original_repo_name = repo_name.replace('_', '/')
        print(f"🔧 Принудительное обновление пайплайна для: {original_repo_name}")
        
        success = await pipeline_gen.auto_update_pipeline(original_repo_name)
        
        if success:
            return {
                "status": "success",
                "message": "Pipeline force-updated successfully",
                "repo": original_repo_name
            }
        else:
            return {
                "status": "error",
                "message": "Failed to force-update pipeline",
                "repo": original_repo_name
            }
            
    except Exception as e:
        return {"status": "error", "message": str(e)}