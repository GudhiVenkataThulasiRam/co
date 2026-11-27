import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as cw


def run_tests():
    c = cw.app.test_client()

    r_welcome = c.get("/")
    assert r_welcome.status_code == 200
    assert b"Welcome to Dashboard" in r_welcome.data
    assert b"11-189, SV Nagar, Tirupati" in r_welcome.data
    assert b"View Projects" not in r_welcome.data
    assert b"Submit a Project" not in r_welcome.data
    assert b"Contact Us" not in r_welcome.data
    assert b"/portal" in r_welcome.data
    assert b"/owner" not in r_welcome.data
    assert b"APEX" not in r_welcome.data

    r_cust = c.get("/portal")
    assert r_cust.status_code == 200
    assert b"Submit Your Project" in r_cust.data
    assert b"projectSearch" in r_cust.data
    assert b"clearSearchBtn" in r_cust.data
    assert b"/owner" not in r_cust.data
    assert b"APEX" not in r_cust.data

    r_owner_unauth = c.get("/owner")
    assert r_owner_unauth.status_code == 200
    assert b"Owner Sign In" in r_owner_unauth.data
    assert b"dashboardSection" not in r_owner_unauth.data
    assert b"Customer Site" not in r_owner_unauth.data

    assert c.get("/owner/reset-password").status_code == 200
    r_proj = c.get("/api/projects").get_json()
    assert isinstance(r_proj["projects"], list)
    r_stats = c.get("/api/stats").get_json()
    assert r_stats["total_projects"] == len(r_proj["projects"])

    # Verify unauthorized email cannot request password reset
    assert c.post("/api/owner/forgot-password", json={"email": "other@example.com"}).status_code == 403

    # Verify authorized email (thulasigv14@gmail.com) generates reset token & works end-to-end
    captured_links = []
    orig_sender = cw.send_reset_email

    def fake_send(recipient, link):
        assert recipient == "thulasigv14@gmail.com"
        captured_links.append(link)
        return True

    cw.send_reset_email = fake_send
    try:
        r_fp = c.post("/api/owner/forgot-password", json={"email": "thulasigv14@gmail.com"})
        assert r_fp.status_code == 200
        assert len(captured_links) == 1
        token = captured_links[0].split("token=")[1]
    finally:
        cw.send_reset_email = orig_sender

    # Reset password, verify login with new password, then restore default password
    assert c.post(
        "/api/owner/reset-password",
        json={"token": token, "new_password": "TempReset@999"},
    ).status_code == 200
    # Reusing the same token must fail
    assert c.post(
        "/api/owner/reset-password",
        json={"token": token, "new_password": "Another@999"},
    ).status_code == 400
    assert c.post(
        "/api/owner/login",
        json={"username": cw.DEFAULT_OWNER_USERNAME, "password": "TempReset@999"},
    ).status_code == 200

    # Restore original default password in DB for normal usage
    conn = cw.get_db()
    conn.execute(
        "UPDATE owner_account SET username = ?, password_hash = ? WHERE id = 1",
        (cw.DEFAULT_OWNER_USERNAME, cw.generate_password_hash(cw.DEFAULT_OWNER_PASSWORD)),
    )
    conn.execute("DELETE FROM password_resets")
    conn.commit()
    conn.close()
    c.post("/api/owner/logout")

    r_req = c.post(
        "/api/client-requests",
        json={
            "client_name": "Test Client",
            "email": "test@example.com",
            "phone": "9998887776",
            "project_title": "Eco Villa Build",
            "category": "Residential",
            "location": "Mysuru",
            "area_sqft": "3200 sq.ft",
            "estimated_budget": "$220K",
            "timeline": "8 Months",
            "requirements": "G+1 eco home with solar.",
        },
    )
    assert r_req.status_code == 201
    req_obj = r_req.get_json()["request"]
    req_id = req_obj["id"]
    ref = req_obj["reference_code"]
    assert ref.startswith("GVC-")

    r_track = c.get(f"/api/client-requests/track?ref={ref}")
    assert r_track.status_code == 200
    assert r_track.get_json()["request"]["status"] == "New"

    r_msg = c.post(
        "/api/contact",
        json={
            "name": "Visitor",
            "email": "v@example.com",
            "subject": "Site Inspection",
            "message": "Can we meet Friday?",
        },
    )
    assert r_msg.status_code == 201
    msg_id = r_msg.get_json()["id"]

    assert c.get("/api/owner/overview").status_code == 401
    assert c.post(
        "/api/owner/login",
        json={"username": cw.DEFAULT_OWNER_USERNAME, "password": cw.DEFAULT_OWNER_PASSWORD},
    ).status_code == 200
    r_owner_auth = c.get("/owner")
    assert r_owner_auth.status_code == 200
    assert b"dashboardSection" in r_owner_auth.data
    assert b"Customer Site" not in r_owner_auth.data
    assert b'href="/"' not in r_owner_auth.data
    assert c.get("/api/owner/overview").status_code == 200

    # Test multiple file upload and multi-image project creation + retrieval
    import io
    r_up = c.post(
        "/api/owner/upload",
        data={
            "files": [
                (io.BytesIO(b"<svg xmlns='http://www.w3.org/2000/svg'/>"), "site1.svg"),
                (io.BytesIO(b"<svg xmlns='http://www.w3.org/2000/svg'/>"), "site2.svg"),
            ]
        },
        content_type="multipart/form-data",
    )
    assert r_up.status_code == 201
    uploaded_urls = r_up.get_json()["image_urls"]
    assert len(uploaded_urls) == 2

    r_new_proj = c.post(
        "/api/owner/projects",
        json={
            "title": "Horizon Mall Annex",
            "category": "Infrastructure",
            "status": "Ongoing",
            "location": "Tirupati",
            "area_sqft": "45000 sq.ft",
            "budget": "4.5 Cr",
            "completion_year": "2026",
            "progress": 40,
            "description": "Infrastructure extension.",
            "images": uploaded_urls,
            "initial_milestone": "Foundation done",
        },
    )
    assert r_new_proj.status_code == 201
    new_pid = r_new_proj.get_json()["project"]["id"]
    assert len(r_new_proj.get_json()["project"]["images"]) == 2

    r_listed = [p for p in c.get("/api/projects").get_json()["projects"] if p["id"] == new_pid][0]
    assert r_listed["images"] == uploaded_urls

    # Clean up uploaded test files
    for u in uploaded_urls:
        fp = os.path.join(cw.app.config["UPLOAD_FOLDER"], os.path.basename(u))
        if os.path.exists(fp):
            os.remove(fp)

    r_upd = c.post(
        f"/api/owner/projects/{new_pid}/updates",
        json={
            "milestone": "First Floor Slab",
            "progress": 65,
            "status": "Ongoing",
            "notes": "Concrete curing complete.",
        },
    )
    assert r_upd.status_code == 201

    r_acc = c.put(
        f"/api/owner/client-requests/{req_id}",
        json={
            "status": "In Progress",
            "quoted_amount": "$235K",
            "owner_notes": "Approved for Q1 start.",
            "promote_to_portfolio": True,
        },
    )
    assert r_acc.status_code == 200
    promoted_id = r_acc.get_json()["request"]["converted_project_id"]
    assert promoted_id is not None

    r_track2 = c.get(f"/api/client-requests/track?ref={ref}").get_json()["request"]
    assert r_track2["quoted_amount"] == "$235K"
    assert r_track2["status"] == "In Progress"

    c.delete(f"/api/owner/projects/{new_pid}")
    c.delete(f"/api/owner/projects/{promoted_id}")
    conn = cw.get_db()
    conn.execute("DELETE FROM client_requests WHERE id = ?", (req_id,))
    conn.execute("DELETE FROM contact_messages WHERE id = ?", (msg_id,))
    conn.commit()
    conn.close()

    # Verify all JS getElementById targets exist in HTML templates (or dynamic template strings)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for html_rel, js_rel in [
        ("templates/customer.html", "static/js/customer.js"),
        ("templates/owner.html", "static/js/owner.js"),
    ]:
        with open(os.path.join(base_dir, html_rel), "r", encoding="utf-8") as f:
            html_txt = f.read()
        with open(os.path.join(base_dir, js_rel), "r", encoding="utf-8") as f:
            js_txt = f.read()
        for part in js_txt.split('getElementById("')[1:]:
            elem_id = part.split('"')[0]
            assert f'id="{elem_id}"' in html_txt or f'id="{elem_id}"' in js_txt, f"Missing id={elem_id} in {html_rel}"

    print("ALL TESTS PASSED SUCCESSFULLY")


if __name__ == "__main__":
    run_tests()
