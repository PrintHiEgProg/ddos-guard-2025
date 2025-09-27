import re
import json
from typing import Dict, Any, Optional

class AIResponseParser:
    @staticmethod
    def extract_code_blocks(ai_response: str) -> str:
        """
        Извлекает содержимое из блоков кода ``` ``` в ответе ИИ
        """
        if not ai_response:
            return ""
        
        # Удаляем секцию <think> если она есть
        clean_response = re.sub(r'<think>.*?</think>', '', ai_response, flags=re.DOTALL)
        
        # Ищем блоки кода с ``` и извлекаем содержимое
        code_blocks = re.findall(r'```(?:json|yaml)?\s*(.*?)\s*```', clean_response, re.DOTALL)
        
        if code_blocks:
            # Берем первый найденный блок кода
            extracted_content = code_blocks[0].strip()
            print("✅ Извлечен блок кода из ответа ИИ")
            return extracted_content
        else:
            # Если блоки кода не найдены, возвращаем весь текст
            print("⚠️ Блоки кода не найдены, возвращаем весь текст")
            return clean_response.strip()
    
    @staticmethod
    def parse_json_from_ai(ai_response: str) -> Optional[Dict[str, Any]]:
        """
        Парсит JSON из ответа ИИ, извлекая сначала блоки кода
        """
        try:
            # Извлекаем код из блоков ```
            code_content = AIResponseParser.extract_code_blocks(ai_response)
            
            if not code_content:
                return None
            
            # Пытаемся распарсить как JSON
            return json.loads(code_content)
            
        except json.JSONDecodeError as e:
            print(f"❌ Ошибка парсинга JSON: {e}")
            # Если не JSON, возвращаем как plain text
            return {"content": code_content}
        except Exception as e:
            print(f"❌ Ошибка обработки ответа ИИ: {e}")
            return None
    
    @staticmethod
    def clean_ai_response(ai_response: str) -> str:
        """
        Очищает ответ ИИ, оставляя только полезное содержимое
        Улучшенная версия: правильно обрабатывает случаи с маркером внутри кода
        """
        if not ai_response:
            return ""
        
        # Удаляем секцию <think>
        cleaned = re.sub(r'<think>.*?</think>', '', ai_response, flags=re.DOTALL)
        
        # Сначала пытаемся найти блок кода с маркером внутри
        cleaned_code_match = re.search(r'```(?:json|yaml)?\s*.*?# 🔧 ОЧИЩЕННЫЙ КОД:\s*(.*?)\s*```', cleaned, re.DOTALL | re.IGNORECASE)
        
        if cleaned_code_match:
            # Нашли блок кода с маркером внутри - извлекаем содержимое после маркера
            content_after_marker = cleaned_code_match.group(1).strip()
            print("✅ Найден блок кода с маркером очистки")
            return content_after_marker
        
        # Если не нашли маркер внутри блока кода, ищем его в общем тексте
        cleaned_match = re.search(r'# 🔧 ОЧИЩЕННЫЙ КОД:\s*(.*)', cleaned, re.DOTALL | re.IGNORECASE)
        
        if cleaned_match:
            # Нашли разделитель в общем тексте - возвращаем все что после него
            return cleaned_match.group(1).strip()
        
        # Если разделитель не найден, извлекаем первый блок кода
        code_blocks = re.findall(r'```(?:json|yaml)?\s*(.*?)\s*```', cleaned, re.DOTALL)
        if code_blocks:
            extracted_content = code_blocks[0].strip()
            print("✅ Извлечен блок кода (маркер не найден)")
            return extracted_content
        
        # Если ничего не найдено, возвращаем очищенный текст
        return cleaned.strip()

    @staticmethod
    def extract_cleaned_section(ai_response: str) -> str:
        """
        Специальный метод для извлечения только секции после # 🔧 ОЧИЩЕННЫЙ КОД:
        Правильно обрабатывает случаи, когда маркер находится внутри блока кода
        """
        if not ai_response:
            return ""
        
        # Сначала ищем блок кода, содержащий маркер
        code_with_marker_match = re.search(
            r'```(?:json|yaml)?\s*(?:.*?)# 🔧 ОЧИЩЕННЫЙ КОД:\s*(.*?)\s*```', 
            ai_response, 
            re.DOTALL | re.IGNORECASE
        )
        
        if code_with_marker_match:
            # Извлекаем содержимое после маркера внутри блока кода
            cleaned_content = code_with_marker_match.group(1).strip()
            print("✅ Найден блок кода с маркером очистки")
            return cleaned_content
        
        # Если маркер не в блоке кода, ищем в общем тексте
        cleaned_match = re.search(r'# 🔧 ОЧИЩЕННЫЙ КОД:\s*(.*)', ai_response, re.DOTALL | re.IGNORECASE)
        
        if cleaned_match:
            cleaned_content = cleaned_match.group(1).strip()
            print("✅ Найдена секция с очищенным кодом")
            return cleaned_content
        
        # Если маркер не найден, используем стандартную очистку
        print("⚠️ Секция с очищенным кодом не найдена, используем стандартную очистку")
        return AIResponseParser.clean_ai_response(ai_response)

    @staticmethod
    def extract_final_code_only(ai_response: str) -> str:
        """
        Улучшенный метод: извлекает только финальный код после маркера,
        игнорируя все предыдущие блоки кода и текст
        """
        if not ai_response:
            return ""
        
        # Удаляем секцию <think>
        cleaned = re.sub(r'<think>.*?</think>', '', ai_response, flags=re.DOTALL)
        
        # Ищем последний блок кода с маркером # 🔧 ОЧИЩЕННЫЙ КОД:
        final_code_match = re.search(
            r'```(?:json|yaml)?\s*.*?# 🔧 ОЧИЩЕННЫЙ КОД:\s*(.*?)\s*```', 
            cleaned, 
            re.DOTALL | re.IGNORECASE
        )
        
        if final_code_match:
            # Извлекаем только содержимое после маркера
            final_content = final_code_match.group(1).strip()
            print("✅ Извлечен финальный код после маркера очистки")
            return final_content
        
        # Если не нашли маркер в блоке кода, ищем в конце текста
        final_section_match = re.search(
            r'# 🔧 ОЧИЩЕННЫЙ КОД:\s*(.*?)(?:\s*```|$)', 
            cleaned, 
            re.DOTALL | re.IGNORECASE
        )
        
        if final_section_match:
            final_content = final_section_match.group(1).strip()
            print("✅ Найдена финальная секция с очищенным кодом")
            return final_content
        
        # Если маркер не найден, возвращаем последний блок кода
        code_blocks = re.findall(r'```(?:json|yaml)?\s*(.*?)\s*```', cleaned, re.DOTALL)
        if code_blocks:
            last_block = code_blocks[-1].strip()  # Берем последний блок кода
            print("✅ Использован последний блок кода (маркер не найден)")
            return last_block
        
        # Если ничего не найдено, возвращаем очищенный текст
        return cleaned.strip()