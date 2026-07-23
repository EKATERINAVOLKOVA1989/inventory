# excel_export.py
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime
import base64
import io
from models import db, Inventory, InventoryItem


def export_inventory_to_excel(inventory_id):
    """Экспорт отчета по инвентаризации в Excel"""

    inventory = Inventory.query.get(inventory_id)
    if not inventory:
        raise ValueError('Инвентаризация не найдена')

    items = InventoryItem.query.filter_by(inventory_id=inventory_id).all()

    wb = Workbook()
    wb.remove(wb.active)

    # Стили
    header_font = Font(name='Arial', size=12, bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='1E3A5F', end_color='1E3A5F', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # ===== ЛИСТ 1: Основной отчет =====
    ws1 = wb.create_sheet('Основной отчет')

    ws1.merge_cells('A1:I1')
    title_cell = ws1['A1']
    title_cell.value = f'ОТЧЕТ ПО ИНВЕНТАРИЗАЦИИ #{inventory_id}'
    title_cell.font = Font(name='Arial', size=16, bold=True)
    title_cell.alignment = Alignment(horizontal='center')

    row = 3
    info_data = [
        ('Зона:', inventory.zone.name if inventory.zone else 'Не указана'),
        ('Дата начала:', inventory.started_at.strftime('%d.%m.%Y %H:%M') if inventory.started_at else ''),
        ('Дата завершения:', inventory.finished_at.strftime('%d.%m.%Y %H:%M') if inventory.finished_at else ''),
        ('Статус:', inventory.get_status_label()),
        ('Провел:', inventory.created_by_name),
    ]

    for label, value in info_data:
        ws1.cell(row=row, column=1, value=label).font = Font(bold=True)
        ws1.cell(row=row, column=2, value=value)
        row += 1

    row += 1

    headers = ['№', 'Материал', 'Артикул', 'Ед.', 'Учет', 'Факт', 'Разница', 'Причина', 'Убыток (₽)']
    col_widths = [5, 30, 15, 8, 10, 10, 10, 20, 15]

    for col_idx, (header, width) in enumerate(zip(headers, col_widths), 1):
        cell = ws1.cell(row=row, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
        ws1.column_dimensions[get_column_letter(col_idx)].width = width

    row += 1
    total_loss = 0
    row_num = 1

    for item in items:
        diff = item.actual_balance - item.expected_balance if item.actual_balance is not None else 0
        loss = abs(diff) * (item.material.price or 0) if diff < 0 else 0
        total_loss += loss

        data_row = [
            row_num,
            item.material.name if item.material else 'Unknown',
            item.material.article if item.material else '',
            item.material.unit if item.material else 'шт',
            item.expected_balance,
            item.actual_balance if item.actual_balance is not None else '—',
            f'{diff:+.1f}' if item.actual_balance is not None else '—',
            item.discrepancy_reason or 'Совпадает',
            f'{loss:.2f}' if loss > 0 else '0'
        ]

        for col_idx, value in enumerate(data_row, 1):
            cell = ws1.cell(row=row, column=col_idx, value=value)
            cell.border = border
            cell.alignment = Alignment(horizontal='center' if col_idx in [1, 3, 4, 5, 6, 7, 9] else 'left')

            if col_idx == 7 and item.actual_balance is not None and abs(diff) > 0.01:
                if diff < 0:
                    cell.font = Font(color='DC3545', bold=True)
                else:
                    cell.font = Font(color='28A745', bold=True)

            if col_idx == 9 and loss > 0:
                cell.font = Font(color='DC3545', bold=True)

        row += 1
        row_num += 1

    row += 1
    summary_cell = ws1.cell(row=row, column=8, value='ИТОГО НЕДОСТАЧА:')
    summary_cell.font = Font(bold=True, size=12)
    summary_cell.alignment = Alignment(horizontal='right')

    total_cell = ws1.cell(row=row, column=9, value=f'{total_loss:.2f}')
    total_cell.font = Font(bold=True, size=12, color='DC3545')
    total_cell.alignment = Alignment(horizontal='center')

    # ===== ЛИСТ 2: Сводка =====
    ws2 = wb.create_sheet('Сводка')
    ws2.merge_cells('A1:B1')
    ws2['A1'].value = 'СВОДКА ПО ИНВЕНТАРИЗАЦИИ'
    ws2['A1'].font = Font(name='Arial', size=14, bold=True)
    ws2['A1'].alignment = Alignment(horizontal='center')

    row = 3
    summary_data = [
        ('Всего позиций', len(items)),
        ('Пересчитано', sum(1 for item in items if item.is_counted)),
        ('Расхождений', sum(1 for item in items if item.actual_balance is not None and abs(
            item.actual_balance - item.expected_balance) > 0.01)),
        ('Общая недостача', f'{total_loss:.2f} ₽'),
        ('Статус', 'ЗАВЕРШЕНА' if inventory.status == 'completed' else 'В ПРОЦЕССЕ')
    ]

    for label, value in summary_data:
        ws2.cell(row=row, column=1, value=label).font = Font(bold=True)
        ws2.cell(row=row, column=2, value=value)
        row += 1

    ws2.column_dimensions['A'].width = 20
    ws2.column_dimensions['B'].width = 20

    # ===== ЛИСТ 3: Расхождения =====
    ws3 = wb.create_sheet('Расхождения')
    headers3 = ['Материал', 'Артикул', 'Учет', 'Факт', 'Разница', 'Причина', 'Убыток (₽)']
    col_widths3 = [30, 15, 10, 10, 10, 20, 15]

    for col_idx, (header, width) in enumerate(zip(headers3, col_widths3), 1):
        cell = ws3.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        ws3.column_dimensions[get_column_letter(col_idx)].width = width

    row = 2
    has_diff = False

    for item in items:
        if item.actual_balance is not None and abs(item.actual_balance - item.expected_balance) > 0.01:
            has_diff = True
            diff = item.actual_balance - item.expected_balance
            loss = abs(diff) * (item.material.price or 0) if diff < 0 else 0

            data_row = [
                item.material.name if item.material else 'Unknown',
                item.material.article if item.material else '',
                item.expected_balance,
                item.actual_balance,
                f'{diff:+.1f}',
                item.discrepancy_reason or 'Не указана',
                f'{loss:.2f}'
            ]

            for col_idx, value in enumerate(data_row, 1):
                cell = ws3.cell(row=row, column=col_idx, value=value)
                cell.border = border
                if col_idx == 5:
                    if diff < 0:
                        cell.font = Font(color='DC3545', bold=True)
                    else:
                        cell.font = Font(color='28A745', bold=True)
                if col_idx == 7 and loss > 0:
                    cell.font = Font(color='DC3545', bold=True)

            row += 1

    if not has_diff:
        ws3.merge_cells('A1:G2')
        ws3['A1'].value = '✅ РАСХОЖДЕНИЙ НЕ ОБНАРУЖЕНО'
        ws3['A1'].font = Font(name='Arial', size=14, bold=True, color='28A745')
        ws3['A1'].alignment = Alignment(horizontal='center')

    # ===== СОХРАНЕНИЕ =====
    excel_buffer = io.BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)

    excel_data = base64.b64encode(excel_buffer.getvalue()).decode('utf-8')
    filename = f'inventory_report_{inventory_id}_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx'

    return {
        'filename': filename,
        'base64': excel_data
    }# excel_export.py
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime
import base64
import io
from models import db, Inventory, InventoryItem

def export_inventory_to_excel(inventory_id):
    """Экспорт отчета по инвентаризации в Excel"""

    inventory = Inventory.query.get(inventory_id)
    if not inventory:
        raise ValueError('Инвентаризация не найдена')

    items = InventoryItem.query.filter_by(inventory_id=inventory_id).all()

    wb = Workbook()
    wb.remove(wb.active)

    # Стили
    header_font = Font(name='Arial', size=12, bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='1E3A5F', end_color='1E3A5F', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # ===== ЛИСТ 1: Основной отчет =====
    ws1 = wb.create_sheet('Основной отчет')

    ws1.merge_cells('A1:I1')
    title_cell = ws1['A1']
    title_cell.value = f'ОТЧЕТ ПО ИНВЕНТАРИЗАЦИИ #{inventory_id}'
    title_cell.font = Font(name='Arial', size=16, bold=True)
    title_cell.alignment = Alignment(horizontal='center')

    row = 3
    info_data = [
        ('Зона:', inventory.zone.name if inventory.zone else 'Не указана'),
        ('Дата начала:', inventory.started_at.strftime('%d.%m.%Y %H:%M') if inventory.started_at else ''),
        ('Дата завершения:', inventory.finished_at.strftime('%d.%m.%Y %H:%M') if inventory.finished_at else ''),
        ('Статус:', inventory.get_status_label()),
        ('Провел:', inventory.created_by_name),
    ]

    for label, value in info_data:
        ws1.cell(row=row, column=1, value=label).font = Font(bold=True)
        ws1.cell(row=row, column=2, value=value)
        row += 1

    row += 1

    headers = ['№', 'Материал', 'Артикул', 'Ед.', 'Учет', 'Факт', 'Разница', 'Причина', 'Убыток (₽)']
    col_widths = [5, 30, 15, 8, 10, 10, 10, 20, 15]

    for col_idx, (header, width) in enumerate(zip(headers, col_widths), 1):
        cell = ws1.cell(row=row, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
        ws1.column_dimensions[get_column_letter(col_idx)].width = width

    row += 1
    total_loss = 0
    row_num = 1

    for item in items:
        diff = item.actual_balance - item.expected_balance if item.actual_balance is not None else 0
        loss = abs(diff) * (item.material.price or 0) if diff < 0 else 0
        total_loss += loss

        data_row = [
            row_num,
            item.material.name if item.material else 'Unknown',
            item.material.article if item.material else '',
            item.material.unit if item.material else 'шт',
            item.expected_balance,
            item.actual_balance if item.actual_balance is not None else '—',
            f'{diff:+.1f}' if item.actual_balance is not None else '—',
            item.discrepancy_reason or 'Совпадает',
            f'{loss:.2f}' if loss > 0 else '0'
        ]

        for col_idx, value in enumerate(data_row, 1):
            cell = ws1.cell(row=row, column=col_idx, value=value)
            cell.border = border
            cell.alignment = Alignment(horizontal='center' if col_idx in [1, 3, 4, 5, 6, 7, 9] else 'left')

            if col_idx == 7 and item.actual_balance is not None and abs(diff) > 0.01:
                if diff < 0:
                    cell.font = Font(color='DC3545', bold=True)
                else:
                    cell.font = Font(color='28A745', bold=True)

            if col_idx == 9 and loss > 0:
                cell.font = Font(color='DC3545', bold=True)

        row += 1
        row_num += 1

    row += 1
    summary_cell = ws1.cell(row=row, column=8, value='ИТОГО НЕДОСТАЧА:')
    summary_cell.font = Font(bold=True, size=12)
    summary_cell.alignment = Alignment(horizontal='right')

    total_cell = ws1.cell(row=row, column=9, value=f'{total_loss:.2f}')
    total_cell.font = Font(bold=True, size=12, color='DC3545')
    total_cell.alignment = Alignment(horizontal='center')

    # ===== ЛИСТ 2: Сводка =====
    ws2 = wb.create_sheet('Сводка')
    ws2.merge_cells('A1:B1')
    ws2['A1'].value = 'СВОДКА ПО ИНВЕНТАРИЗАЦИИ'
    ws2['A1'].font = Font(name='Arial', size=14, bold=True)
    ws2['A1'].alignment = Alignment(horizontal='center')

    row = 3
    summary_data = [
        ('Всего позиций', len(items)),
        ('Пересчитано', sum(1 for item in items if item.is_counted)),
        ('Расхождений', sum(1 for item in items if item.actual_balance is not None and abs(item.actual_balance - item.expected_balance) > 0.01)),
        ('Общая недостача', f'{total_loss:.2f} ₽'),
        ('Статус', 'ЗАВЕРШЕНА' if inventory.status == 'completed' else 'В ПРОЦЕССЕ')
    ]

    for label, value in summary_data:
        ws2.cell(row=row, column=1, value=label).font = Font(bold=True)
        ws2.cell(row=row, column=2, value=value)
        row += 1

    ws2.column_dimensions['A'].width = 20
    ws2.column_dimensions['B'].width = 20

    # ===== ЛИСТ 3: Расхождения =====
    ws3 = wb.create_sheet('Расхождения')
    headers3 = ['Материал', 'Артикул', 'Учет', 'Факт', 'Разница', 'Причина', 'Убыток (₽)']
    col_widths3 = [30, 15, 10, 10, 10, 20, 15]

    for col_idx, (header, width) in enumerate(zip(headers3, col_widths3), 1):
        cell = ws3.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        ws3.column_dimensions[get_column_letter(col_idx)].width = width

    row = 2
    has_diff = False

    for item in items:
        if item.actual_balance is not None and abs(item.actual_balance - item.expected_balance) > 0.01:
            has_diff = True
            diff = item.actual_balance - item.expected_balance
            loss = abs(diff) * (item.material.price or 0) if diff < 0 else 0

            data_row = [
                item.material.name if item.material else 'Unknown',
                item.material.article if item.material else '',
                item.expected_balance,
                item.actual_balance,
                f'{diff:+.1f}',
                item.discrepancy_reason or 'Не указана',
                f'{loss:.2f}'
            ]

            for col_idx, value in enumerate(data_row, 1):
                cell = ws3.cell(row=row, column=col_idx, value=value)
                cell.border = border
                if col_idx == 5:
                    if diff < 0:
                        cell.font = Font(color='DC3545', bold=True)
                    else:
                        cell.font = Font(color='28A745', bold=True)
                if col_idx == 7 and loss > 0:
                    cell.font = Font(color='DC3545', bold=True)

            row += 1

    if not has_diff:
        ws3.merge_cells('A1:G2')
        ws3['A1'].value = '✅ РАСХОЖДЕНИЙ НЕ ОБНАРУЖЕНО'
        ws3['A1'].font = Font(name='Arial', size=14, bold=True, color='28A745')
        ws3['A1'].alignment = Alignment(horizontal='center')

    # ===== СОХРАНЕНИЕ =====
    excel_buffer = io.BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)

    excel_data = base64.b64encode(excel_buffer.getvalue()).decode('utf-8')
    filename = f'inventory_report_{inventory_id}_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx'

    return {
        'filename': filename,
        'base64': excel_data
    }