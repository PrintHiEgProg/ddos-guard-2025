import asyncio
import time
from datetime import datetime, timedelta
from database import SessionLocal, TrackedRepository
from pipeline_generator import PipelineGenerator
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BackgroundScheduler:
    def __init__(self):
        self.pipeline_gen = PipelineGenerator()
        self.is_running = False
    
    async def start(self):
        """Запуск фоновой задачи"""
        self.is_running = True
        logger.info("🚀 Запуск фоновой задачи для автоматического обновления пайплайнов")
        
        # Первая проверка сразу после запуска
        await asyncio.sleep(5)
        await self.check_repositories()
        
        # Основной цикл
        while self.is_running:
            try:
                await self.check_repositories()
                # Увеличиваем частоту проверки до 1 минуты
                await asyncio.sleep(60)
            except Exception as e:
                logger.error(f"❌ Ошибка в фоновой задаче: {e}")
                await asyncio.sleep(30)
    
    async def stop(self):
        """Остановка фоновой задачи"""
        self.is_running = False
        logger.info("🛑 Остановка фоновой задачи")
    
    async def check_repositories(self):
        """Проверка всех отслеживаемых репозиториев"""
        try:
            db = SessionLocal()
            repos = db.query(TrackedRepository).filter(
                TrackedRepository.is_active == True
            ).all()
            
            if not repos:
                logger.info("🔍 Нет активных репозиториев для проверки")
                db.close()
                return
            
            logger.info(f"🔍 Начинаю проверку {len(repos)} репозиториев...")
            
            for i, repo in enumerate(repos):
                try:
                    logger.info(f"[{i+1}/{len(repos)}] Проверяю {repo.repo_full_name}...")
                    
                    success = await self.pipeline_gen.auto_update_pipeline(repo.repo_full_name)
                    if success:
                        logger.info(f"✅ Обновлен: {repo.repo_full_name}")
                    else:
                        logger.info(f"⚠️ Не требуется обновление или ошибка: {repo.repo_full_name}")
                        
                    await asyncio.sleep(3)  # Пауза между запросами
                    
                except Exception as e:
                    logger.error(f"❌ Ошибка при проверке {repo.repo_full_name}: {e}")
                    continue
            
            db.close()
            logger.info(f"✅ Проверка {len(repos)} репозиториев завершена")
            
        except Exception as e:
            logger.error(f"❌ Критическая ошибка проверки репозиториев: {e}")
# Глобальный экземпляр
scheduler = BackgroundScheduler()