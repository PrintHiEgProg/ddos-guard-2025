// static/js/main.js

// Функция для загрузки репозиториев при выборе платформы
document.addEventListener('DOMContentLoaded', function() {
    const platformSelect = document.getElementById('platformSelect');
    const repositorySelect = document.getElementById('repositorySelect');
    
    if (platformSelect && repositorySelect) {
        platformSelect.addEventListener('change', function() {
            const platform = this.value;
            if (platform) {
                loadRepositories(platform);
            } else {
                clearRepositorySelect();
            }
        });
    }
});

// Загрузка репозиториев через API
async function loadRepositories(platform) {
    const repositorySelect = document.getElementById('repositorySelect');
    
    // Показываем загрузку
    repositorySelect.innerHTML = '<option value="">⏳ Загрузка репозиториев...</option>';
    
    try {
        const response = await fetch(`/api/repositories?platform=${platform}`);
        const data = await response.json();
        
        if (data.status === 'success') {
            updateRepositorySelect(data.repositories);
        } else {
            showError('Ошибка загрузки репозиториев: ' + data.message);
        }
    } catch (error) {
        showError('Ошибка сети: ' + error.message);
    }
}

// Обновление списка репозиториев
function updateRepositorySelect(repositories) {
    const repositorySelect = document.getElementById('repositorySelect');
    
    repositorySelect.innerHTML = '<option value="">-- Выберите репозиторий --</option>';
    
    repositories.forEach(repo => {
        const option = document.createElement('option');
        option.value = repo.full_name || repo.name;
        option.textContent = repo.name;
        
        if (repo.description) {
            option.title = repo.description;
        }
        
        repositorySelect.appendChild(option);
    });
}

// Очистка списка репозиториев
function clearRepositorySelect() {
    const repositorySelect = document.getElementById('repositorySelect');
    repositorySelect.innerHTML = '<option value="">-- Выберите платформу сначала --</option>';
}

// Показать ошибку
function showError(message) {
    const repositorySelect = document.getElementById('repositorySelect');
    repositorySelect.innerHTML = `<option value="">❌ ${message}</option>`;
}

// Обработчик отправки формы
document.addEventListener('submit', function(e) {
    if (e.target.id === 'crossPlatformForm') {
        e.preventDefault();
        
        const resultDiv = document.getElementById('result');
        resultDiv.innerHTML = '<div class="loading">⏳ Создание пайплайна...</div>';
        
        // Отправляем форму через htmx
        htmx.trigger(e.target, 'submit');
    }
});

// Обработчик успешного создания пайплайна
document.body.addEventListener('htmx:afterRequest', function(evt) {
    if (evt.detail.target.id === 'result') {
        setTimeout(() => {
            const resultDiv = document.getElementById('result');
            if (resultDiv.innerHTML.includes('success')) {
                // Автоматически очищаем успешное сообщение через 5 секунд
                setTimeout(() => {
                    resultDiv.innerHTML = '';
                }, 5000);
            }
        }, 100);
    }
});

// Функции для фильтрации и поиска (для страниц репозиториев)
function setupRepoSearch() {
    const searchInput = document.getElementById('searchRepo');
    if (searchInput) {
        searchInput.addEventListener('input', function(e) {
            const searchTerm = e.target.value.toLowerCase();
            const repoCards = document.querySelectorAll('.repo-card');
            
            repoCards.forEach(card => {
                const repoName = card.querySelector('.repo-name').textContent.toLowerCase();
                const repoDescription = card.querySelector('.repo-description')?.textContent.toLowerCase() || '';
                
                const matchesSearch = repoName.includes(searchTerm) || repoDescription.includes(searchTerm);
                card.style.display = matchesSearch ? 'block' : 'none';
            });
        });
    }
}

// Инициализация при загрузке страницы
document.addEventListener('DOMContentLoaded', function() {
    setupRepoSearch();
    
    // Инициализация фильтров для страниц репозиториев
    const visibilityFilter = document.getElementById('visibilityFilter');
    const languageFilter = document.getElementById('languageFilter');
    
    if (visibilityFilter) {
        visibilityFilter.addEventListener('change', applyRepoFilters);
    }
    if (languageFilter) {
        languageFilter.addEventListener('change', applyRepoFilters);
    }
});

// Применение фильтров репозиториев
function applyRepoFilters() {
    const visibility = document.getElementById('visibilityFilter')?.value || 'all';
    const language = document.getElementById('languageFilter')?.value || 'all';
    const repoCards = document.querySelectorAll('.repo-card');
    
    repoCards.forEach(card => {
        const repoVisibility = card.getAttribute('data-visibility') || 'public';
        const repoLanguage = card.getAttribute('data-language') || 'none';
        
        const visibilityMatch = visibility === 'all' || visibility === repoVisibility;
        const languageMatch = language === 'all' || language === repoLanguage;
        
        card.style.display = visibilityMatch && languageMatch ? 'block' : 'none';
    });
}

// Улучшенная обработка форм создания пайплайнов
document.addEventListener('submit', function(e) {
    if (e.target.classList.contains('pipeline-form')) {
        e.preventDefault();
        
        const button = e.target.querySelector('button[type="submit"]');
        const originalText = button.textContent;
        
        // Показываем индикатор загрузки
        button.innerHTML = '⏳ Обработка...';
        button.disabled = true;
        
        const resultDiv = document.getElementById('result');
        resultDiv.innerHTML = '<div class="loading">⏳ Создание пайплайна...</div>';
        
        // Восстанавливаем кнопку после завершения
        setTimeout(() => {
            button.innerHTML = originalText;
            button.disabled = false;
        }, 2000);
        
        htmx.trigger(e.target, 'submit');
    }
});