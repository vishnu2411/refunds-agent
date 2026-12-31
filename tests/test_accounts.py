import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app
from tests.accounts import ACCOUNTS, csrf, login


class AccountTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.client = create_app(Path(temp.name), []).test_client()

    def test_sign_in_and_sign_out_rotate_and_invalidate_session(self):
        client = self.client
        self.assertEqual(client.get("/support").status_code, 302)
        self.assertEqual(client.post("/chat", json={}).status_code, 403)
        token = csrf(client)
        anonymous = client.get_cookie("sid").value
        for email in (ACCOUNTS["CU-1"][0], "unknown@example.com"):
            error = client.post(
                "/login", data={"csrf": token, "email": email, "password": "wrong"}
            )
            self.assertEqual(error.status_code, 401)
            self.assertIn("Email or password was incorrect", error.text)
        login(client, "CU-1")
        signed = client.get_cookie("sid").value
        self.assertNotEqual(signed, anonymous)
        self.assertEqual(
            client.post("/logout", data={"csrf": csrf(client)}).status_code, 303
        )
        client.set_cookie("sid", signed)
        self.assertEqual(client.get("/orders/TH-1001").status_code, 302)
        self.assertNotIn("Meera", client.get("/").text)

    def test_authenticated_orders_and_chat(self):
        client = self.client
        login(client, "CU-1")
        page = client.get("/").text
        for number in ("TH-1001", "TH-1002", "TH-1009"):
            self.assertIn(number, page)
        self.assertNotIn("TH-1003", page)
        token = csrf(client)
        for number in ("TH-1003", "TH-9999"):
            url = f"/orders/{number}"
            self.assertEqual(client.get(url).status_code, 404)
            self.assertEqual(
                client.post(url + "/refund", data={"csrf": token}).status_code, 404
            )
        self.assertIn("Stoneware Dinner Set", client.get("/orders/TH-1009").text)
        response = client.post(
            "/orders/TH-1009/refund", data={"csrf": token}, follow_redirects=True
        )
        self.assertEqual(response.request.path, "/support")
        self.assertIn("Which item", response.text)
        self.assertIn("Clearance Vase", response.text)
