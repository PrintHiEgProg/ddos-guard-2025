import httpx
import base64
import json
from typing import Dict, List, Optional
from cryptography.fernet import Fernet
import os

class SecretsManager:
    def __init__(self):
        self.encryption_key = Fernet.generate_key() if not os.getenv('ENCRYPTION_KEY') else os.getenv('ENCRYPTION_KEY')
        self.cipher_suite = Fernet(self.encryption_key)
        
        # Стандартные секреты для разных платформ и языков
        self.standard_secrets = {
            "python": [
                {"name": "PYPI_API_TOKEN", "description": "Токен для публикации в PyPI"},
                {"name": "TEST_PYPI_API_TOKEN", "description": "Токен для тестового PyPI"},
                {"name": "PYPI_USERNAME", "description": "Имя пользователя PyPI"},
                {"name": "PYPI_PASSWORD", "description": "Пароль PyPI"}
            ],
            "nodejs": [
                {"name": "NPM_TOKEN", "description": "Токен для публикации в NPM"},
                {"name": "NPM_EMAIL", "description": "Email для NPM"},
                {"name": "NPM_REGISTRY", "description": "URL приватного реестра NPM"}
            ],
            "docker": [
                {"name": "DOCKER_USERNAME", "description": "Имя пользователя Docker Hub"},
                {"name": "DOCKER_PASSWORD", "description": "Пароль Docker Hub"},
                {"name": "DOCKER_REGISTRY", "description": "URL приватного Docker реестра"}
            ],
            "aws": [
                {"name": "AWS_ACCESS_KEY_ID", "description": "AWS Access Key ID"},
                {"name": "AWS_SECRET_ACCESS_KEY", "description": "AWS Secret Access Key"},
                {"name": "AWS_DEFAULT_REGION", "description": "AWS регион по умолчанию"}
            ],
            "azure": [
                {"name": "AZURE_CLIENT_ID", "description": "Azure Client ID"},
                {"name": "AZURE_CLIENT_SECRET", "description": "Azure Client Secret"},
                {"name": "AZURE_TENANT_ID", "description": "Azure Tenant ID"},
                {"name": "AZURE_SUBSCRIPTION_ID", "description": "Azure Subscription ID"}
            ],
            "gcp": [
                {"name": "GCP_PROJECT_ID", "description": "GCP Project ID"},
                {"name": "GCP_SERVICE_ACCOUNT_KEY", "description": "GCP Service Account Key JSON"},
                {"name": "GCP_ZONE", "description": "GCP Zone"}
            ],
            "general": [
                {"name": "SLACK_WEBHOOK_URL", "description": "URL для уведомлений в Slack"},
                {"name": "DISCORD_WEBHOOK_URL", "description": "URL для уведомлений в Discord"},
                {"name": "TEAMS_WEBHOOK_URL", "description": "URL для уведомлений в Microsoft Teams"},
                {"name": "DATABASE_URL", "description": "URL подключения к базе данных"},
                {"name": "API_KEY", "description": "Общий API ключ"},
                {"name": "JWT_SECRET", "description": "Секрет для JWT токенов"},
                {"name": "SECRET_KEY", "description": "Секретный ключ приложения"}
            ]
        }

    def encrypt_secret(self, secret_value: str) -> str:
        """Шифрование секрета перед хранением в БД"""
        encrypted = self.cipher_suite.encrypt(secret_value.encode())
        return base64.urlsafe_b64encode(encrypted).decode()

    def decrypt_secret(self, encrypted_secret: str) -> str:
        """Расшифровка секрета"""
        encrypted = base64.urlsafe_b64decode(encrypted_secret.encode())
        return self.cipher_suite.decrypt(encrypted).decode()

    def get_recommended_secrets(self, tech_stack: Dict) -> List[Dict]:
        """Получение рекомендованных секретов на основе стека технологий"""
        recommended = []
        
        # Добавляем секреты на основе языка программирования
        language = tech_stack.get('language', '').lower()
        if language in self.standard_secrets:
            recommended.extend(self.standard_secrets[language])
        
        # Добавляем секреты на основе фреймворков и технологий
        frameworks = tech_stack.get('frameworks', [])
        for framework in frameworks:
            framework_lower = framework.lower()
            if 'docker' in framework_lower or 'container' in framework_lower:
                recommended.extend([s for s in self.standard_secrets['docker'] if s not in recommended])
            if 'aws' in framework_lower:
                recommended.extend([s for s in self.standard_secrets['aws'] if s not in recommended])
            if 'azure' in framework_lower:
                recommended.extend([s for s in self.standard_secrets['azure'] if s not in recommended])
            if 'gcp' in framework_lower:
                recommended.extend([s for s in self.standard_secrets['gcp'] if s not in recommended])
        
        # Всегда добавляем общие секреты
        recommended.extend([s for s in self.standard_secrets['general'] if s not in recommended])
        
        return recommended

    async def create_github_secret(self, repo_full_name: str, secret_name: str, 
                                 secret_value: str, access_token: str) -> bool:
        """Создание секрета в GitHub репозитории"""
        try:
            async with httpx.AsyncClient() as client:
                # Получаем публичный клюк репозитория для шифрования
                key_response = await client.get(
                    f"https://api.github.com/repos/{repo_full_name}/actions/secrets/public-key",
                    headers={
                        "Authorization": f"token {access_token}",
                        "Accept": "application/vnd.github.v3+json"
                    }
                )
                
                if key_response.status_code != 200:
                    print(f"❌ Не удалось получить публичный ключ: {key_response.status_code}")
                    return False
                
                key_data = key_response.json()
                public_key = key_data['key']
                key_id = key_data['key_id']
                
                # Шифруем секрет с использованием публичного ключа GitHub
                from cryptography.hazmat.primitives import hashes
                from cryptography.hazmat.primitives.asymmetric import padding
                from cryptography.hazmat.backends import default_backend
                from cryptography.hazmat.primitives.serialization import load_der_public_key
                
                # Декодируем публичный ключ
                public_key_bytes = base64.b64decode(public_key)
                public_key_obj = load_der_public_key(public_key_bytes, backend=default_backend())
                
                # Шифруем секрет
                encrypted = public_key_obj.encrypt(
                    secret_value.encode(),
                    padding.PKCS1v15()
                )
                encrypted_secret = base64.b64encode(encrypted).decode()
                
                # Создаем секрет
                secret_response = await client.put(
                    f"https://api.github.com/repos/{repo_full_name}/actions/secrets/{secret_name}",
                    headers={
                        "Authorization": f"token {access_token}",
                        "Accept": "application/vnd.github.v3+json"
                    },
                    json={
                        "encrypted_value": encrypted_secret,
                        "key_id": key_id
                    }
                )
                
                return secret_response.status_code in [201, 204]
                
        except Exception as e:
            print(f"❌ Ошибка создания GitHub секрета: {e}")
            return False

    async def create_gitlab_variable(self, project_id: str, variable_name: str, 
                                   variable_value: str, access_token: str) -> bool:
        """Создание переменной в GitLab CI/CD"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"https://gitlab.com/api/v4/projects/{project_id}/variables",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={
                        "key": variable_name,
                        "value": variable_value,
                        "variable_type": "env_var",
                        "protected": True,
                        "masked": True
                    }
                )
                
                return response.status_code in [201, 200]
        except Exception as e:
            print(f"❌ Ошибка создания GitLab переменной: {e}")
            return False

    async def setup_required_secrets(self, repo_info: Dict, tech_stack: Dict, 
                                   access_token: str) -> Dict:
        """Настройка необходимых секретов для репозитория"""
        results = {
            "success": [],
            "failed": [],
            "recommended": []
        }
        
        # Получаем рекомендованные секреты
        recommended_secrets = self.get_recommended_secrets(tech_stack)
        results["recommended"] = [secret["name"] for secret in recommended_secrets]
        
        # Создаем базовые секреты на основе стека технологий
        base_secrets = self._get_base_secrets_for_tech_stack(tech_stack)
        
        for secret_name, secret_description in base_secrets.items():
            # Здесь можно добавить логику для запроса значений секретов у пользователя
            # Пока создаем пустые секреты или секреты-заглушки
            secret_value = f"SET_YOUR_{secret_name}_HERE"
            
            success = False
            if repo_info['platform'] == 'github':
                success = await self.create_github_secret(
                    repo_info['repo_full_name'], secret_name, secret_value, access_token
                )
            elif repo_info['platform'] == 'gitlab':
                success = await self.create_gitlab_variable(
                    repo_info['repo_id'], secret_name, secret_value, access_token
                )
            
            if success:
                results["success"].append(secret_name)
                print(f"✅ Секрет {secret_name} создан")
            else:
                results["failed"].append(secret_name)
                print(f"❌ Не удалось создать секрет {secret_name}")
        
        return results

    def _get_base_secrets_for_tech_stack(self, tech_stack: Dict) -> Dict[str, str]:
        """Получение базовых секретов для стека технологий"""
        secrets = {}
        language = tech_stack.get('language', '').lower()
        frameworks = [f.lower() for f in tech_stack.get('frameworks', [])]
        
        # Секреты для деплоя
        if any(fw in frameworks for fw in ['docker', 'kubernetes', 'container']):
            secrets.update({
                "DOCKER_USERNAME": "Docker Hub username",
                "DOCKER_PASSWORD": "Docker Hub password"
            })
        
        # Секреты для пакетных менеджеров
        if language == 'python':
            secrets["PYPI_API_TOKEN"] = "PyPI API token for package publishing"
        elif language == 'javascript' or language == 'typescript':
            secrets["NPM_TOKEN"] = "NPM token for package publishing"
        
        # Секреты для облачных провайдеров
        if any(fw in frameworks for fw in ['aws', 'amazon']):
            secrets.update({
                "AWS_ACCESS_KEY_ID": "AWS Access Key ID",
                "AWS_SECRET_ACCESS_KEY": "AWS Secret Access Key"
            })
        elif any(fw in frameworks for fw in ['azure', 'microsoft']):
            secrets.update({
                "AZURE_CLIENT_ID": "Azure Client ID",
                "AZURE_CLIENT_SECRET": "Azure Client Secret"
            })
        
        return secrets

    def generate_secrets_documentation(self, tech_stack: Dict) -> str:
        """Генерация документации по настройке секретов"""
        recommended = self.get_recommended_secrets(tech_stack)
        
        docs = "# 🔐 Настройка секретов для CI/CD\n\n"
        docs += "## Рекомендованные секреты для вашего проекта:\n\n"
        
        for secret in recommended:
            docs += f"### `{secret['name']}`\n"
            docs += f"**Описание**: {secret['description']}\n\n"
            docs += "**Как получить**:\n"
            docs += self._get_secret_instructions(secret['name'])
            docs += "\n\n"
        
        return docs

    def _get_secret_instructions(self, secret_name: str) -> str:
        """Инструкции по получению конкретного секрета"""
        instructions = {
            "PYPI_API_TOKEN": "1. Зайдите на https://pypi.org/manage/account/token/\n2. Сгенерируйте новый токен\n3. Скопируйте значение",
            "NPM_TOKEN": "1. Войдите в npm: `npm login`\n2. Получите токен: `npm token create`\n3. Или создайте через npm website",
            "DOCKER_USERNAME": "Ваш username на Docker Hub",
            "DOCKER_PASSWORD": "Ваш пароль или access token Docker Hub",
            "AWS_ACCESS_KEY_ID": "1. Зайдите в AWS IAM Console\n2. Создайте пользователя с необходимыми правами\n3. Скопируйте Access Key ID",
            "SLACK_WEBHOOK_URL": "1. Зайдите в Slack App Directory\n2. Найдите Incoming Webhooks\n3. Создайте webhook для вашего канала"
        }
        
        return instructions.get(secret_name, "Инструкции по настройке этого секрета будут добавлены позже.")