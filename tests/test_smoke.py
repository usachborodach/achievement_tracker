import os
from datetime import datetime
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

os.environ.setdefault('SECRET_KEY', 'test')
os.environ.setdefault('USERNAME', 'admin')
os.environ.setdefault('PASSWORD_HASH', 'x')

from app import create_app
from app.models import HOURS, User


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


def test_yesterday_redirects_to_previous_day():
    app = create_app()
    client = app.test_client()

    with patch('flask_login.utils._get_user', return_value=User('admin')), \
            patch('app.main.datetime') as datetime_mock:
        datetime_mock.now.return_value = datetime(2026, 12, 24, 12)
        response = client.get('/yesterday')

    assert response.status_code == 302
    redirect_url = urlparse(response.location)
    assert redirect_url.path == '/'
    assert parse_qs(redirect_url.query) == {'date': ['2026-12-23']}
