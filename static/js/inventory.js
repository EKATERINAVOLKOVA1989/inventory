// static/js/inventory.js
// Дополнительные утилиты для инвентаризации

// Форматирование чисел
function formatNumber(num, decimals = 1) {
    if (num === undefined || num === null) return '--';
    return Number(num).toFixed(decimals);
}

// Форматирование валюты
function formatCurrency(amount) {
    if (amount === undefined || amount === null) return '-- ₽';
    return Number(amount).toLocaleString('ru-RU', {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2
    }) + ' ₽';
}

// Получение статуса инвентаризации
function getStatusLabel(status) {
    const labels = {
        'in_progress': 'В процессе',
        'completed': 'Завершена',
        'cancelled': 'Отменена'
    };
    return labels[status] || status;
}

// Получение цвета статуса
function getStatusColor(status) {
    const colors = {
        'in_progress': 'warning',
        'completed': 'success',
        'cancelled': 'danger'
    };
    return colors[status] || 'gray';
}

// Экспорт отчета в PDF (через печать)
function printReport() {
    window.print();
}

// Экспорт в CSV (для истории)
function exportCSV(data, filename = 'inventory_export.csv') {
    if (!data || data.length === 0) {
        alert('Нет данных для экспорта');
        return;
    }

    const headers = Object.keys(data[0]);
    const csvRows = [];

    csvRows.push(headers.join(','));

    for (const row of data) {
        const values = headers.map(header => {
            const val = row[header] || '';
            return `"${String(val).replace(/"/g, '""')}"`;
        });
        csvRows.push(values.join(','));
    }

    const blob = new Blob(['\uFEFF' + csvRows.join('\n')], {
        type: 'text/csv;charset=utf-8;'
    });

    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    URL.revokeObjectURL(link.href);
}

// Подтверждение действия
function confirmAction(message) {
    return confirm(message);
}

// Дебаунс для input
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// Отображение уведомлений
function showNotification(message, type = 'info') {
    const colors = {
        info: '#2563eb',
        success: '#22c55e',
        warning: '#f59e0b',
        danger: '#ef4444'
    };

    const notification = document.createElement('div');
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        padding: 16px 24px;
        background: ${colors[type] || colors.info};
        color: white;
        border-radius: 12px;
        font-weight: 500;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        z-index: 9999;
        max-width: 400px;
        animation: slideIn 0.3s ease-out;
    `;
    notification.textContent = message;

    document.body.appendChild(notification);

    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease-in';
        setTimeout(() => notification.remove(), 300);
    }, 3000);
}

// Добавляем анимации в CSS
const styleSheet = document.createElement('style');
styleSheet.textContent = `
    @keyframes slideIn {
        from { transform: translateX(100%); opacity: 0; }
        to { transform: translateX(0); opacity: 1; }
    }
    @keyframes slideOut {
        from { transform: translateX(0); opacity: 1; }
        to { transform: translateX(100%); opacity: 0; }
    }
`;
document.head.appendChild(styleSheet);

console.log('✅ Система инвентаризации загружена');