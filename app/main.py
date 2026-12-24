import json
import logging
from datetime import datetime, timedelta

from flask import Blueprint, render_template, request, jsonify, current_app, Response, redirect, url_for
from flask_login import login_required, current_user

from .models import get_or_create_day, update_day_hour, HOURS

logger = logging.getLogger(__name__)
main_bp = Blueprint('main', __name__)


def _parse_date(date_str):
    if date_str:
        try:
            return datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    return datetime.now().date()


@main_bp.route('/')
@login_required
def index():
    date_obj = _parse_date(request.args.get('date'))
    doc = get_or_create_day(date_obj)
    return render_template(
        'index.html',
        date=date_obj,
        hours=doc.get('hours', {}),
        hours_list=HOURS,
        categories=current_app.config['CATEGORIES'],
        timedelta=timedelta,
    )


@main_bp.route('/yesterday')
@login_required
def yesterday():
    date_obj = datetime.now().date() - timedelta(days=1)
    return redirect(url_for('main.index', date=date_obj.strftime('%Y-%m-%d')))


@main_bp.route('/prompt')
@login_required
def prompt():
    date_obj = _parse_date(request.args.get('date'))
    doc = get_or_create_day(date_obj)

    hours = {}
    for hour, entry in sorted((doc.get('hours') or {}).items()):
        if isinstance(entry, dict) and (entry.get('note') or '').strip():
            hours[hour] = {
                'category': entry.get('category', 'personal'),
                'note': entry['note'].strip(),
            }

    prompt_data = {
        'date': date_obj.strftime('%Y-%m-%d'),
        'hours': hours,
    }

    response = Response(
        json.dumps(prompt_data, ensure_ascii=False, indent=4),
        mimetype='application/json',
    )
    response.headers['Content-Disposition'] = (
        f"attachment; filename=diary-{date_obj.strftime('%Y-%m-%d')}.json"
    )
    return response


@main_bp.route('/update', methods=['POST'])
@login_required
def update():
    try:
        data = request.get_json(silent=True) or {}
        date_str = data.get('date')

        if not date_str:
            logger.warning("Missing fields from %s: %s", request.remote_addr, data)
            return jsonify({'success': False, 'message': 'Недостаточно данных'}), 400

        date_obj = _parse_date(date_str)

        if 'hour' in data:
            hour = data.get('hour')
            category = data.get('category') or 'personal'
            note = (data.get('note') or '').strip()

            if hour not in HOURS:
                logger.warning("Invalid hour %s from %s", hour, request.remote_addr)
                return jsonify({'success': False, 'message': 'Неверный час'}), 400

            if category not in current_app.config['CATEGORIES']:
                logger.warning("Invalid category %s from %s", category, request.remote_addr)
                return jsonify({'success': False, 'message': 'Неверная категория'}), 400

            update_day_hour(date_obj, hour, category, note)
            logger.info("Updated hour %s (%s) for %s by %s: %.50s",
                        hour, category, date_str, current_user.id, note)
        else:
            return jsonify({'success': False, 'message': 'Недостаточно данных'}), 400

        return jsonify({'success': True})
    except Exception as e:
        logger.exception("Error in /update: %s", e)
        return jsonify({'success': False, 'message': 'Internal error'}), 500
