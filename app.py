# app.py
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session
from flask_migrate import Migrate
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SelectField
from wtforms.validators import DataRequired, Email, Length, EqualTo
from models import db, User, Material, Zone, StockBalance, Inventory, InventoryItem
from database import DatabaseManager, InventoryService
import os
from datetime import datetime
from werkzeug.security import generate_password_hash

app = Flask(__name__)

# Конфигурация
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production-12345'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///../instance/inventory.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['REMEMBER_COOKIE_DURATION'] = 3600  # 1 час

# Инициализация БД
db.init_app(app)
migrate = Migrate(app, db)

# Инициализация Login Manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Пожалуйста, войдите в систему'
login_manager.login_message_category = 'warning'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# Создание таблиц
with app.app_context():
    db.create_all()
    # Создание администратора по умолчанию
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            email='admin@clinic.ru',
            full_name='Главный администратор',
            role='admin'
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print('✅ Администратор создан: admin / admin123')

# Инициализация данных
db_manager = DatabaseManager(app)
inventory_service = InventoryService(db)


# ============================================
# ФОРМЫ ДЛЯ АВТОРИЗАЦИИ
# ============================================

class LoginForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    remember = BooleanField('Запомнить меня')


class RegistrationForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    full_name = StringField('Полное имя', validators=[DataRequired()])
    password = PasswordField('Пароль', validators=[DataRequired(), Length(min=6)])
    password_confirm = PasswordField('Подтвердите пароль', validators=[
        DataRequired(), EqualTo('password', message='Пароли должны совпадать')
    ])
    role = SelectField('Роль', choices=[
        ('nurse', 'Старшая медсестра'),
        ('admin', 'Администратор')
    ])


