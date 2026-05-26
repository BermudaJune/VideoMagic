from fastapi.testclient import TestClient

from videomagic import create_app


def test_sms_login_and_admin_manual_coin_update():
    app = create_app()
    client = TestClient(app)

    # SMS send + login as normal user
    sms_send = client.post('/api/auth/sms/send', data={'phone': '13900000001'})
    assert sms_send.status_code == 200
    code = sms_send.json().get('debug_code')
    assert code

    sms_login = client.post('/api/auth/sms/login', data={'phone': '13900000001', 'code': code})
    assert sms_login.status_code == 200
    user_token = sms_login.json()['access_token']
    user_headers = {'Authorization': f'Bearer {user_token}'}

    me = client.get('/api/users/me', headers=user_headers)
    assert me.status_code == 200
    user_id = me.json()['user']['id']

    # Admin sms login
    admin_send = client.post('/api/auth/sms/send', data={'phone': '13800000001'})
    admin_code = admin_send.json().get('debug_code')
    admin_login = client.post('/api/auth/sms/login', data={'phone': '13800000001', 'code': admin_code})
    assert admin_login.status_code == 200
    admin_token = admin_login.json()['access_token']
    admin_headers = {'Authorization': f'Bearer {admin_token}'}

    # Admin add coins
    upd = client.post(
        f'/api/admin/users/{user_id}/coins',
        headers=admin_headers,
        data={'delta_coins': '15', 'note': 'test_add'},
    )
    assert upd.status_code == 200
    assert upd.json()['user']['coins'] >= 15

    # User can see new balance
    me_after = client.get('/api/users/me', headers=user_headers)
    assert me_after.status_code == 200
    assert me_after.json()['user']['coins'] >= 15


def test_payment_info_public():
    app = create_app()
    client = TestClient(app)
    resp = client.get('/api/payment/info')
    assert resp.status_code == 200
    assert resp.json()['ok'] is True
    assert 'qr_image_url' in resp.json()
