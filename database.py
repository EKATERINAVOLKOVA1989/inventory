# database.py (дополненный)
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
        # ... (остальные данные как раньше)

        # Создаем тестового пользователя-медсестру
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

    def create_inventory(self, zone_id, nurse_name, user_id=None):
        """Создать инвентаризацию с привязкой к пользователю"""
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

    # ... остальные методы остаются теми же