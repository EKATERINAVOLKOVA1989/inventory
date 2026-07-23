# database.py
from models import db, Material, Zone, StockBalance, Inventory, InventoryItem, User
from datetime import datetime, timedelta
import random


class DatabaseManager:
    def __init__(self, app):
        self.app = app
        self.init_data()

    def init_data(self):
        with self.app.app_context():
            # Проверяем, есть ли данные
            if Zone.query.count() == 0:
                self._create_test_data()

    def _create_test_data(self):
        # Создаем зоны
        zones = [
            Zone(name='Центральный склад', zone_type='stock', inventory_frequency_days=7),
            Zone(name='Кабинет №3', zone_type='cabinet', inventory_frequency_days=14),
            Zone(name='Кабинет №5', zone_type='cabinet', inventory_frequency_days=14),
            Zone(name='Автоклавная', zone_type='sterilization', inventory_frequency_days=3),
        ]
        for zone in zones:
            db.session.add(zone)
        db.session.commit()

        # Создаем материалы
        materials_data = [
            ('Убистезин 1.7 мл', 'UB-001', 'шт', 250.00, 20),
            ('Лидоцин 2% 2 мл', 'LD-002', 'шт', 180.00, 15),
            ('Композит Filtek Z250', 'FL-003', 'г', 3500.00, 5),
            ('Бор твердосплавный', 'BR-004', 'шт', 450.00, 30),
            ('Игла 30G', 'IG-005', 'шт', 15.00, 100),
            ('Стоматологическая пленка', 'PL-006', 'уп', 1200.00, 3),
            ('Перчатки нитриловые', 'PR-007', 'пар', 8.00, 200),
            ('Маска медицинская', 'MS-008', 'шт', 5.00, 150),
            ('Салфетки марлевые', 'SF-009', 'уп', 60.00, 25),
            ('Анестезия артикаин', 'AN-010', 'шт', 190.00, 40),
        ]

        materials = []
        for name, article, unit, price, min_stock in materials_data:
            material = Material(
                name=name,
                article=article,
                unit=unit,
                price=price,
                min_stock=min_stock
            )
            db.session.add(material)
            materials.append(material)
        db.session.commit()

        # Создаем остатки для зон
        stock_zone = Zone.query.filter_by(name='Центральный склад').first()
        cabinet_zones = Zone.query.filter(Zone.zone_type == 'cabinet').all()

        for material in materials:
            if stock_zone:
                balance = StockBalance(
                    material_id=material.id,
                    zone_id=stock_zone.id,
                    balance=random.randint(15, 50)
                )
                db.session.add(balance)

            for cabinet in cabinet_zones[:2]:
                balance = StockBalance(
                    material_id=material.id,
                    zone_id=cabinet.id,
                    balance=random.randint(3, 15)
                )
                db.session.add(balance)

        db.session.commit()

        # Создаем тестовую медсестру
        if not User.query.filter_by(username='nurse').first():
            nurse = User(
                username='nurse',
                email='nurse@clinic.ru',
                full_name='Анна Петрова',
                role='nurse'
            )
            nurse.set_password('nurse123')
            db.session.add(nurse)
            db.session.commit()
            print('✅ Медсестра создана: nurse / nurse123')


