import os
os.environ.setdefault('SECRET_KEY', 'test')
os.environ.setdefault('USERNAME', 'admin')
os.environ.setdefault('PASSWORD_HASH', 'x')

from app import create_app
from app.models import HOURS


def test_app_creates():
    app = create_app()
    assert app is not None
    assert 'auth.login' in app.view_functions
    assert 'main.index' in app.view_functions


def test_categories_are_personal_and_work():
    app = create_app()
    assert set(app.config['CATEGORIES']) == {'personal', 'work'}


def test_hours_cover_day():
    assert HOURS[0] == '07:00'
    assert HOURS[-1] == '23:00'
    assert len(HOURS) == 17
