from datetime import date

def test_auth_registration_and_login(client):
    # 1. Register
    reg_res = client.post("/api/auth/register", json={
        "name": "Alex Smith",
        "email": "alex@example.com",
        "password": "securepassword",
        "currency": "USD"
    })
    assert reg_res.status_code == 201
    data = reg_res.get_json()["data"]
    assert data["user"]["email"] == "alex@example.com"
    assert data["user"]["currency"] == "USD"
    assert "token" in data

    # 2. Duplicate registration fails
    dup_res = client.post("/api/auth/register", json={
        "name": "Alex Duplicate",
        "email": "alex@example.com",
        "password": "securepassword"
    })
    assert dup_res.status_code == 409

    # 3. Login
    login_res = client.post("/api/auth/login", json={
        "email": "alex@example.com",
        "password": "securepassword"
    })
    assert login_res.status_code == 200
    assert "token" in login_res.get_json()["data"]

    # 4. Wrong password
    bad_login = client.post("/api/auth/login", json={
        "email": "alex@example.com",
        "password": "wrongpassword"
    })
    assert bad_login.status_code == 401

    # 5. Unauthenticated reset without token is rejected
    unauth_reset = client.post("/api/auth/reset-password", json={
        "email": "alex@example.com",
        "new_password": "newsuperpassword123"
    })
    assert unauth_reset.status_code == 400

    # 6. Forgot-password returns generic 200 (no email enumeration)
    forgot_res = client.post("/api/auth/forgot-password", json={
        "email": "nonexistent@example.com"
    })
    assert forgot_res.status_code == 200

    # 7. Token-verified password reset succeeds and revokes old tokens
    from app.models.user import User
    from app.utils.auth_decorator import generate_password_reset_token
    with client.application.app_context():
        user = User.query.filter_by(email="alex@example.com").first()
        reset_token = generate_password_reset_token(user.id, user.token_version)

    reset_res = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": "newsuperpassword123"
    })
    assert reset_res.status_code == 200

    # Reusing the same reset token fails
    reuse_res = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": "anotherpassword123"
    })
    assert reuse_res.status_code == 400

    # 8. Login with new password
    new_login = client.post("/api/auth/login", json={
        "email": "alex@example.com",
        "password": "newsuperpassword123"
    })
    assert new_login.status_code == 200

    # 9. Logout revokes access token
    token = new_login.get_json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_default_categories_seeded_and_crud(client, auth_headers):
    # 1. Check categories were seeded
    cat_res = client.get("/api/categories", headers=auth_headers)
    assert cat_res.status_code == 200
    categories = cat_res.get_json()["data"]
    assert len(categories) > 0
    expense_cats = [c for c in categories if c["type"] == "expense"]
    income_cats = [c for c in categories if c["type"] == "income"]
    assert len(expense_cats) >= 8
    assert len(income_cats) >= 5

    # 2. Create custom category
    new_cat_res = client.post("/api/categories", headers=auth_headers, json={
        "name": "Crypto Mining",
        "type": "income",
        "icon": "Cpu",
        "color": "#10B981"
    })
    assert new_cat_res.status_code == 201
    created_id = new_cat_res.get_json()["data"]["category"]["id"]

    # 3. Update category
    upd_res = client.put(f"/api/categories/{created_id}", headers=auth_headers, json={
        "name": "Cloud Mining",
        "color": "#06B6D4"
    })
    assert upd_res.status_code == 200
    assert upd_res.get_json()["data"]["category"]["name"] == "Cloud Mining"

    # 4. Delete category
    del_res = client.delete(f"/api/categories/{created_id}", headers=auth_headers)
    assert del_res.status_code == 200

def test_transactions_crud_and_budget_calculation(client, auth_headers):
    # 1. Fetch Food & Dining expense category and Salary income category
    cat_res = client.get("/api/categories", headers=auth_headers)
    categories = cat_res.get_json()["data"]
    food_cat = next(c for c in categories if c["name"] == "Food & Dining")
    salary_cat = next(c for c in categories if c["name"] == "Salary")

    today_str = date.today().strftime("%Y-%m-%d")

    # 2. Add Salary income
    inc_res = client.post("/api/transactions", headers=auth_headers, json={
        "title": "Monthly Software Engineering Salary",
        "category_id": salary_cat["id"],
        "type": "income",
        "amount": 75000.0,
        "transaction_date": today_str
    })
    assert inc_res.status_code == 201

    # 3. Add Food Expense
    exp_res = client.post("/api/transactions", headers=auth_headers, json={
        "title": "Grocery Supermarket",
        "category_id": food_cat["id"],
        "type": "expense",
        "amount": 4500.0,
        "transaction_date": today_str
    })
    assert exp_res.status_code == 201

    # 4. Set Budget for Food & Dining
    cur_month = date.today().month
    cur_year = date.today().year
    b_res = client.post("/api/budgets", headers=auth_headers, json={
        "category_id": food_cat["id"],
        "amount": 10000.0,
        "month": cur_month,
        "year": cur_year
    })
    assert b_res.status_code == 200

    # 5. Fetch Budgets and verify spent amount & remaining calculation
    get_b_res = client.get(f"/api/budgets?month={cur_month}&year={cur_year}", headers=auth_headers)
    assert get_b_res.status_code == 200
    b_data = get_b_res.get_json()["data"]
    assert b_data["summary"]["total_budgeted"] == 10000.0
    assert b_data["summary"]["total_spent"] == 4500.0
    assert b_data["summary"]["total_remaining"] == 5500.0
    assert b_data["summary"]["overall_percentage_used"] == 45.0

    # 6. Verify Dashboard Summary
    dash_res = client.get("/api/dashboard/summary", headers=auth_headers)
    assert dash_res.status_code == 200
    d_data = dash_res.get_json()["data"]
    assert d_data["lifetime"]["total_income"] == 75000.0
    assert d_data["lifetime"]["total_expense"] == 4500.0
    assert d_data["lifetime"]["total_balance"] == 70500.0

    # 7. Test Transaction Search & Filtering
    filter_res = client.get("/api/transactions?type=expense&search=Grocery", headers=auth_headers)
    assert filter_res.status_code == 200
    items = filter_res.get_json()["data"]["transactions"]
    assert len(items) == 1
    assert items[0]["title"] == "Grocery Supermarket"