# ============================================
# МАРШРУТЫ АВТОРИЗАЦИИ
# ============================================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data) and user.is_active:
            login_user(user, remember=form.remember.data)
            user.last_login = datetime.utcnow()
            db.session.commit()

            # Перенаправление на страницу, с которой пришли
            next_page = request.args.get('next')
            flash(f'Добро пожаловать, {user.full_name}!', 'success')
            return redirect(next_page or url_for('index'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')

    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
@login_required
def register():
    # Только администратор может создавать пользователей
    if current_user.role != 'admin':
        flash('Доступ запрещен. Только администратор может создавать пользователей', 'danger')
        return redirect(url_for('index'))

    form = RegistrationForm()
    if form.validate_on_submit():
        # Проверка на существование пользователя
        if User.query.filter_by(username=form.username.data).first():
            flash('Пользователь с таким именем уже существует', 'danger')
            return render_template('register.html', form=form)

        if User.query.filter_by(email=form.email.data).first():
            flash('Пользователь с таким email уже существует', 'danger')
            return render_template('register.html', form=form)

        user = User(
            username=form.username.data,
            email=form.email.data,
            full_name=form.full_name.data,
            role=form.role.data
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        flash(f'Пользователь {user.full_name} успешно создан!', 'success')
        return redirect(url_for('users_list'))

    return render_template('register.html', form=form)


@app.route('/users')
@login_required
def users_list():
    if current_user.role != 'admin':
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('index'))

    users = User.query.all()
    return render_template('users.html', users=users)


@app.route('/user/<int:user_id>/toggle')
@login_required
def toggle_user(user_id):
    if current_user.role != 'admin':
        return jsonify({'error': 'Доступ запрещен'}), 403

    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404

    if user.id == current_user.id:
        return jsonify({'error': 'Нельзя отключить самого себя'}), 400

    user.is_active = not user.is_active
    db.session.commit()

    return jsonify({'success': True, 'is_active': user.is_active})


@app.route('/user/<int:user_id>/delete')
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        return jsonify({'error': 'Доступ запрещен'}), 403

    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404

    if user.id == current_user.id:
        return jsonify({'error': 'Нельзя удалить самого себя'}), 400

    db.session.delete(user)
    db.session.commit()

    return jsonify({'success': True})


# ============================================
# ОСНОВНЫЕ МАРШРУТЫ (с защитой)
# ============================================

@app.route('/')
@login_required
def index():
    """Главная страница"""
    return render_template('index.html')


@app.route('/api/zones')
@login_required
def get_zones():
    """Получить все зоны"""
    zones = inventory_service.get_all_zones()
    return jsonify(zones)


@app.route('/api/zone/today')
@login_required
def get_today_zone():
    """Получить зону для сегодняшней инвентаризации"""
    zone = inventory_service.get_zone_for_today()
    if zone:
        return jsonify(zone.to_dict())
    return jsonify({'error': 'Нет доступных зон'}), 404


@app.route('/api/inventory/create', methods=['POST'])
@login_required
def create_inventory():
    """Создать новую инвентаризацию"""
    data = request.json
    zone_id = data.get('zone_id')
    nurse_name = data.get('nurse_name', current_user.full_name)

    if not zone_id:
        return jsonify({'error': 'Не указана зона'}), 400

    inventory = inventory_service.create_inventory(
        zone_id,
        nurse_name,
        current_user.id if current_user.is_authenticated else None
    )
    if not inventory:
        return jsonify({'error': 'Не удалось создать инвентаризацию'}), 400

    items = inventory_service.get_inventory_items(inventory.id)

    return jsonify({
        'inventory_id': inventory.id,
        'zone_name': inventory.zone.name if inventory.zone else 'Unknown',
        'total_items': len(items),
        'items': items
    })


@app.route('/api/inventory/<int:inventory_id>')
@login_required
def get_inventory(inventory_id):
    """Получить текущую инвентаризацию"""
    items = inventory_service.get_inventory_items(inventory_id)
    inventory = Inventory.query.get(inventory_id)

    if not inventory:
        return jsonify({'error': 'Инвентаризация не найдена'}), 404

    return jsonify({
        'inventory_id': inventory.id,
        'zone_name': inventory.zone.name if inventory.zone else 'Unknown',
        'status': inventory.status,
        'total_items': len(items),
        'items': items
    })


@app.route('/api/inventory/<int:inventory_id>/item/<int:material_id>', methods=['PUT'])
@login_required
def update_inventory_item(inventory_id, material_id):
    """Обновить результат пересчета"""
    data = request.json
    actual_balance = data.get('actual_balance')
    reason = data.get('reason')

    if actual_balance is None:
        return jsonify({'error': 'Не указано фактическое количество'}), 400

    item = inventory_service.count_item(
        inventory_id,
        material_id,
        float(actual_balance),
        reason
    )

    if not item:
        return jsonify({'error': 'Не удалось обновить'}), 404

    return jsonify(item)


@app.route('/api/inventory/<int:inventory_id>/complete', methods=['POST'])
@login_required
def complete_inventory_route(inventory_id):
    """Завершить инвентаризацию"""
    inventory = inventory_service.complete_inventory(inventory_id)
    if not inventory:
        return jsonify({'error': 'Инвентаризация не найдена'}), 404

    return jsonify(inventory.to_dict())


@app.route('/api/inventory/<int:inventory_id>/report')
@login_required
def get_inventory_report(inventory_id):
    """Получить отчет по инвентаризации"""
    report = inventory_service.get_inventory_report(inventory_id)
    if not report:
        return jsonify({'error': 'Отчет не найден'}), 404
    return jsonify(report)


@app.route('/api/inventory/history')
@login_required
def get_inventory_history():
    """Получить историю инвентаризаций"""
    limit = request.args.get('limit', 10, type=int)
    history = inventory_service.get_inventory_history(limit)
    return jsonify(history)


@app.route('/api/inventory/export/<int:inventory_id>')
@login_required
def export_inventory_report(inventory_id):
    """Экспорт отчета в Excel"""
    from excel_export import export_inventory_to_excel

    try:
        file_data = export_inventory_to_excel(inventory_id)
        return jsonify({
            'success': True,
            'filename': file_data['filename'],
            'data': file_data['base64']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/inventory/<int:inventory_id>')
@login_required
def inventory_page(inventory_id):
    """Страница инвентаризации"""
    return render_template('inventory.html', inventory_id=inventory_id)


@app.route('/report/<int:inventory_id>')
@login_required
def report_page(inventory_id):
    """Страница отчета"""
    return render_template('report.html', inventory_id=inventory_id)


@app.route('/history')
@login_required
def history_page():
    """Страница истории"""
    return render_template('history.html')


@app.route('/profile')
@login_required
def profile():
    """Профиль пользователя"""
    return render_template('profile.html', user=current_user)


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)