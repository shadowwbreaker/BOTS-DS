from flask import Flask, render_template, jsonify, request
import sqlite3
import os
from datetime import datetime, timedelta
import json

app = Flask(__name__)


def get_db_connection():
    """Get database connection"""
    conn = sqlite3.connect('bot_data.db')
    conn.row_factory = sqlite3.Row
    return conn


@app.route('/')
def index():
    """Main dashboard page"""
    return render_template('index.html')


@app.route('/api/stats')
def get_stats():
    """Get bot statistics"""
    conn = get_db_connection()

    stats = {
        'guilds': {},
        'tickets': {},
        'voice_channels': {},
        'overview': {}
    }

    # Guild statistics
    cursor = conn.execute('SELECT COUNT(*) as count FROM guild_settings')
    stats['overview']['total_guilds'] = cursor.fetchone()['count']

    # Ticket statistics
    cursor = conn.execute('''
        SELECT status, COUNT(*) as count 
        FROM tickets 
        GROUP BY status
    ''')
    stats['tickets'] = {row['status']: row['count'] for row in cursor.fetchall()}

    # Voice channel statistics
    cursor = conn.execute('SELECT COUNT(*) as count FROM temp_channels')
    stats['voice_channels']['active'] = cursor.fetchone()['count']

    cursor = conn.execute('SELECT COUNT(*) as count FROM voice_creators')
    stats['voice_channels']['configured'] = cursor.fetchone()['count']

    # Recent activity (last 7 days)
    week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S')

    cursor = conn.execute('''
        SELECT COUNT(*) as count FROM tickets 
        WHERE created_at > ?
    ''', (week_ago,))
    stats['overview']['recent_tickets'] = cursor.fetchone()['count']

    conn.close()

    return jsonify(stats)


@app.route('/api/guilds')
def get_guilds():
    """Get list of all guilds"""
    conn = get_db_connection()

    cursor = conn.execute('''
        SELECT gs.guild_id, 
               (SELECT COUNT(*) FROM tickets t WHERE t.guild_id = gs.guild_id AND t.status = 'open') as open_tickets,
               (SELECT COUNT(*) FROM temp_channels tc WHERE tc.guild_id = gs.guild_id) as active_voice_channels,
               (SELECT COUNT(*) FROM voice_creators vc WHERE vc.guild_id = gs.guild_id) as voice_configured
        FROM guild_settings gs
    ''')

    guilds = []
    for row in cursor.fetchall():
        guilds.append({
            'id': row['guild_id'],
            'open_tickets': row['open_tickets'],
            'active_voice_channels': row['active_voice_channels'],
            'voice_configured': bool(row['voice_configured'])
        })

    conn.close()

    return jsonify(guilds)


@app.route('/api/guild/<int:guild_id>')
def get_guild_details(guild_id):
    """Get detailed information about a specific guild"""
    conn = get_db_connection()

    # Guild basic info
    cursor = conn.execute(
        'SELECT * FROM guild_settings WHERE guild_id = ?',
        (guild_id,)
    )
    guild_info = cursor.fetchone()

    if not guild_info:
        return jsonify({'error': 'Guild not found'}), 404

    # Voice system configuration
    cursor = conn.execute(
        'SELECT * FROM voice_creators WHERE guild_id = ?',
        (guild_id,)
    )
    voice_config = cursor.fetchone()

    # Recent tickets
    cursor = conn.execute('''
        SELECT * FROM tickets 
        WHERE guild_id = ? 
        ORDER BY created_at DESC 
        LIMIT 10
    ''', (guild_id,))

    recent_tickets = []
    for row in cursor.fetchall():
        recent_tickets.append(dict(row))

    # Active voice channels
    cursor = conn.execute('''
        SELECT * FROM temp_channels 
        WHERE guild_id = ?
    ''', (guild_id,))

    active_channels = []
    for row in cursor.fetchall():
        active_channels.append(dict(row))

    conn.close()

    return jsonify({
        'guild_info': dict(guild_info),
        'voice_config': dict(voice_config) if voice_config else None,
        'recent_tickets': recent_tickets,
        'active_channels': active_channels
    })


@app.route('/api/backup', methods=['POST'])
def create_backup():
    """Create database backup"""
    try:
        backup_file = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"

        # Copy database file
        with open('bot_data.db', 'rb') as original:
            with open(f'backups/{backup_file}', 'wb') as backup:
                backup.write(original.read())

        return jsonify({'success': True, 'backup_file': backup_file})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


if __name__ == '__main__':
    # Create backups directory if it doesn't exist
    os.makedirs('backups', exist_ok=True)
    os.makedirs('templates', exist_ok=True)

    app.run(host='localhost', port=5000, debug=False)