class InventoryService:
    def __init__(self, db_instance):
        self.db = db_instance

    def get_zone_for_today(self):
        """Получить зону для инвентаризации на сегодня"""
        subquery = db.session.query(
            Inventory.zone_id,
            db.func.max(Inventory.finished_at).label('last_inventory')
        ).filter(Inventory.status == 'completed').group_by(Inventory.zone_id).subquery()

        zones = db.session.query(
            Zone,
            subquery.c.last_inventory
        ).outerjoin(
            subquery,
            Zone.id == subquery.c.zone_id
        ).order_by(
            db.func.coalesce(subquery.c.last_inventory, datetime(2000, 1, 1)).asc()
        ).filter(Zone.zone_type != 'sterilization')

        zone = zones.first()
        if zone:
            return zone[0]
        return None

    def create_inventory(self, zone_id, nurse_name, user_id=None):
        """Создать инвентаризацию"""
        existing = Inventory.query.filter_by(
            zone_id=zone_id,
            status='in_progress'
        ).first()

        if existing:
            return existing

        balances = StockBalance.query.filter_by(zone_id=zone_id).all()
        if not balances:
            return None

        inventory = Inventory(
            zone_id=zone_id,
            created_by_name=nurse_name,
            created_by_id=user_id,
            status='in_progress'
        )
        db.session.add(inventory)
        db.session.flush()

        for balance in balances:
            item = InventoryItem(
                inventory_id=inventory.id,
                material_id=balance.material_id,
                expected_balance=balance.balance,
                is_counted=False
            )
            db.session.add(item)

        db.session.commit()
        return inventory

    def get_inventory_items(self, inventory_id):
        """Получить все строки инвентаризации"""
        items = InventoryItem.query.filter_by(inventory_id=inventory_id).all()
        return [item.to_dict() for item in items]

    def count_item(self, inventory_id, material_id, actual_balance, reason=None):
        """Пересчитать материал"""
        item = InventoryItem.query.filter_by(
            inventory_id=inventory_id,
            material_id=material_id
        ).first()

        if not item:
            return None

        item.actual_balance = actual_balance
        item.is_counted = True
        item.discrepancy_reason = reason
        item.counted_at = datetime.utcnow()

        inventory = Inventory.query.get(inventory_id)
        if inventory:
            balance = StockBalance.query.filter_by(
                material_id=material_id,
                zone_id=inventory.zone_id
            ).first()
            if balance:
                balance.balance = actual_balance

        db.session.commit()
        return item.to_dict()

    def complete_inventory(self, inventory_id):
        """Завершить инвентаризацию"""
        inventory = Inventory.query.get(inventory_id)
        if not inventory:
            return None

        inventory.status = 'completed'
        inventory.finished_at = datetime.utcnow()
        db.session.commit()
        return inventory

    def get_inventory_report(self, inventory_id):
        """Получить отчет по инвентаризации"""
        inventory = Inventory.query.get(inventory_id)
        if not inventory:
            return None

        items = InventoryItem.query.filter_by(inventory_id=inventory_id).all()

        report = {
            'inventory_id': inventory.id,
            'zone_name': inventory.zone.name if inventory.zone else 'Unknown',
            'total_items': len(items),
            'counted_items': sum(1 for item in items if item.is_counted),
            'differences': [],
            'total_loss': 0.0
        }

        for item in items:
            if item.is_counted and item.actual_balance is not None:
                diff = item.actual_balance - item.expected_balance
                loss = abs(diff) * (item.material.price or 0) if diff < 0 else 0
                report['total_loss'] += loss

                if abs(diff) > 0.01:
                    report['differences'].append({
                        'material_name': item.material.name if item.material else 'Unknown',
                        'article': item.material.article if item.material else '',
                        'expected': item.expected_balance,
                        'actual': item.actual_balance,
                        'difference': diff,
                        'reason': item.discrepancy_reason or 'Не указана',
                        'loss': loss
                    })

        return report

    def get_inventory_history(self, limit=10):
        """Получить историю инвентаризаций"""
        inventories = Inventory.query.filter_by(
            status='completed'
        ).order_by(
            Inventory.finished_at.desc()
        ).limit(limit).all()

        return [inv.to_dict() for inv in inventories]

    def get_all_zones(self):
        """Получить все зоны"""
        zones = Zone.query.filter(Zone.zone_type != 'sterilization').all()
        return [zone.to_dict() for zone in zones]

    def get_all_materials(self):
        """Получить все материалы"""
        materials = Material.query.all()
        return [material.to_dict() for material in materials]


class InventoryItem:
    pass


class Inventory:
    pass


def db():
    return None