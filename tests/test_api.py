def reg(client, username, password, role):
    return client.post("/register", json={"username": username, "password": password, "role": role})

def login(client, username, password):
    return client.post("/login", json={"username": username, "password": password})

def headers(token):
    return {"Authorization": f"Bearer {token}"}

def test_1_register(client):
    assert reg(client, "p1", "123", "passenger").status_code == 200
    assert reg(client, "d1", "123", "driver").status_code == 200

def test_2_login(client):
    reg(client, "p1", "123", "passenger")
    r = login(client, "p1", "123")
    assert r.status_code == 200
    assert "access_token" in r.json()
    r2 = login(client, "p1", "wrong")
    assert r2.status_code == 401

def test_3_create_order(client):
    reg(client, "p1", "123", "passenger")
    token = login(client, "p1", "123").json()["access_token"]
    r = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(token))
    assert r.status_code == 200
    assert r.json()["status"] == "new"

def test_4_driver_cannot_create(client):
    reg(client, "d1", "123", "driver")
    token = login(client, "d1", "123").json()["access_token"]
    r = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(token))
    assert r.status_code == 403

def test_5_driver_offer(client):
    reg(client, "p1", "123", "passenger")
    reg(client, "d1", "123", "driver")
    p_token = login(client, "p1", "123").json()["access_token"]
    order = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(p_token)).json()
    d_token = login(client, "d1", "123").json()["access_token"]
    r = client.post(f"/orders/{order['id']}/offers", json={"price": 120, "arrival_time": "5"}, headers=headers(d_token))
    assert r.status_code == 200

def test_6_duplicate_offer(client):
    reg(client, "p1", "123", "passenger")
    reg(client, "d1", "123", "driver")
    p_token = login(client, "p1", "123").json()["access_token"]
    order = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(p_token)).json()
    d_token = login(client, "d1", "123").json()["access_token"]
    h = headers(d_token)
    client.post(f"/orders/{order['id']}/offers", json={"price": 120, "arrival_time": "5"}, headers=h)
    r = client.post(f"/orders/{order['id']}/offers", json={"price": 130, "arrival_time": "5"}, headers=h)
    assert r.status_code == 400

def test_7_passenger_cannot_offer(client):
    reg(client, "p1", "123", "passenger")
    p_token = login(client, "p1", "123").json()["access_token"]
    order = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(p_token)).json()
    r = client.post(f"/orders/{order['id']}/offers", json={"price": 120, "arrival_time": "5"}, headers=headers(p_token))
    assert r.status_code == 403

def test_8_sse(client):
    reg(client, "d1", "123", "driver")
    token = login(client, "d1", "123").json()["access_token"]
    r = client.get(f"/sse?token={token}")
    assert r.status_code == 200

def test_9_choose_driver(client):
    reg(client, "p1", "123", "passenger")
    reg(client, "d1", "123", "driver")
    p_token = login(client, "p1", "123").json()["access_token"]
    order = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(p_token)).json()
    d_token = login(client, "d1", "123").json()["access_token"]
    offer = client.post(f"/orders/{order['id']}/offers", json={"price": 120, "arrival_time": "5"}, headers=headers(d_token))
    offer_id = 1
    r = client.post(f"/orders/{order['id']}/choose", json={"offer_id": offer_id}, headers=headers(p_token))
    assert r.status_code == 200

def test_10_sse_after_choose(client):
    reg(client, "d1", "123", "driver")
    token = login(client, "d1", "123").json()["access_token"]
    r = client.get(f"/sse?token={token}")
    assert r.status_code == 200

def test_11_cancel_order(client):
    reg(client, "p1", "123", "passenger")
    reg(client, "d1", "123", "driver")
    p_token = login(client, "p1", "123").json()["access_token"]
    order = client.post("/orders", json={"from_addr": "A", "to_addr": "B", "price": 100}, headers=headers(p_token)).json()
    r = client.post(f"/orders/{order['id']}/cancel", headers=headers(p_token))
    assert r.status_code == 200
    d_token = login(client, "d1", "123").json()["access_token"]
    r2 = client.post(f"/orders/{order['id']}/offers", json={"price": 120, "arrival_time": "5"}, headers=headers(d_token))
    assert r2.status_code == 400