def test_savings_goals_and_deposits(client, auth_headers):
    # 1. Create a savings goal
    create_res = client.post("/api/savings/goals", headers=auth_headers, json={
        "title": "Emergency Fund",
        "target_amount": 100000.0,
        "initial_amount": 20000.0,
        "color": "#10B981",
        "icon": "ShieldCheck"
    })
    assert create_res.status_code == 201
    goal = create_res.get_json()["data"]["goal"]
    assert goal["title"] == "Emergency Fund"
    assert goal["current_amount"] == 20000.0
    assert goal["percentage_completed"] == 20.0
    goal_id = goal["id"]

    # 2. Add deposit
    deposit_res = client.post(f"/api/savings/goals/{goal_id}/deposit", headers=auth_headers, json={
        "amount": 15000.0,
        "note": "Bonus allocation"
    })
    assert deposit_res.status_code == 201
    updated_goal = deposit_res.get_json()["data"]["goal"]
    assert updated_goal["current_amount"] == 35000.0
    assert updated_goal["percentage_completed"] == 35.0

    # 3. List goals summary
    list_res = client.get("/api/savings/goals", headers=auth_headers)
    assert list_res.status_code == 200
    summary = list_res.get_json()["data"]["summary"]
    assert summary["total_goals"] == 1
    assert summary["total_target"] == 100000.0
    assert summary["total_saved"] == 35000.0

def test_profile_update_email_and_name(client, auth_headers):
    # Update name and email
    upd_res = client.put("/api/auth/profile", headers=auth_headers, json={
        "name": "Jane Updated",
        "email": "jane.updated@example.com"
    })
    assert upd_res.status_code == 200
    user = upd_res.get_json()["data"]["user"]
    assert user["name"] == "Jane Updated"
    assert user["email"] == "jane.updated@example.com"


def test_security_and_validation_regressions(client, auth_headers):
    cat_res = client.get("/api/categories", headers=auth_headers)
    categories = cat_res.get_json()["data"]
    food_cat = next(c for c in categories if c["name"] == "Food & Dining")

    # 1. NaN / Infinity / non-string inputs rejected with 400 (not 500)
    for bad_amt in ["NaN", "Infinity", "-Infinity", "1e20", True]:
        res = client.post("/api/transactions", headers=auth_headers, json={
            "title": "Bad Amount",
            "category_id": food_cat["id"],
            "type": "expense",
            "amount": bad_amt,
        })
        assert res.status_code == 400

    non_str = client.post("/api/transactions", headers=auth_headers, json={
        "title": 12345,
        "category_id": food_cat["id"],
        "type": "expense",
        "amount": 100,
    })
    assert non_str.status_code == 400

    # 2. Updating transaction type without matching category is rejected
    tx_res = client.post("/api/transactions", headers=auth_headers, json={
        "title": "Lunch",
        "category_id": food_cat["id"],
        "type": "expense",
        "amount": 250.55,
    })
    assert tx_res.status_code == 201
    tx_id = tx_res.get_json()["data"]["transaction"]["id"]

    mismatch_res = client.put(f"/api/transactions/{tx_id}", headers=auth_headers, json={
        "type": "income",
    })
    assert mismatch_res.status_code == 400

    # 3. Invalid currency and hex color rejected
    assert client.put("/api/auth/profile", headers=auth_headers, json={"currency": "FAKE"}).status_code == 400
    assert client.post("/api/categories", headers=auth_headers, json={
        "name": "Bad Color",
        "type": "expense",
        "color": "not-a-hex",
    }).status_code == 400

    # 4. Invalid initial_amount in savings goal returns 400 instead of silently defaulting to 0
    assert client.post("/api/savings/goals", headers=auth_headers, json={
        "title": "Goal",
        "target_amount": 1000,
        "initial_amount": "abc",
    }).status_code == 400

    # 5. Invalid date filters and budget periods return 400
    assert client.get("/api/transactions?start_date=not-a-date", headers=auth_headers).status_code == 400
    assert client.get("/api/budgets?month=13&year=2026", headers=auth_headers).status_code == 400
    assert client.get("/api/dashboard/category-breakdown?type=invalid", headers=auth_headers).status_code == 400
