from fastapi.testclient import TestClient

from videomagic import create_app


def test_qa_ask_has_frontend_friendly_shape():
    app = create_app()
    client = TestClient(app)

    resp = client.post('/api/v1/qa/ask', json={'question': 'What framework is used in this project?'})
    assert resp.status_code == 200

    body = resp.json()
    assert 'answer' in body
    assert 'sources' in body
    assert 'used_tool' in body
    assert isinstance(body['sources'], list)


def test_qa_user_tool_for_balance_question():
    app = create_app()
    client = TestClient(app)

    sms = client.post('/api/auth/sms/send', data={'phone': '13911112222'})
    code = sms.json().get('debug_code')
    login = client.post('/api/auth/sms/login', data={'phone': '13911112222', 'code': code})
    token = login.json()['access_token']
    user_id = login.json()['user']['id']

    resp = client.post(
        '/api/v1/qa/ask',
        json={'question': '我的余额还有多少？', 'user_id': user_id},
        headers={'Authorization': f'Bearer {token}'},
    )
    assert resp.status_code == 200
    assert resp.json()['used_tool'] == 'get_user_info'
